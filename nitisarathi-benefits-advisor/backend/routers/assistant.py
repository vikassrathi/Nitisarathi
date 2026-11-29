"""
Voice assistant endpoints (the website)

POST /api/assistant/turn   One spoken turn: transcript (or audio) in, reply + live form + voice out
GET  /api/speech/token     Short-lived Azure Speech token for in-browser recognition (key stays on the server)
"""
import base64
import hashlib
import logging
import re
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agents.prompts.intake import INTAKE_QUESTIONS
from agents.supervisor import Supervisor
from backend.whatsapp_bot import OPTIONS, _rupees
from utils import azure_ai, speech_to_text
from utils.dynamodb_client import DynamoDBSessionStore
from utils.scheme_store import get_scheme_store

logger = logging.getLogger(__name__)
router = APIRouter()

LANGUAGES = ("en", "hi")  # fully supported; others are "coming soon" in the UI

WELCOME = {
    "en": "Namaste! Just talk to me. I'll fill your government scheme applications while you speak.",
    "hi": "नमस्ते! आप बस बोलते जाइए, मैं आपके सरकारी योजना के आवेदन भरता जाऊँगा।",
}

# Completion message: plain sentences (shown on screen and read aloud)
DONE = {
    "en": {"title": "Your family qualifies for {n} schemes.", "cash": "Direct cash: {amount} a year.",
           "cover": "Insurance cover: {amount}.", "forms": "Your application forms are ready."},
    "hi": {"title": "आपका परिवार {n} योजनाओं के लिए पात्र है।", "cash": "सीधा नकद लाभ: {amount} सालाना।",
           "cover": "बीमा कवर: {amount}।", "forms": "आपके आवेदन फ़ॉर्म तैयार हैं।"},
}


class TurnRequest(BaseModel):
    session_key: str
    language: str = "hi"
    text: Optional[str] = None          # transcript from in-browser speech recognition
    audio_base64: Optional[str] = None  # or raw audio, transcribed here
    start: bool = False                 # begin a new check
    voice_reply: bool = True
    profile: Optional[Dict[str, Any]] = None  # with start: what we already know (from an earlier check)
    focus_scheme: Optional[str] = None        # with start: the scheme the user wants checked


class TurnResponse(BaseModel):
    session_id: str
    heard: Optional[str] = None
    reply: str
    hints: List[str] = []
    pending_field: Optional[str] = None
    profile: Dict[str, Any] = {}
    complete: bool = False
    result: Optional[Dict[str, Any]] = None
    audio_base64: Optional[str] = None


def _session_id(key: str) -> str:
    return "web-" + hashlib.sha256(key.encode()).hexdigest()[:24]


