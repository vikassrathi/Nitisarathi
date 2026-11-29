"""
WhatsApp bot: turns WhatsApp messages into calls to the same Supervisor
pipeline the web chat uses, and turns its answers into WhatsApp messages
(text, reply buttons and lists).

Channel-agnostic: handle_message() returns a list of message dicts.
The webhook sends them through utils.whatsapp_client; the simulator
endpoint returns them as JSON.
"""
import base64
import hashlib
import logging
import re
from typing import Any, Dict, List, Optional

from agents.prompts.intake import INTAKE_QUESTIONS
from agents.supervisor import Supervisor
from utils import azure_ai
from utils.dynamodb_client import DynamoDBSessionStore
from utils.scheme_store import get_scheme_store

logger = logging.getLogger(__name__)

RESTART_WORDS = {"restart", "start", "new", "reset", "menu", "नया", "फिर से", "पुन्हा", "नवीन"}
GREETING_WORDS = {"hi", "hello", "hey", "namaste", "नमस्ते", "नमस्कार", "हेलो", "start"}

TEXT = {
    "welcome": (
        "🙏 *Welcome to NitiSarathi*\n"
        "I find the government schemes your family can get — free.\n\n"
        "You can *type* or send a *voice note* 🎤 in Hindi, Marathi or English.\n\n"
        "Choose your language:"
    ),
    "heard": {"en": "🎤 I heard: “{text}”", "hi": "🎤 मैंने सुना: “{text}”", "mr": "🎤 मी ऐकले: “{text}”"},
    "not_heard": {
        "en": "Sorry, I couldn't hear that clearly. Please send the voice note again or type your answer.",
        "hi": "माफ़ कीजिए, आवाज़ साफ़ नहीं सुनाई दी। कृपया फिर से बोलिए या लिखकर भेजिए।",
        "mr": "माफ करा, आवाज नीट ऐकू आला नाही. कृपया पुन्हा बोला किंवा लिहून पाठवा.",
    },
    "voice_unavailable": {
        "en": "Voice notes aren't available right now. Please type your answer.",
        "hi": "अभी वॉइस नोट उपलब्ध नहीं है। कृपया लिखकर जवाब भेजिए।",
        "mr": "सध्या व्हॉइस नोट उपलब्ध नाही. कृपया लिहून उत्तर पाठवा.",
    },
    "unsupported": {
        "en": "Please send text or a voice note. 🙏",
        "hi": "कृपया टेक्स्ट या वॉइस नोट भेजिए। 🙏",
        "mr": "कृपया मजकूर किंवा व्हॉइस नोट पाठवा. 🙏",
    },
    "choose": {"en": "Choose", "hi": "चुनें", "mr": "निवडा"},
    "error": {
        "en": "Sorry, something went wrong. Please try again, or send *restart*.",
        "hi": "माफ़ कीजिए, कुछ गड़बड़ हुई। कृपया फिर से भेजिए या *restart* लिखिए।",
        "mr": "माफ करा, काहीतरी चुकले. कृपया पुन्हा पाठवा किंवा *restart* लिहा.",
    },
}

