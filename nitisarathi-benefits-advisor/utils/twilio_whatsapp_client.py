"""
Twilio WhatsApp Messaging REST client (supports Sandbox & dedicated Twilio WhatsApp senders).

Shares WhatsAppBot state machine and PDF bundle endpoints while converting
interactive buttons/lists into numbered choices and delivering PDFs / OGG voice
replies via Twilio MediaUrl.
"""
import base64
import logging
import os
import threading
import time
import uuid
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

_AUDIO_CACHE: "OrderedDict[str, Tuple[bytes, float]]" = OrderedDict()
_AUDIO_LOCK = threading.Lock()
_AUDIO_MAX = 200
_AUDIO_TTL_SEC = 1800

_CHOICES_BY_PHONE: Dict[str, Dict[str, str]] = {}
_CHOICES_LOCK = threading.Lock()

# Avoid stealing numeric replies ("1") on open-ended numeric turns (e.g., land acres, member age)
_TEXT_HINT_ONLY_IDS = ("no more", "done", "no land", "बस इतने", "ज़मीन नहीं", "जमीन नाही", "एवढेच")


def _config() -> Dict[str, str]:
    return {
        "account_sid": os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        "auth_token": os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        "from_number": os.getenv("TWILIO_WHATSAPP_NUMBER", "").strip(),
        "join_code": os.getenv("TWILIO_SANDBOX_JOIN", "").strip(),
    }


def is_configured() -> bool:
    cfg = _config()
    return bool(cfg["account_sid"] and cfg["auth_token"] and cfg["from_number"])


def display_number() -> Optional[str]:
    digits = "".join(ch for ch in _config()["from_number"] if ch.isdigit())
    return digits or None


def sandbox_join_code() -> Optional[str]:
    return _config()["join_code"] or None


def normalize_whatsapp_address(value: str) -> str:
    raw = (value or "").strip()
    if raw.startswith("whatsapp:"):
        return raw
    digits_plus = raw if raw.startswith("+") else f"+{''.join(ch for ch in raw if ch.isdigit())}"
    return f"whatsapp:{digits_plus}"


def store_temp_audio(content: bytes) -> str:
    """Store generated OGG/Opus bytes temporarily so Twilio can fetch them via MediaUrl."""
    now = time.time()
    media_id = uuid.uuid4().hex[:16]
    with _AUDIO_LOCK:
        stale = [k for k, (_, ts) in _AUDIO_CACHE.items() if now - ts > _AUDIO_TTL_SEC]
        for k in stale:
            _AUDIO_CACHE.pop(k, None)
        _AUDIO_CACHE[media_id] = (content, now)
        while len(_AUDIO_CACHE) > _AUDIO_MAX:
            _AUDIO_CACHE.popitem(last=False)
    return media_id


def get_temp_audio(media_id: str) -> Optional[bytes]:
    now = time.time()
    with _AUDIO_LOCK:
        item = _AUDIO_CACHE.get(media_id)
        if not item:
            return None
        data, ts = item
        if now - ts > _AUDIO_TTL_SEC:
            _AUDIO_CACHE.pop(media_id, None)
            return None
        return data


def resolve_user_choice(phone: str, text: Optional[str]) -> Optional[str]:
    """Translate numbered replies ('1', '2'...) using choices offered on the previous turn."""
    cleaned = (text or "").strip()
    if not cleaned:
        return text
    with _CHOICES_LOCK:
        mapping = _CHOICES_BY_PHONE.pop(phone, None)
    if mapping and cleaned in mapping:
        return mapping[cleaned]
    return text


def format_replies_for_twilio(
    phone: str,
    replies: List[Dict[str, Any]],
    public_base_url: str = "",
) -> List[Dict[str, Optional[str]]]:
    """Convert WhatsAppBot reply dicts into Twilio Messages API payloads."""
    base = (public_base_url or os.getenv("PUBLIC_BASE_URL", "")).strip().rstrip("/")
    out: List[Dict[str, Optional[str]]] = []
    next_choices: Dict[str, str] = {}

    for msg in replies:
        kind = msg.get("type")
        if kind == "text":
            out.append({"body": msg.get("text", ""), "media_url": None})
        elif kind in ("buttons", "list"):
            options = msg.get("buttons", []) if kind == "buttons" else msg.get("rows", [])
            text = msg.get("text", "")
            is_open_shortcut = len(options) == 1 and any(
                h in (options[0].get("id") or "").lower() for h in _TEXT_HINT_ONLY_IDS
            )
            if options and not is_open_shortcut:
                lines = [text, ""]
                for idx, opt in enumerate(options, 1):
                    lines.append(f"*{idx}.* {opt.get('title') or opt.get('id')}")
                    next_choices[str(idx)] = str(opt.get("id") or opt.get("title"))
                lines.append("\n_Reply with a number (1, 2...) or type your answer._")
                text = "\n".join(lines)
            out.append({"body": text, "media_url": None})
        elif kind == "document":
            dl_path = msg.get("download_url") or ""
            media_url = dl_path if dl_path.startswith("http") else (f"{base}{dl_path}" if base and dl_path else None)
            out.append({"body": msg.get("caption") or "Download your NitiSarathi forms PDF:", "media_url": media_url})
        elif kind == "audio" and msg.get("audio_base64") and base:
            media_id = store_temp_audio(base64.b64decode(msg["audio_base64"]))
            out.append({"body": "", "media_url": f"{base}/api/whatsapp/media/{media_id}.ogg"})

    with _CHOICES_LOCK:
        if next_choices:
            _CHOICES_BY_PHONE[phone] = next_choices
        else:
            _CHOICES_BY_PHONE.pop(phone, None)

    return out


def download_media(media_url: str) -> Optional[bytes]:
    """Download incoming Twilio WhatsApp media (voice notes)."""
    cfg = _config()
    if not media_url or not is_configured():
        return None
    try:
        resp = httpx.get(
            media_url,
            auth=(cfg["account_sid"], cfg["auth_token"]),
            follow_redirects=True,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.content
    except httpx.HTTPError as e:
        logger.error("Twilio media download failed: %s", e)
        return None


def send_messages(to_phone: str, payloads: List[Dict[str, Optional[str]]]) -> None:
    """Send converted replies sequentially via Twilio Messages REST API."""
    cfg = _config()
    if not is_configured():
        logger.info("Twilio WhatsApp not configured: skipping %d message(s)", len(payloads))
        return

    url = f"https://api.twilio.com/2010-04-01/Accounts/{cfg['account_sid']}/Messages.json"
    from_addr = normalize_whatsapp_address(cfg["from_number"])
    to_addr = normalize_whatsapp_address(to_phone)

    for i, item in enumerate(payloads):
        body = (item.get("body") or "").strip()
        media_url = item.get("media_url")
        if not body and not media_url:
            continue
        data: Dict[str, str] = {"From": from_addr, "To": to_addr}
        if body:
            data["Body"] = body[:1600]
        if media_url:
            data["MediaUrl"] = media_url
        try:
            resp = httpx.post(url, data=data, auth=(cfg["account_sid"], cfg["auth_token"]), timeout=25)
            if resp.status_code >= 400:
                logger.error("Twilio send failed (%s): %s", resp.status_code, resp.text[:300])
        except httpx.HTTPError as e:
            logger.error("Twilio send error: %s", e)
        if i + 1 < len(payloads):
            time.sleep(0.35)