def _public_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Profile for the live form (internal keys removed)."""
    return {
        "location": profile.get("location", {}),
        "family_members": [{k: v for k, v in m.items() if not k.startswith("_")} for m in profile.get("family_members", [])],
        "household": {k: v for k, v in (profile.get("household") or {}).items() if k != "assets"},
    }


def _hints(field: Optional[str], language: str, profile: Dict[str, Any]) -> List[str]:
    """Example answers the user can say for questions with fixed answers."""
    spec = OPTIONS.get(field or "")
    if not spec:
        return []
    options = spec["options"]
    if field == "special_situations" and any(m.get("occupation") == "student" for m in profile.get("family_members", [])):
        options = [o for o in options if o[0] != "child is a student"]
    return [labels.get(language) or labels["en"] for _, labels in options]


def _speakable(text: str, language: str) -> str:
    """Text for the neural voice: no symbols/emojis, a pause after every line, amounts read naturally."""
    text = re.sub(r"[*_~]|[\U0001F000-\U0001FFFF☀-➿]", "", text)
    unit = "रुपये" if language == "hi" else "rupees"
    text = re.sub(r"₹\s?([\d,]+)", rf"\1 {unit}", text)
    # Read lists naturally: "हाँ / नहीं" -> "हाँ या नहीं"; no brackets or quote marks
    text = re.sub(r"\s*/\s*", " या " if language == "hi" else " or ", text)
    text = re.sub(r"\s*\(\s*", ", ", text).replace(")", "")
    text = re.sub(r"['\"“”‘’]", "", text)
    text = re.sub(r"([?!।.:])\s*,", r"\1", text)
    stop = "।" if language == "hi" else "."
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    lines = [line if re.search(r"[.!?।:]$", line) else line + stop for line in lines]
    return re.sub(r"\s+", " ", " ".join(lines)).strip()[:700]


@router.post("/assistant/turn", response_model=TurnResponse)
def turn(request: TurnRequest):
    language = request.language if request.language in LANGUAGES else "hi"
    store = DynamoDBSessionStore()
    supervisor = Supervisor(session_store=store, scheme_store=get_scheme_store())
    session_id = _session_id(request.session_key)

    if request.start:
        # New check at the location question (the language is already chosen in the app)
        supervisor.start_session(session_id=session_id, language=language)
        state = store.get_session(session_id) or {}
        state.update({"intake_stage": "LOCATION", "language": language, "next_question": None})
        state["profile"] = {**(state.get("profile") or {}), "preferred_language": language}
        if request.focus_scheme:
            state["profile"]["_focus_scheme"] = request.focus_scheme
        known = _known_profile(request.profile)
        if known:
            # Continue from what the user told us before: ask only what's missing, or confirm and check
            profile = {**state["profile"], **known}
            _, field, question = supervisor.intake_agent._next_step(profile, language)
            if field is None:
                profile["_review"] = True
                _, field, question = supervisor.intake_agent._next_step(profile, language)
            profile["_last_q"] = {"field": field, "question": question}
            state.update({"intake_stage": "HOUSEHOLD", "profile": profile})
            store.update_session(session_id, state)
            intro = _focus_intro(request.focus_scheme, language)
            reply = "\n".join(x for x in (intro or WELCOME_BACK[language], question) if x)
            return TurnResponse(session_id=session_id, reply=reply, pending_field=field,
                                hints=_hints(field, language, profile), profile=_public_profile(profile),
                                audio_base64=_tts(reply, language, request.voice_reply))
        store.update_session(session_id, state)
        intro = _focus_intro(request.focus_scheme, language)
        reply = f"{intro or WELCOME[language]}\n{INTAKE_QUESTIONS['LOCATION'][language]}"
        return TurnResponse(session_id=session_id, reply=reply, pending_field="state",
                            audio_base64=_tts(reply, language, request.voice_reply))

    heard = (request.text or "").strip()
    if request.audio_base64 and not heard:
        try:
            heard = speech_to_text.transcribe(base64.b64decode(request.audio_base64), language)
        except Exception:
            logger.exception("Transcription failed")
    if not heard:
        reply = INTAKE_QUESTIONS["CLARIFICATION_GENERIC"][language]
        return TurnResponse(session_id=session_id, reply=reply, audio_base64=_tts(reply, language, request.voice_reply))

    if not store.get_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found; start a new check")

    result = supervisor.orchestrate(session_id=session_id, user_message=heard, language=language)
    profile = result.get("profile") or {}
    complete = result.get("stage") == "COMPLETE"
    pending = (result.get("pending_fields") or [None])[0]

    summary = None
    if complete:
        breakdown = result.get("benefit_breakdown") or {}
        t = DONE[language]
        lines = [t["title"].format(n=len(result.get("final_schemes") or [])),
                 t["cash"].format(amount=_rupees(result.get("total_benefit")))]
        if breakdown.get("insurance_cover"):
            lines.append(t["cover"].format(amount=_rupees(breakdown["insurance_cover"])))
        lines.append(t["forms"])
        focus = _focus_result(profile.get("_focus_scheme"), result, profile, language)
        if focus:
            lines.insert(0, focus)
        reply = "\n".join(lines)
        summary = {
            "schemes": len(result.get("final_schemes") or []),
            "cash": result.get("total_benefit") or 0,
            "insurance_cover": breakdown.get("insurance_cover", 0),
            "loan_access": breakdown.get("loan_access", 0),
        }
    else:
        reply = result.get("response") or INTAKE_QUESTIONS["CLARIFICATION_GENERIC"][language]

    return TurnResponse(
        session_id=session_id,
        heard=heard,
        reply=reply,
        hints=[] if complete else _hints(pending, language, profile),
        pending_field=pending,
        profile=_public_profile(profile),
        complete=complete,
        result=summary,
        audio_base64=_tts(reply, language, request.voice_reply),
    )


WELCOME_BACK = {
    "en": "Welcome back! I already have your family's details from last time.",
    "hi": "फिर से स्वागत है! आपके परिवार की जानकारी पिछली बार से मेरे पास है।",
}
FOCUS = {
    "en": {"intro": "Let's check if your family can get {name}.", "yes": "Good news: you qualify for {name}.",
           "no": "You don't qualify for {name} right now.", "needs": "It needs: {conditions}."},
    "hi": {"intro": "चलिए देखते हैं कि आपके परिवार को {name} मिल सकती है या नहीं।",
           "yes": "अच्छी खबर: आप {name} के लिए पात्र हैं।",
           "no": "अभी आप {name} के लिए पात्र नहीं हैं।", "needs": "इसके लिए ज़रूरी है: {conditions}।"},
}
NUMERIC = {"age", "disability_percentage", "total_annual_income", "land_acres"}


def _numbers(data: Any) -> Any:
    """Stored profiles come back with numbers as strings ("38"): turn them back into numbers."""
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if k in NUMERIC and isinstance(v, str):
                try:
                    v = float(v) if "." in v else int(v)
                except ValueError:
                    v = None
            out[k] = _numbers(v) if isinstance(v, (dict, list)) else v
        return out
    if isinstance(data, list):
        return [_numbers(x) for x in data]
    return data


def _known_profile(profile: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """A profile from an earlier check, cleaned; None when there's nothing useful in it."""
    if not isinstance(profile, dict) or not (profile.get("family_members") or (profile.get("location") or {}).get("state")):
        return None
    profile = _numbers(profile)
    members = [{k: v for k, v in m.items() if not k.startswith("_")}
               for m in profile.get("family_members") or [] if isinstance(m, dict)]
    known = {
        "location": dict(profile.get("location") or {}),
        "family_members": members,
        "household": dict(profile.get("household") or {}),
        "_members_done": bool(members),
        "_asked": ["names:" + ",".join(str(i) for i in range(len(members)))],  # don't re-ask names
    }
    known["_asked"] += [f"details:{i}" for i in range(len(members))]
    return known