# Tap-to-answer options for questions with fixed answers (id = text sent to the pipeline)
OPTIONS = {
    "other_members": {"kind": "buttons", "options": [
        ("no more", {"en": "✅ No more", "hi": "✅ बस इतने", "mr": "✅ एवढेच"}),
    ]},
    "land_acres": {"kind": "buttons", "options": [
        ("no", {"en": "No land", "hi": "ज़मीन नहीं", "mr": "जमीन नाही"}),
    ]},
    "ration_card_type": {"kind": "list", "options": [
        ("BPL", {"en": "BPL", "hi": "बीपीएल (गरीबी रेखा से नीचे)", "mr": "बीपीएल (दारिद्र्य रेषेखालील)"}),
        ("Antyodaya", {"en": "Antyodaya (AAY)", "hi": "अंत्योदय", "mr": "अंत्योदय"}),
        ("APL", {"en": "APL", "hi": "एपीएल (सामान्य कार्ड)", "mr": "एपीएल (सामान्य कार्ड)"}),
        ("none", {"en": "No ration card", "hi": "राशन कार्ड नहीं", "mr": "रेशन कार्ड नाही"}),
    ]},
    "housing_type": {"kind": "list", "options": [
        ("kutcha", {"en": "Kutcha", "hi": "कच्चा", "mr": "कच्चे"}),
        ("semi-pucca", {"en": "Semi-pucca", "hi": "अर्ध-पक्का", "mr": "अर्ध-पक्के"}),
        ("pucca", {"en": "Pucca", "hi": "पक्का", "mr": "पक्के"}),
        ("homeless", {"en": "No house", "hi": "घर नहीं", "mr": "घर नाही"}),
    ]},
    "caste_category": {"kind": "list", "options": [
        ("SC", {"en": "SC", "hi": "अनुसूचित जाति", "mr": "अनुसूचित जाती"}), ("ST", {"en": "ST", "hi": "अनुसूचित जनजाति", "mr": "अनुसूचित जमाती"}),
        ("OBC", {"en": "OBC", "hi": "अन्य पिछड़ा वर्ग", "mr": "इतर मागास वर्ग"}),
        ("General", {"en": "General", "hi": "सामान्य", "mr": "सामान्य"}),
        ("skip", {"en": "Prefer not to say", "hi": "नहीं बताना", "mr": "सांगायचे नाही"}),
    ]},
    "has_bank_account": {"kind": "buttons", "options": [
        ("yes", {"en": "Yes", "hi": "हाँ", "mr": "हो"}),
        ("no", {"en": "No", "hi": "नहीं", "mr": "नाही"}),
    ]},
    "special_situations": {"kind": "list", "options": [
        ("wife is pregnant", {"en": "Pregnant woman", "hi": "गर्भवती महिला", "mr": "गरोदर महिला"}),
        ("mother is a widow", {"en": "Widow in family", "hi": "विधवा", "mr": "विधवा"}),
        ("disability", {"en": "Person with disability", "hi": "दिव्यांग व्यक्ति", "mr": "दिव्यांग व्यक्ती"}),
        ("child is a student", {"en": "Student in family", "hi": "विद्यार्थी", "mr": "विद्यार्थी"}),
        ("none", {"en": "None of these", "hi": "कोई नहीं", "mr": "काही नाही"}),
    ]},
}

# Website start: the language is already chosen in the app, so skip the language buttons
WEB_WELCOME = {
    "en": "🙏 Namaste! I'll find the government schemes your family can get. Answer by typing, tapping, or a voice note 🎤.",
    "hi": "🙏 नमस्ते! मैं पता करूँगा कि आपके परिवार को कौन-सी सरकारी योजनाएँ मिल सकती हैं। लिखकर, बटन दबाकर या वॉइस नोट 🎤 भेजकर जवाब दीजिए।",
    "mr": "🙏 नमस्कार! तुमच्या कुटुंबाला कोणत्या सरकारी योजना मिळू शकतात ते मी शोधतो. लिहून, बटण दाबून किंवा व्हॉइस नोट 🎤 पाठवून उत्तर द्या.",
}

LANGUAGE_BUTTONS = [
    {"id": "हिंदी", "title": "हिंदी"},
    {"id": "मराठी", "title": "मराठी"},
    {"id": "English", "title": "English"},
]

RESULT_TEXT = {
    "en": {"title": "✅ *Your family qualifies for {n} schemes*", "cash": "💰 Direct cash", "cover": "🛡️ Insurance cover",
           "loans": "🏦 Low-cost loans up to", "schemes": "*Schemes*", "docs": "*Keep these documents ready*",
           "more": "*You could also qualify for*", "apply": "📍 Apply at your nearest CSC (Common Service Centre) or Gram Panchayat.",
           "again": "Send *restart* to check another family."},
    "hi": {"title": "✅ *आपका परिवार {n} योजनाओं के लिए पात्र है*", "cash": "💰 सीधा नकद लाभ", "cover": "🛡️ बीमा कवर",
           "loans": "🏦 सस्ता ऋण, अधिकतम", "schemes": "*योजनाएँ*", "docs": "*ये दस्तावेज़ तैयार रखें*",
           "more": "*आप इनके लिए भी पात्र हो सकते हैं*", "apply": "📍 नज़दीकी CSC (जन सेवा केंद्र) या ग्राम पंचायत में आवेदन करें।",
           "again": "दूसरे परिवार की जाँच के लिए *restart* भेजें।"},
    "mr": {"title": "✅ *तुमचे कुटुंब {n} योजनांसाठी पात्र आहे*", "cash": "💰 थेट रोख लाभ", "cover": "🛡️ विमा संरक्षण",
           "loans": "🏦 स्वस्त कर्ज, कमाल", "schemes": "*योजना*", "docs": "*ही कागदपत्रे तयार ठेवा*",
           "more": "*तुम्ही यासाठीही पात्र ठरू शकता*", "apply": "📍 जवळच्या CSC (सेवा केंद्र) किंवा ग्रामपंचायतीत अर्ज करा.",
           "again": "दुसऱ्या कुटुंबासाठी *restart* पाठवा."},
}


def session_id_for(phone: str) -> str:
    """Stable, non-reversible session id per WhatsApp number."""
    return "wa-" + hashlib.sha256(phone.encode()).hexdigest()[:24]


