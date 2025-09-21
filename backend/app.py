from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import logging, json

from agent import root_agent, user_state, sync_ui_onboarding
from google.adk.sessions.session import Event
from google.adk.runners import InMemoryRunner

app = FastAPI()
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.DEBUG)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Constants
APP_NAME = "wellness_agent"
USER_ID = "local_user"

# --- Persistent Runner + Session (shared across all requests) ---
runner = InMemoryRunner(app_name=APP_NAME, agent=root_agent)
session_meta = runner.session_service.create_session_sync(
    app_name=APP_NAME,
    user_id=USER_ID
)

# --- Helper: safe text extraction ---
def extract_text_from_event(event) -> str:
    """
    Try different ways of pulling text out of an event.
    Logs the full event once so we know its structure.
    """
    try:
        logger.debug("🔎 Raw event: %s", json.dumps(event.__dict__, default=str))
    except Exception:
        logger.debug("🔎 Raw event (fallback str): %s", str(event))

    ### CHANGED: explicitly check event.content.parts for Part.text
    if hasattr(event, "content") and hasattr(event.content, "parts"):
        texts = []
        for part in event.content.parts:
            if hasattr(part, "text") and part.text:
                texts.append(part.text)
        if texts:
            return " ".join(texts)

    # fallback paths
    if hasattr(event, "content") and isinstance(event.content, dict):
        parts = event.content.get("parts", [])
        if isinstance(parts, list):
            return " ".join(
                p.get("text", "") if isinstance(p, dict) else str(p)
                for p in parts
            )

    if hasattr(event, "parts"):
        return " ".join(
            p.get("text", "") if isinstance(p, dict) else str(p)
            for p in getattr(event, "parts")
        )

    if hasattr(event, "response"):
        return str(event.response)

    return ""  # CHANGED: return empty string instead of raw str(event)


# --- Chat Endpoint ---
@app.post("/api/chat")
async def chat(request: Request):
    try:
        body = await request.json()
        message = body.get("message", "").strip()
        if not message:
            return JSONResponse({"error": "No message provided"}, status_code=400)

        invocation = Event(
            author="user",
            content={"role": "user", "parts": [{"text": message}]}
        )

        ### CHANGED: only collect meaningful text
        result_texts = []
        async for event in runner.run_async(
            user_id=USER_ID,
            session_id=session_meta.id,
            new_message=invocation.content
        ):
            extracted = extract_text_from_event(event)
            if extracted:
                result_texts.append(extracted)

        reply = " ".join(result_texts).strip()

        return {
            "reply": reply if reply else "Sorry, I couldn’t generate a reply.",
            "state": user_state,
            "ui_onboarding": sync_ui_onboarding(),
        }

    except Exception as e:
        logger.exception("💥 Error in /api/chat")
        return JSONResponse({"error": str(e)}, status_code=500)


# --- Onboarding Endpoint ---
@app.post("/api/onboarding/frontend")
async def onboarding_frontend(request: Request):
    try:
        body = await request.json()
        answers = body.get("answers", {})
        if not isinstance(answers, dict):
            return JSONResponse({"error": "Answers must be a dictionary"}, status_code=400)

        ### CHANGED: ensure we process onboarding replies cleanly
        for key, value in answers.items():
            user_state["answers"][key] = value
            invocation = Event(
                author="user",
                content={"role": "user", "parts": [{"text": value}]}
            )
            async for event in runner.run_async(
                user_id=USER_ID,
                session_id=session_meta.id,
                new_message=invocation.content
            ):
                extract_text_from_event(event)  # no need to store, just advance flow

        if not user_state.get("onboarding_complete", False):
            user_state["current_question"] = user_state.get("current_question", 0) + 1
            if user_state["current_question"] >= len(sync_ui_onboarding()):
                user_state["onboarding_complete"] = True

        return {
            "status": "ok",
            "answers": user_state["answers"],
            "ui_onboarding": sync_ui_onboarding(),
        }

    except Exception as e:
        logger.exception("💥 Error in /api/onboarding/frontend")
        return JSONResponse({"error": str(e)}, status_code=500)


# --- Health Check ---
@app.get("/")
async def root():
    return {"message": "✅ Wellness Agent API is running"}
