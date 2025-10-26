from functools import lru_cache
from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
)
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import ToolNode
from my_agent.utils.tools import memory_tools, tools
from pydantic import BaseModel, Field
from typing_extensions import Literal


@lru_cache(maxsize=4)
def _get_model():
    model = ChatOpenAI(temperature=0, model_name="gpt-4o")
    model = model.bind_tools(tools)
    return model


# Schema for structured output to use as routing logic
class Route(BaseModel):
    step: Literal["general_query", "email_agent"] = Field(
        None, description="The next step in the routing process"
    )


def llm_call_router(state):
    """Route the input to the appropriate node"""
    messages = state["messages"]

    # Augment the LLM with schema for structured output
    router = _get_model().with_structured_output(Route)
    # Convert previous messages to a single string
    user_content = format_messages(messages)
    # Run the augmented LLM with structured output to serve as routing logic
    decision = router.invoke(
        [
            SystemMessage(
                content="Route the input to general_query or email_agent based on the user's request."
            ),
            HumanMessage(content=user_content),
        ]
    )
    print(decision)
    return {
        "decision": decision.step,
        "messages": messages,
    }


def general_query(state):
    """Perform a general query using the OpenAI model."""
    model = _get_model()
    messages = state["messages"]
    response = model.invoke(messages)
    return {"messages": [response]}


# Define the function that determines whether to continue or not
def should_continue(state):
    messages = state["messages"]
    last_message = messages[-1]
    # If there are no tool calls, then we finish
    if not last_message.tool_calls:
        return "end"
    # Otherwise if there is, we continue
    else:
        return "continue"


def route_decision(state):
    # Return the node name you want to visit next
    if state["decision"] == "general_query":
        return "general_query"

    elif state["decision"] == "email_agent":
        return "email_agent"


SEND_EMAIL_PROMPT = """You're an AI email assistant, tasked with writing an email for the user.
Use the entire conversation history between you, and the user to craft the email for them.

<conversation>
{CONVERSATION}
</conversation>

If there is NOT enough information to send an email, respond to the user requesting the missing information.
Required fields:
- subject - The subject of the email
- body - The body of the email
- to - The recipient of the email"""


def format_messages(messages):
    formatted = []
    for i, m in enumerate(messages):
        role = m.type
        content = m.content
        if not isinstance(content, str):
            import json

            content = json.dumps(content)
        formatted.append(f'<{role} index="{i}">\n{content}\n</{role}>')
    return "\n".join(formatted)


# Define the function that calls the model
def email_agent(state, config):
    grant_id = config.get("configurable", {}).get("grant_id")
    print("Using grant_id:", config)
    messages = state["messages"]
    print("Messages so far:", messages)
    prompt = SEND_EMAIL_PROMPT.replace(
        "{CONVERSATION}", format_messages(state["messages"])
    )
    print("Prompt to send to model:", prompt)
    messages = [{"role": "system", "content": prompt}] + messages

    model = _get_model()
    response = model.invoke(messages)
    # We return a list, because this will get added to the existing list
    return {"messages": [response]}


RAG_PROMPT = """You are an AI assistant that helps the user by utilizing their past memories.
Use the entire conversation history between you, and the user to craft your response.   
<conversation>
{CONVERSATION}
</conversation>
    """


def chat_with_memories(
    state,
):
    messages = state["messages"]
    print("Messages so far:", messages)
    prompt = RAG_PROMPT.replace("{CONVERSATION}", format_messages(state["messages"]))
    print("Prompt to send to model:", prompt)
    messages = [{"role": "system", "content": prompt}] + messages

    model = _get_model()
    response = model.invoke(messages)
    # We return a list, because this will get added to the existing list
    return {"messages": [response]}


tool_node = ToolNode(tools)
rag_tool_node = ToolNode(memory_tools)