def _t(key: str, lang: str) -> str:
    value = TEXT[key]
    return value.get(lang) or value["en"] if isinstance(value, dict) else value


def _rupees(amount: Any) -> str:
    try:
        value = int(float(amount or 0))
    except (TypeError, ValueError):
        value = 0
    # Indian digit grouping: 1,20,000
    s = str(value)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return f"₹{s}"


class WhatsAppBot:
    """One instance per incoming message (Supervisor is cheap to build)."""

    def __init__(self):
        self.store = DynamoDBSessionStore()
        self.supervisor = Supervisor(session_store=self.store, scheme_store=get_scheme_store())
        # Set by handle_message for callers that need them (the website)
        self.session_id: Optional[str] = None
        self.completed = False

    # ---------- entry point ----------

    def handle_message(
        self,
        phone: str,
        text: Optional[str] = None,
        audio: Optional[bytes] = None,
        reply_id: Optional[str] = None,
        unsupported: bool = False,
        language: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Process one incoming WhatsApp message and return the replies to send.

        Exactly one of text / audio / reply_id is normally set. `language` is
        given by the website (already chosen there); WhatsApp users pick it
        with the language buttons instead.
        """
        session_id = session_id_for(phone)
        session = self.store.get_session(session_id)
        lang = language or self._language(session)
        replies: List[Dict[str, Any]] = []
        spoken = audio is not None
        self.session_id = session_id
        self.completed = bool(session) and session.get("stage") == "COMPLETE"

        try:
            if unsupported:
                return [{"type": "text", "text": _t("unsupported", lang)}]

            # Voice note -> text
            if audio is not None:
                known_lang = language or (lang if session and self._past_language(session) else None)
                text = self._transcribe(audio, known_lang, replies, lang)
                if text is None:
                    return replies

            message = (reply_id or text or "").strip()
            lowered = message.lower()

            # New user, greeting, or restart -> welcome (+ language buttons on WhatsApp)
            if session is None or lowered in RESTART_WORDS or (lowered in GREETING_WORDS and not self._in_progress(session)):
                self.completed = False
                if language:
                    self._start_at_location(session_id, language)
                    replies.append({"type": "text", "text": WEB_WELCOME.get(lang, WEB_WELCOME["en"])})
                    replies.append({"type": "text", "text": INTAKE_QUESTIONS["LOCATION"][lang]})
                else:
                    self.supervisor.start_session(session_id=session_id, language="en")
                    replies.append({"type": "buttons", "text": TEXT["welcome"], "buttons": LANGUAGE_BUTTONS})
                return self._with_voice(replies, spoken, lang)

            if not message:
                return replies + [{"type": "text", "text": _t("not_heard", lang)}]

            # After results, the supervisor also answers follow-ups ("which schemes", "more")
            was_complete = session.get("stage") == "COMPLETE"
            result = self.supervisor.orchestrate(session_id=session_id, user_message=message, language=lang)
            lang = language or (result.get("profile") or {}).get("preferred_language") or lang
            self.completed = result.get("stage") == "COMPLETE"
            replies.extend(self._render(result, lang, was_complete))
            just_finished = self.completed and not was_complete
            return self._with_voice(replies, spoken, lang, result if just_finished else None)

        except Exception:
            logger.exception("WhatsApp bot failed for session %s", session_id)
            return replies + [{"type": "text", "text": _t("error", lang)}]

    # ---------- helpers ----------

    def _start_at_location(self, session_id: str, language: str) -> None:
        """New session that skips the language question (website already knows it)."""
        self.supervisor.start_session(session_id=session_id, language=language)
        state = self.store.get_session(session_id) or {}
        state["intake_stage"] = "LOCATION"
        state["language"] = language
        state["profile"] = {**(state.get("profile") or {}), "preferred_language": language}
        state["next_question"] = None
        self.store.update_session(session_id, state)

    def _with_voice(self, replies: List[Dict[str, Any]], spoken: bool, lang: str,
                    result: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Voice note in, voice note out: speak the reply with an Azure neural voice."""
        if not spoken or not azure_ai.speech_configured():
            return replies
        if result is not None:
            t = RESULT_TEXT.get(lang, RESULT_TEXT["en"])
            say = (f"{t['title'].format(n=len(result.get('final_schemes') or []))}. "
                   f"{t['cash']}: {_rupees(result.get('total_benefit'))}. {t['apply']}")
        else:
            texts = [m["text"] for m in replies if m.get("text") and not m["text"].startswith("🎤")]
            say = texts[-1] if texts else ""
        say = re.sub(r"[*_~]|[\U0001F000-\U0001FFFF\u2600-\u27BF]", "", say)
        say = re.sub(r"\s+", " ", say).replace("₹", "रुपये " if lang != "en" else "rupees ").strip()[:600]
        audio = azure_ai.text_to_speech(say, lang)
        if audio:
            replies.append({"type": "audio", "audio_base64": base64.b64encode(audio).decode(), "mime": "audio/ogg"})
        return replies

    @staticmethod
    def _language(session: Optional[dict]) -> str:
        if not session:
            return "en"
        profile = session.get("profile") or {}
        return profile.get("preferred_language") or session.get("language") or "en"

    @staticmethod
    def _past_language(session: dict) -> bool:
        return session.get("intake_stage") not in (None, "LANGUAGE")

    @staticmethod
    def _in_progress(session: Optional[dict]) -> bool:
        return bool(session) and session.get("stage") not in (None, "COMPLETE") and session.get("intake_stage") != "LANGUAGE"

    def _transcribe(self, audio: bytes, lang: Optional[str], replies: list, reply_lang: str) -> Optional[str]:
        from utils import speech_to_text

        if not speech_to_text.is_available():
            replies.append({"type": "text", "text": _t("voice_unavailable", reply_lang)})
            return None
        try:
            heard = speech_to_text.transcribe(audio, language=lang)
        except Exception:
            logger.exception("Voice note transcription failed")
            heard = ""
        if not heard:
            replies.append({"type": "text", "text": _t("not_heard", reply_lang)})
            return None
        replies.append({"type": "text", "text": _t("heard", reply_lang).format(text=heard)})
        return heard

    def _render(self, result: Dict[str, Any], lang: str, was_complete: bool) -> List[Dict[str, Any]]:
        # The turn that finishes the pipeline gets the full result card;
        # later follow-up questions get the supervisor's plain answer.
        if result.get("stage") == "COMPLETE" and not was_complete:
            return self._results_messages(result, lang)

        response = result.get("response") or _t("error", lang)
        pending = result.get("pending_fields") or []
        field = next((f for f in pending if f in OPTIONS), None)
        if not field:
            return [{"type": "text", "text": response}]

        spec = OPTIONS[field]
        options = spec["options"]
        members = (result.get("profile") or {}).get("family_members", [])
        if field == "special_situations" and any(m.get("occupation") == "student" for m in members):
            options = [o for o in options if o[0] != "child is a student"]  # already known
        choices = [(cid, labels.get(lang) or labels["en"]) for cid, labels in options]
        if spec["kind"] == "buttons":
            return [{"type": "buttons", "text": response, "buttons": [{"id": cid, "title": title} for cid, title in choices]}]
        return [{
            "type": "list", "text": response, "button": _t("choose", lang),
            "rows": [{"id": cid, "title": title} for cid, title in choices],
        }]

    def _results_messages(self, result: Dict[str, Any], lang: str) -> List[Dict[str, Any]]:
        t = RESULT_TEXT.get(lang, RESULT_TEXT["en"])
        schemes = result.get("final_schemes") or []
        breakdown = result.get("benefit_breakdown") or {}

        lines = [t["title"].format(n=len(schemes)), ""]
        lines.append(f"{t['cash']}: *{_rupees(result.get('total_benefit'))}*")
        if breakdown.get("insurance_cover"):
            lines.append(f"{t['cover']}: {_rupees(breakdown['insurance_cover'])}")
        if breakdown.get("loan_access"):
            lines.append(f"{t['loans']} {_rupees(breakdown['loan_access'])}")
        lines += ["", t["schemes"]]
        for i, s in enumerate(schemes, 1):
            amount = float(s.get("benefit_amount") or 0)
            detail = f" — {_rupees(amount)}" if amount > 0 else ""
            name = s.get("scheme_name") or s.get("scheme_id")
            full = s.get("full_name")
            lines.append(f"{i}. *{name}*{detail}" + (f"\n    _{full}_" if full and full != name else ""))
        first = "\n".join(lines)

        docs = result.get("documents_required") or []
        doc_lines = [t["docs"]]
        for d in docs[:12]:
            name = d.get("name") or d.get("doc_type") if isinstance(d, dict) else str(d)
            doc_lines.append(f"• {name}")
        near = [n.get("scheme_name") for n in (result.get("near_miss_schemes") or []) if n.get("scheme_name")]
        if near:
            doc_lines += ["", t["more"]] + [f"• {n}" for n in near[:3]]
        doc_lines += ["", t["apply"]]
        second = "\n".join(doc_lines)

        return [
            {"type": "text", "text": first},
            {"type": "buttons", "text": second + "\n\n" + t["again"], "buttons": [{"id": "restart", "title": "🔁 Restart"}]},
        ]
