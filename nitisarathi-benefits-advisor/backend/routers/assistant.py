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
from utils.stores import SessionStore
from utils.scheme_store import get_scheme_store

logger = logging.getLogger(__name__)
router = APIRouter()

LANGUAGES = ("en", "hi")  # fully supported; others are "coming soon" in the UI

WELCOME = {
    "en": "Namaste! Just talk to me. I'll fill your government scheme applications while you speak.",
    "hi": "नमस्ते! आप बस बोलते जाइए, मैं आपके सरकारी योजना के आवेदन भरता जाऊँगा।",
}

# Completion message: clean bulleted breakdown with scheme names (shown on screen and read aloud)
DONE = {
    "en": {
        "title": "You are eligible for {n} schemes:",
        "monthly": "• Monthly benefit: {monthly}/month ({yearly}/year) — via {schemes}",
        "one_time": "• One-time subsidies & grants: {amount} — via {schemes}",
        "pension": "• Monthly pension after age 60: {monthly}/month — via {schemes}",
        "lifetime": "• Est. lifetime direct benefit: {lifetime} (direct cash + pension — via {schemes})",
        "loans": "• Eligible loans: up to {amount} — via {schemes}",
        "cover": "• Insurance cover: {amount} — via {schemes}",
        "forms": "Your application forms are ready.",
    },
    "hi": {
        "title": "आप {n} योजनाओं के लिए पात्र हैं:",
        "monthly": "• मासिक लाभ: {monthly}/माह ({yearly}/साल) — {schemes}",
        "one_time": "• एकमुश्त सब्सिडी व अनुदान: {amount} — {schemes}",
        "pension": "• 60 वर्ष के बाद मासिक पेंशन: {monthly}/माह — {schemes}",
        "lifetime": "• अनुमानित आजीवन सीधा लाभ: {lifetime} (सीधा नकद व पेंशन — {schemes})",
        "loans": "• पात्र लोन सीमा: {amount} तक — {schemes}",
        "cover": "• बीमा कवर: {amount} — {schemes}",
        "forms": "आपके आवेदन फ़ॉर्म तैयार हैं।",
    },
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
    track: Optional[str] = None               # optional: "family" | "startup"
    sector: Optional[str] = None              # optional: startup sector when track == "startup"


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


class SpeakRequest(BaseModel):
    text: str
    language: str = "hi"


def _session_id(key: str) -> str:
    return "web-" + hashlib.sha256(key.encode()).hexdigest()[:24]


def _public_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Profile for the live form (internal keys removed)."""
    out = {
        "track": profile.get("track", "family"),
        "location": profile.get("location", {}),
        "family_members": [{k: v for k, v in m.items() if not k.startswith("_")} for m in profile.get("family_members", [])],
        "household": {k: v for k, v in (profile.get("household") or {}).items() if k != "assets"},
    }
    if profile.get("startup"):
        out["startup"] = dict(profile["startup"])
    if profile.get("extracted_documents"):
        out["extracted_documents"] = dict(profile["extracted_documents"])
    return out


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
    text = re.sub(r"[*_~•]|[\U0001F000-\U0001FFFF☀-➿]", "", text)
    text = text.replace("—", ",")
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
    return re.sub(r"\s+", " ", " ".join(lines)).strip()[:1100]


@router.post("/assistant/turn", response_model=TurnResponse)
def turn(request: TurnRequest):
    language = request.language if request.language in LANGUAGES else "hi"
    store = SessionStore()
    supervisor = Supervisor(session_store=store, scheme_store=get_scheme_store())
    session_id = _session_id(request.session_key)

    if request.start:
        # New check at the location question (or startup sector question when track == "startup")
        preexisting = store.get_session(session_id)
        pre_profile = (preexisting or {}).get("profile") if (preexisting or {}).get("profile", {}).get("extracted_documents") else {}
        supervisor.start_session(session_id=session_id, language=language)
        state = store.get_session(session_id) or {}
        track = request.track if request.track in ("family", "startup") else pre_profile.get("track") or "family"
        state.update({"intake_stage": "LOCATION", "language": language, "next_question": None})
        state["profile"] = {**(state.get("profile") or {}), **pre_profile, "preferred_language": language, "track": track}
        if track == "startup":
            from agents import startup_intake
            st = {**(state["profile"].get("startup") or {})}
            if request.sector:
                st["sector"] = request.sector
            state["profile"]["startup"] = st
            _, field, question = startup_intake.next_startup_step(state["profile"], language)
            state["profile"]["_last_q"] = {"field": field, "question": question}
            store.update_session(session_id, state)
            return TurnResponse(session_id=session_id, reply=question, pending_field=field,
                                profile=_public_profile(state["profile"]),
                                audio_base64=_tts(question, language, request.voice_reply))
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
        monthly = int(breakdown.get("monthly_cash") or 0)
        recurring = int(breakdown.get("annual_cash") or 0)
        one_time = int(breakdown.get("one_time") or 0)
        pension_mo = int(breakdown.get("future_pension_monthly") or 0)
        lifetime = int(breakdown.get("estimated_lifetime_benefit") or 0)
        loans = int(breakdown.get("loan_access") or 0)
        cover = int(breakdown.get("insurance_cover") or 0)
        direct_total = int(breakdown.get("direct_total") or result.get("total_benefit") or (recurring + one_time))
        total_package = int(breakdown.get("total_package") or (direct_total + loans + cover))

        contributors = breakdown.get("contributors") or {}

        def _fmt_contribs(key: str, amt_key: str, suffix: str = "", limit: int = 4) -> str:
            items = contributors.get(key) or []
            if not items:
                return "-"
            parts = []
            for item in items[:limit]:
                label = (item.get("name_hi") if language == "hi" else None) or item.get("scheme_name") or item.get("scheme_id")
                val = int(item.get(amt_key) or 0)
                parts.append(f"{label} ({_rupees(val)}{suffix})" if val > 0 else str(label))
            if len(items) > limit:
                more = len(items) - limit
                parts.append(f"+{more} अन्य" if language == "hi" else f"+{more} more")
            return ", ".join(parts)

        t = DONE[language]
        lines = [t["title"].format(n=len(result.get("final_schemes") or []))]
        mo_sfx = "/माह" if language == "hi" else "/mo"
        if recurring > 0:
            lines.append(t["monthly"].format(
                monthly=_rupees(monthly),
                yearly=_rupees(recurring),
                schemes=_fmt_contribs("monthly", "amount_monthly", mo_sfx),
            ))
        if one_time > 0:
            lines.append(t["one_time"].format(
                amount=_rupees(one_time),
                schemes=_fmt_contribs("one_time", "amount"),
            ))
        if pension_mo > 0:
            lines.append(t["pension"].format(
                monthly=_rupees(pension_mo),
                schemes=_fmt_contribs("future_pension", "amount_monthly", mo_sfx),
            ))
        if lifetime > 0:
            lines.append(t["lifetime"].format(
                lifetime=_rupees(lifetime),
                schemes=_fmt_contribs("lifetime", "amount", limit=3),
            ))
        if loans > 0:
            lines.append(t["loans"].format(
                amount=_rupees(loans),
                schemes=_fmt_contribs("loans", "amount"),
            ))
        if cover > 0:
            lines.append(t["cover"].format(
                amount=_rupees(cover),
                schemes=_fmt_contribs("insurance", "amount"),
            ))
        lines.append(t["forms"])
        focus = _focus_result(profile.get("_focus_scheme"), result, profile, language)
        if focus:
            lines.insert(0, focus)
        reply = "\n".join(lines)
        summary = {
            "track": profile.get("track", "family"),
            "schemes": len(result.get("final_schemes") or []),
            "monthly_cash": monthly,
            "cash": recurring,
            "one_time": one_time,
            "direct_total": direct_total,
            "estimated_lifetime_benefit": lifetime,
            "total_package": total_package,
            "insurance_cover": cover,
            "loan_access": loans,
            "future_pension_monthly": pension_mo,
            "future_pension_annual": int(breakdown.get("future_pension_annual") or 0),
            "contributors": contributors,
            "pdf_bundle_url": f"/api/forms/session/{session_id}/bundle",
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


@router.post("/assistant/speak")
def speak_text(request: SpeakRequest):
    """Synthesize expressive Azure neural speech for Read Aloud."""
    language = request.language if request.language in LANGUAGES else "hi"
    return {"audio_base64": _tts(request.text, language, wanted=True)}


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