def _scheme(scheme_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not scheme_id:
        return None
    from backend.routers.schemes import get_all_schemes

    return next((s for s in get_all_schemes() if s.get("scheme_id") == scheme_id), None)


def _scheme_title(scheme: Dict[str, Any], language: str) -> str:
    short = scheme.get("name") or scheme.get("scheme_id")
    full = scheme.get("name_hi") if language == "hi" else scheme.get("full_name")
    return f"{full} ({short})" if full and full != short else short


def _focus_intro(scheme_id: Optional[str], language: str) -> Optional[str]:
    scheme = _scheme(scheme_id)
    return FOCUS[language]["intro"].format(name=_scheme_title(scheme, language)) if scheme else None


def _focus_result(scheme_id: Optional[str], result: Dict[str, Any], profile: Dict[str, Any],
                  language: str) -> Optional[str]:
    """First line of the result when the user asked about one scheme: yes, or no and what it needs."""
    scheme = _scheme(scheme_id)
    if not scheme:
        return None
    from agents.eligibility_engine import evaluate_scheme_eligibility
    from agents.reasons import condition_text

    name = _scheme_title(scheme, language)
    if any(s.get("scheme_id") == scheme_id for s in result.get("final_schemes") or []):
        return FOCUS[language]["yes"].format(name=name)
    failed = evaluate_scheme_eligibility(scheme, profile).failed_hard_rules
    member_rules = [r for r in ((scheme.get("eligibility") or {}).get("hard_rules") or [])
                    if isinstance(r, dict) and str(r.get("field", "")).startswith("member.")]
    if member_rules and profile.get("family_members"):
        # Person-level rules: only what the closest family member is missing
        from agents.eligibility_engine import evaluate_rule

        def misses(m):
            return [r for r in member_rules if not evaluate_rule(r, m, "member.").passed]
        closest = min((misses(m) for m in profile["family_members"]), key=len)
        failed = [r for r in failed if r not in member_rules] + closest
    needs = [t for t in (condition_text(r, language) for r in failed) if t]
    line = FOCUS[language]["no"].format(name=name)
    if needs:
        line += " " + FOCUS[language]["needs"].format(conditions=", ".join(dict.fromkeys(needs)))
    return line


def _tts(text: str, language: str, wanted: bool) -> Optional[str]:
    if not wanted or not azure_ai.speech_configured():
        return None  # the browser speaks instead
    audio = azure_ai.text_to_speech(_speakable(text, language), language)
    return base64.b64encode(audio).decode() if audio else None


@router.get("/speech/token")
def speech_token():
    """10-minute Azure Speech token so the browser can stream recognition without the key."""
    if not azure_ai.speech_configured():
        return {"available": False}
    import os

    region = os.getenv("AZURE_SPEECH_REGION", "").strip()
    try:
        response = httpx.post(
            f"https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken",
            headers={"Ocp-Apim-Subscription-Key": os.getenv("AZURE_SPEECH_KEY", "").strip()},
            timeout=10,
        )
        response.raise_for_status()
        return {"available": True, "token": response.text, "region": region}
    except httpx.HTTPError as e:
        logger.error("Speech token failed: %s", e)
        return {"available": False}
