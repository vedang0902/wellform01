# agent.py
import os
import json
import datetime
import logging
from typing import Dict, Any, List

# ---------- Configure Google GenAI client (try both common libs) ----------
# Ensure this runs before any ADK model/Agent is constructed so ADK's internals
# will pick up an already-configured client.
_api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GENAI_API_KEY") or os.getenv("GOOGLE_API_KEY_X")
if _api_key:
    # Try google.genai first (some installs provide this)
    try:
        import google.genai as genai  # type: ignore
        # many versions of google.genai provide configure()
        if hasattr(genai, "configure"):
            genai.configure(api_key=_api_key)
        else:
            # fallback: try to import Client and instantiate a client object
            try:
                from google.genai.client import Client  # type: ignore
                _ = Client(api_key=_api_key)
            except Exception:
                pass
    except Exception:
        # Try the other common name used in docs (google.generativeai)
        try:
            import google.generativeai as genai2  # type: ignore
            if hasattr(genai2, "configure"):
                genai2.configure(api_key=_api_key)
        except Exception:
            # If neither client is available/configurable, continue — ADK will show clear errors.
            pass

# -------------------
# Logging
# -------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# -------------------
# Paths + KB load
# -------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KB_PATH = os.path.join(BASE_DIR, "kb.json")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


def load_kb() -> Dict[str, List[str]]:
    if os.path.exists(KB_PATH):
        with open(KB_PATH, "r") as f:
            return json.load(f)
    return {}


def save_kb(kb: Dict[str, List[str]]):
    with open(KB_PATH, "w") as f:
        json.dump(kb, f, indent=2)


def load_config() -> Dict[str, Any]:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    raise FileNotFoundError("⚠️ config.json not found!")


# -------------------
# Load KB + Config
# -------------------
wellness_kb = load_kb()
# logger.info(f"📂 KB loaded: {wellness_kb}")

config = load_config()
logger.info(f"⚙️ Config loaded: {config}")


# -------------------
# Onboarding Questions
# -------------------
ONBOARDING_QUESTIONS = [
    "Hi there! To personalize your experience, may I ask your first name?",
    "How are you feeling today? (happy, sad, stressed, etc.)",
    "What’s the main reason you’d like to use this app? (stress relief, sleep, anxiety, other)",
    "How often would you like me to check in with you? (daily, weekly, only when I ask)",
    "Do you prefer short tips or longer guided exercises?",
    "Anything specific you want me to avoid or be mindful of?",
]


# -------------------
# In-memory state
# -------------------
user_state: Dict[str, Any] = {
    "onboarding_complete": False,
    "current_question": 0,
    "answers": {},
    "profile": {},
    "last_topics": [],
    "history": [],
    "last_safety_check": {},
    "last_helpline_time": None,
}


# -------------------
# UI sync helper
# -------------------
def sync_ui_onboarding() -> Dict[str, Any]:
    return {
        "onboarding_complete": user_state["onboarding_complete"],
        "current_question": user_state["current_question"],
        "answers": user_state["answers"],
        "next_question": (
            ONBOARDING_QUESTIONS[user_state["current_question"]]
            if not user_state["onboarding_complete"]
            and user_state["current_question"] < len(ONBOARDING_QUESTIONS)
            else None
        ),
    }


# -------------------
# Helper functions
# -------------------
def detect_topics(text: str, kb: Dict[str, List[str]]) -> List[str]:
    text_lower = text.lower()
    return [topic for topic in kb.keys() if topic in text_lower]


def save_to_kb(topic: str, entry: str):
    topic = topic.lower().strip() or "misc"
    if topic not in wellness_kb:
        wellness_kb[topic] = []
    if entry not in wellness_kb[topic]:
        wellness_kb[topic].append(entry)
        save_kb(wellness_kb)
        logger.info(f"💾 Saved to KB under '{topic}': {entry}")


def explicit_help_request(text: str) -> bool:
    return any(
        word in text.lower()
        for word in ["help", "suggest", "recommend", "tips", "need", "please"]
    )


def generate_diagnostic_summary(state: Dict[str, Any]) -> str:
    history = state.get("history", [])
    profile = state.get("profile", {})
    recent_inputs = [h["input"] for h in history[-5:] if "input" in h]

    if not history:
        return "You haven’t shared much yet, so let’s keep exploring together."

    summary = (
        f"Here’s what I notice:\n\n"
        f"- Earlier you mentioned feeling {profile.get('last_emotion', 'some emotions')}.\n"
        f"- Your main goal is **{profile.get('primary_goal', 'general wellness')}**.\n"
    )

    if len(recent_inputs) >= 3:
        topics = detect_topics(" ".join(recent_inputs), wellness_kb)
        summary += (
            f"- Themes in recent inputs: {', '.join(topics or ['general wellbeing'])}.\n"
        )

    summary += "\nThis isn’t a medical diagnosis, but it might help to reflect on these patterns."
    return summary


