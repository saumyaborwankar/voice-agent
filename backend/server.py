import os
from datetime import datetime

import openai
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from flask import redirect, session

from nylas import Client
from pydantic import BaseModel

# from langchain_community.vectorstores import Chroma

# or use Pinecone, Weaviate, etc.
# from langchain.schema import Document


class EmailRequest(BaseModel):
    user_id: str
    to: list[str]
    subject: str
    body: str


load_dotenv()
app = FastAPI()


openai_client = openai.OpenAI()
# Allow your frontend origin
origins = [
    "http://localhost:3000",  # React frontend
    # Add production domain here
]
user_sessions = {}
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],  # GET, POST, etc
    allow_headers=["*"],
)

NYLAS_API_KEY = os.getenv("NYLAS_API_KEY")
NYLAS_API_URI = os.getenv("NYLAS_API_URI", "https://api.us.nylas.com")
NYLAS_CLIENT_ID = os.getenv("NYLAS_CLIENT_ID")
REDIRECT_URI = os.getenv("REDIRECT_URI", "http://localhost:3000/oauth/callback")

# Initialize Nylas client
nylas = Client(api_key=NYLAS_API_KEY, api_uri=NYLAS_API_URI)


@app.get("/")
async def root():
    return {"message": "Welcome to the Audio Transcription API"}


@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...)):
    audio_bytes = await file.read()

    transcription = openai_client.audio.transcriptions.create(
        model="whisper-1",
        file=("audio.webm", audio_bytes, file.content_type or "audio/webm"),
    )

    return {"text": transcription.text}


@app.get("/login")
async def login(request: Request):
    config = {
        "client_id": NYLAS_CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scopes": ["email.send", "calendar"],
        "access_type": "offline",
        "provider": "google",
    }

    url = nylas.auth.url_for_oauth2(config)
    return RedirectResponse(url)


@app.get("/oauth/callback")
async def oauth_callback(request: Request):
    """Handle OAuth callback."""
    code = request.query_params.get("code")

    if not code:
        return JSONResponse(
            {"error": "No authorization code received"}, status_code=400
        )

    try:
        exchange = nylas.auth.exchange_code_for_token(
            {
                "client_id": NYLAS_CLIENT_ID,
                "redirect_uri": REDIRECT_URI,
                "code": code,
            }
        )

        print(f"Exchange response: {exchange}")

        grant_id = exchange.grant_id
        grant_response = nylas.grants.find(grant_id)
        print(f"Grant response: {grant_response}")

        # Extract email
        user_email = None
        if hasattr(grant_response, "email"):
            user_email = grant_response.email
        elif hasattr(grant_response, "data") and isinstance(grant_response.data, dict):
            user_email = grant_response.data.get("email")
        elif isinstance(grant_response, dict):
            user_email = grant_response.get("email") or grant_response.get(
                "grant_email"
            )

        if not user_email:
            user_email = grant_id

        user_sessions[user_email] = {
            "grant_id": grant_id,
            "email": user_email,
            "authenticated_at": datetime.now().isoformat(),
        }

        # data_ingestion()  # Start data ingestion after authentication

        print(f"✅ User authenticated: {user_email} (Grant ID: {grant_id})")

        return RedirectResponse(f"http://localhost:3000/?user_id={user_email}")

    except Exception as e:
        import traceback

        print(f"Authentication error: {traceback.format_exc()}")
        return JSONResponse({"error": str(e)}, status_code=500)


@app.route("/logout")
def logout():
    """Logout user."""
    user_id = session.get("user_id")
    if user_id and user_id in user_sessions:
        del user_sessions[user_id]
    session.clear()
    return redirect("/")


@app.post("/send-email")
async def send_email(payload: EmailRequest):
    # get grant_id from user_sessions
    user_session = user_sessions.get(payload.user_id)
    if not user_session:
        raise HTTPException(status_code=401, detail="User not authenticated")

    grant_id = user_session["grant_id"]
    # nylas requires this format
    message_data = {
        "to": payload.to,
        "subject": payload.subject,
        "body": payload.body,
    }

    message = nylas.messages.send(identifier=grant_id, request_body=message_data)

    return {"status": "sent", "message_id": message.id}


