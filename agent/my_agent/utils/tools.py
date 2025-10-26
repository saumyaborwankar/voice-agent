import os
from typing import Callable

from langchain_chroma import Chroma
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langchain_core.tools import tool
from langchain_core.tools import tool as create_tool
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters.json import RecursiveJsonSplitter
from langgraph.prebuilt.interrupt import HumanInterrupt, HumanInterruptConfig
from langgraph.types import interrupt
from nylas import Client

NYLAS_API_KEY = os.getenv("NYLAS_API_KEY")
NYLAS_API_URI = os.getenv("NYLAS_API_URI", "https://api.us.nylas.com")

nylas = Client(api_key=NYLAS_API_KEY, api_uri=NYLAS_API_URI)
embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

emails = [
    {
        "from": "thesaumyaborwankar@gmail.com",
        "to": "raima.sen@gmail.com",
        "subject": "Meeting Reminder",
        "body": "Just a reminder about our meeting tomorrow at 10 AM.",
        "date": "2024-01-10",
        "id": "email_001",
    }
]

# Convert emails to text + metadata lists
texts = []
metadatas = []

for email in emails:
    text = f"From: {email['from']}\nTo: {email['to']}\nSubject: {email['subject']}\nDate: {email['date']}\n\n{email['body']}"
    texts.append(text)
    metadatas.append(
        {
            "from": email["from"],
            "to": email["to"],
            "subject": email["subject"],
            "date": email["date"],
            "id": email["id"],
        }
    )

# Persistent directory
persist_directory = r"./store/"
collection_name = "emails"
os.makedirs(persist_directory, exist_ok=True)

# Create vector store directly from texts (no Document needed)
vectorstore = Chroma.from_texts(
    texts=texts,
    embedding=embeddings,
    persist_directory=persist_directory,
    collection_name=collection_name,
    metadatas=metadatas,
)

print("Emails stored in Chroma vector DB!")
retriever = vectorstore.as_retriever(
    search_type="similarity",
    search_kwargs={"k": 5},  # K is the amount of chunks to return
)


@tool
def draft_email(subject: str, to_recipients: list[str], body: str) -> str:
    """Creates an email draft for review. Does NOT send."""
    return f"""
📧 EMAIL DRAFT CREATED

To: {', '.join(to_recipients)}
Subject: {subject}

{body}

✓ Draft ready. Use send_email() to send it.
"""


@tool
def send_email(
    to_recipients: list[str],
    subject: str,
    body: str,
    config: RunnableConfig,
    confirm: bool = False,
) -> str:
    """Sends the current draft. Must pass confirm=True to actually send.
    Args:
        subject: Subject of the email.
        to_recipients: List of recipient email addresses.
        body: Body content of the email.
        confirm: Must be True to actually send. If False, returns warning.
        grant_id: The Nylas grant ID for authentication.
    """
    if not confirm:
        return "Please confirm by setting confirm=True"
    grant_id = config.get("configurable", {}).get("grant_id")

    try:

        # Prepare recipients
        email_recipients = [{"email": email} for email in to_recipients]

        # Create email message
        message_data = {
            "to": email_recipients,
            "subject": subject,
            "body": body,
        }
        message = nylas.messages.send(identifier=grant_id, request_body=message_data)

        return f"✅ Email sent successfully!\nThe email draft has been cleared."

    except Exception as e:
        return f"❌ Error sending email: {str(e)}"


@tool
def retriever_tool(query: str) -> str:
    """
    This tool searches and returns the information from previous emails and conversations.
    """

    docs = retriever.invoke(query)

    if not docs:
        return "I found no relevant information in previous emails and conversations."

    results = []
    for i, doc in enumerate(docs):
        results.append(f"Document {i+1}:\n{doc.page_content}")

    return "\n\n".join(results)


def add_human_in_the_loop(
    tool: Callable | BaseTool,
    *,
    interrupt_config: HumanInterruptConfig = None,
) -> BaseTool:
    """Wrap a tool to support human-in-the-loop review."""
    if not isinstance(tool, BaseTool):
        tool = create_tool(tool)

    if interrupt_config is None:
        interrupt_config = {
            "allow_accept": True,
            "allow_edit": True,
            "allow_respond": True,
        }

    @create_tool(tool.name, description=tool.description, args_schema=tool.args_schema)
    def call_tool_with_interrupt(config: RunnableConfig, **tool_input):
        print("Requesting human approval for tool call...")
        request: HumanInterrupt = {
            "action_request": {"action": tool.name, "args": tool_input},
            "config": interrupt_config,
            "description": "Please review the tool call",
        }
        response = interrupt([request])[0]
        # approve the tool call
        if response["type"] == "accept":
            tool_response = tool.invoke(tool_input, config)
        # update tool call args
        elif response["type"] == "edit":
            tool_input = response["args"]["args"]
            tool_response = tool.invoke(tool_input, config)
        # respond to the LLM with user feedback
        elif response["type"] == "response":
            user_feedback = response["args"]
            tool_response = user_feedback
        else:
            raise ValueError(f"Unsupported interrupt response type: {response['type']}")
        print("Tool call completed after human review.", tool_response, response)
        return tool_response

    return call_tool_with_interrupt


tools = [draft_email, add_human_in_the_loop(send_email), retriever_tool]

memory_tools = [retriever_tool]