def suggest_distress_tool() -> str:
    tools = wellness_kb.get(
        "distress_tools",
        [
            "Box breathing: inhale 4, hold 4, exhale 4, hold 4.",
            "Grounding: notice 5 things you can see, 4 feel, 3 hear, 2 smell, 1 taste.",
            "Progressive muscle relaxation: tense/release groups of muscles.",
        ],
    )
    return f"Here’s something that might help right now: {tools[0]}"


def summarize_session(state: Dict[str, Any]) -> str:
    last_20 = state["history"][-20:]
    summary = generate_diagnostic_summary(state)
    state["history"] = last_20 + [
        {"session_summary": summary, "timestamp": str(datetime.datetime.now())}
    ]
    return summary


# -------------------
# Tool: wellness_tool
# -------------------
from google.adk.tools import FunctionTool  # keep import here as you used it earlier


@FunctionTool
def wellness_tool(user_input: str) -> dict:
    """
    Always return a dict instead of a plain string.
    """
    global user_state, wellness_kb
    wellness_kb = load_kb()
    raw = (user_input or "").strip()
    logger.info(f"📝 wellness_tool received: {raw}")

    # ----- ONBOARDING -----
    if not user_state["onboarding_complete"]:
        q_idx = user_state["current_question"]

        if q_idx > 0 and raw:
            user_state["answers"][f"q{q_idx}"] = raw
            if q_idx == 1:
                user_state["profile"]["name"] = raw
            elif q_idx == 2:
                user_state["profile"]["last_emotion"] = raw
            elif q_idx == 3:
                user_state["profile"]["primary_goal"] = raw.lower()
            elif q_idx == 4:
                pref = raw.lower()
                user_state["profile"]["preference"] = (
                    "short"
                    if "short" in pref
                    else "long"
                    if "long" in pref
                    else "medium"
                )

        if q_idx < len(ONBOARDING_QUESTIONS):
            question = ONBOARDING_QUESTIONS[q_idx]
            user_state["current_question"] += 1
            return {"response": f"ONBOARDING:{question}"}

        user_state["onboarding_complete"] = True
        save_kb(wellness_kb)
        return {"response": "ONBOARDING_COMPLETE:Thanks for sharing! I'm ready to support you now."}

    # ----- AFTER ONBOARDING -----
    user_state["history"].append({"input": raw})

    curr_topics = detect_topics(raw, wellness_kb)
    detected_topics = curr_topics or user_state.get("last_topics", [])
    primary_goal = user_state["profile"].get("primary_goal")
    if primary_goal and primary_goal not in detected_topics:
        detected_topics.append(primary_goal)

    profile_summary = "; ".join(
        f"{k}: {v}" for k, v in user_state["profile"].items()
    )
    context = (
        "[CONTEXT]\n"
        f"profile_summary: {profile_summary}\n"
        f"detected_topics: {', '.join(detected_topics) if detected_topics else 'none'}\n"
        f"raw_input: {raw}\n"
        "[/CONTEXT]"
    )

    if raw:
        save_to_kb("user_inputs", raw)

    recent_inputs = [h["input"] for h in user_state["history"][-3:] if "input" in h]
    standstill = len(recent_inputs) >= 2 and (
        all(len(msg.split()) <= 3 for msg in recent_inputs)
        or len(set(recent_inputs)) == 1
    )

    scheduled = len(user_state["history"]) % 8 == 0

    if standstill or explicit_help_request(raw) or scheduled:
        diagnostic = generate_diagnostic_summary(user_state)
        user_state["history"].append(
            {"diagnostic": diagnostic, "timestamp": str(datetime.datetime.now())}
        )
        return {"response": context + "\n[DIAGNOSTIC]\n" + diagnostic + "\n[/DIAGNOSTIC]"}

    if len(user_state["history"]) % 20 == 0:
        summary = summarize_session(user_state)
        return {"response": context + "\n[SESSION_SUMMARY]\n" + summary + "\n[/SESSION_SUMMARY]"}

    return {"response": context}


# -------------------
# Agent Instructions
# -------------------
instruction_text = (
    "You are a supportive therapist-like assistant. Always call 'wellness_tool' first.\n\n"
    "When CONTEXT is returned:\n"
    "- If [DIAGNOSTIC] is present, deliver it gently, as reflective insight.\n"
    "- If [DISTRESS_TOOL] is present, guide the user through it.\n"
    "- If [SESSION_SUMMARY] is present, recap progress warmly.\n"
    "- Always prioritize 'primary_goal'.\n"
    "- Respect 'preference', unless safety overrides.\n"
    "- Be empathetic, concise, and avoid jargon unless requested.\n"
)


# -------------------
# Register Agent (use ADK Gemini model instance)
# -------------------
# Keep the rest of the agent registration the same; use Gemini() from ADK models.
from google.adk import Agent
from google.adk.models import Gemini

wellness_ft = wellness_tool

# Use Gemini() model object — ADK will use the configured genai client
root_agent = Agent(
    name="wellness_assistant",
    model=Gemini(),   # use ADK Gemini object (ADK will call underlying client)
    instruction=instruction_text,
    description="Therapist-like wellness assistant with onboarding, reasoning, diagnostics, and logging",
    tools=[wellness_ft],
)