def data_ingestion():
    """Placeholder for data ingestion logic after user authentication."""
    print("Data ingestion started...")
    # Implement email fetching and storing logic here
    pass


# async def fetch_emails_from_nylas(grant_id: str, since: datetime = None) -> List[Dict]:
#     """Fetch emails from Nylas for a specific grant_id"""
#     try:
#         nylas = Client(
#             api_key=os.getenv("NYLAS_API_KEY"),
#             api_uri=os.getenv("NYLAS_API_URI", "https://api.us.nylas.com"),
#         )

#         # Set default to fetch last 30 days
#         if since is None:
#             since = datetime.now() - timedelta(days=30)

#         # Query parameters
#         query_params = {"limit": 100, "received_after": int(since.timestamp())}

#         messages = nylas.messages.list(identifier=grant_id, query_params=query_params)

#         emails = []
#         for message in messages.data:
#             email_data = {
#                 "id": message.id,
#                 "subject": message.subject or "",
#                 "from": message.from_[0].email if message.from_ else "",
#                 "to": (
#                     [recipient.email for recipient in message.to] if message.to else []
#                 ),
#                 "date": datetime.fromtimestamp(message.date),
#                 "body": message.body or message.snippet or "",
#                 "snippet": message.snippet or "",
#                 "thread_id": message.thread_id,
#                 "grant_id": grant_id,
#             }
#             emails.append(email_data)

#         logger.info(f"Fetched {len(emails)} emails for grant_id: {grant_id}")
#         return emails

#     except Exception as e:
#         logger.error(f"Error fetching emails from Nylas: {e}")
#         return []


# async def process_and_store_emails(emails: List[Dict]) -> int:
#     """Process emails and store in vector database"""
#     try:
#         documents = []

#         for email in emails:
#             # Create document text
#             content = f"""
# Subject: {email['subject']}
# From: {email['from']}
# To: {', '.join(email['to'])}
# Date: {email['date']}

# {email['body']}
#             """.strip()

#             # Create metadata
#             metadata = {
#                 "email_id": email["id"],
#                 "subject": email["subject"],
#                 "from": email["from"],
#                 "date": email["date"].isoformat(),
#                 "thread_id": email["thread_id"],
#                 "grant_id": email["grant_id"],
#                 "type": "email",
#             }

#             doc = Document(page_content=content, metadata=metadata)
#             documents.append(doc)

#         # Add to vector store
#         if documents:
#             vector_store.add_documents(documents)
#             logger.info(f"Stored {len(documents)} emails in vector database")

#         return len(documents)

#     except Exception as e:
#         logger.error(f"Error storing emails in vector DB: {e}")
#         return 0


# async def data_ingestion(grant_ids: List[str] = None, since: datetime = None):
#     """
#     Main data ingestion function

#     Args:
#         grant_ids: List of grant IDs to process. If None, process all active grants
#         since: Fetch emails since this date. If None, fetch last 30 days
#     """
#     try:
#         logger.info("Starting email data ingestion...")

#         # If no grant_ids provided, fetch from your database
#         if grant_ids is None:
#             # TODO: Fetch active grant_ids from your database
#             # grant_ids = await get_active_grant_ids_from_db()
#             grant_ids = []  # Replace with actual DB query

#         if not grant_ids:
#             logger.warning("No grant IDs to process")
#             return

#         total_processed = 0

#         for grant_id in grant_ids:
#             try:
#                 # Fetch emails
#                 emails = await fetch_emails_from_nylas(grant_id, since)

#                 # Store in vector DB
#                 count = await process_and_store_emails(emails)
#                 total_processed += count

#                 # Small delay to avoid rate limiting
#                 await asyncio.sleep(1)

#             except Exception as e:
#                 logger.error(f"Error processing grant_id {grant_id}: {e}")
#                 continue

#         logger.info(f"Data ingestion complete. Processed {total_processed} emails")

#     except Exception as e:
#         logger.error(f"Error in data ingestion: {e}")
#         raise
