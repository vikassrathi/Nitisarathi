"""
WhatsApp Cloud API (Meta) client

Sends text, reply-button and list messages, downloads media (voice notes),
and verifies webhook signatures. Without credentials every send is logged
and skipped ("WhatsApp key not set"), so the bot can run in the simulator.
"""
import hashlib
import hmac
import logging
import os
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com"

# WhatsApp limits
MAX_TEXT = 4096
MAX_INTERACTIVE_BODY = 1024
MAX_BUTTON_TITLE = 20
MAX_ROW_TITLE = 24
MAX_ROW_DESCRIPTION = 72


def _config() -> Dict[str, Optional[str]]:
    return {
        "token": os.getenv("WHATSAPP_ACCESS_TOKEN"),
        "phone_number_id": os.getenv("WHATSAPP_PHONE_NUMBER_ID"),
        "app_secret": os.getenv("WHATSAPP_APP_SECRET"),
        "verify_token": os.getenv("WHATSAPP_VERIFY_TOKEN"),
        "version": os.getenv("WHATSAPP_API_VERSION", "v23.0"),
    }


def meta_configured() -> bool:
    cfg = _config()
    return bool(cfg["token"] and cfg["phone_number_id"])


def is_configured() -> bool:
    if meta_configured():
        return True
    from utils import twilio_whatsapp_client
    return twilio_whatsapp_client.is_configured()


def display_number() -> Optional[str]:
    """Public number shown in the UI for 'Chat on WhatsApp' (digits only)."""
    number = os.getenv("WHATSAPP_DISPLAY_NUMBER", "")
    digits = "".join(ch for ch in number if ch.isdigit())
    if digits and meta_configured():
        return digits
    from utils import twilio_whatsapp_client
    if twilio_whatsapp_client.is_configured():
        return twilio_whatsapp_client.display_number() or digits or None
    return digits or None


def verify_token_matches(token: Optional[str]) -> bool:
    expected = _config()["verify_token"]
    return bool(expected) and hmac.compare_digest(expected, token or "")


def signature_is_valid(raw_body: bytes, signature_header: Optional[str]) -> bool:
    """
    Check X-Hub-Signature-256 (HMAC-SHA256 of the raw body with the app secret).
    If no app secret is configured the check is skipped (logged as a warning).
    """
    secret = _config()["app_secret"]
    if not secret:
        logger.warning("WHATSAPP_APP_SECRET not set: webhook signature not verified")
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.split("=", 1)[1])


def _truncate(text: str, limit: int) -> str:
    text = text or ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def to_graph_payload(to: str, message: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert the bot's message dict into a Cloud API payload.

    Message shapes:
        {"type": "text", "text": "..."}
        {"type": "buttons", "text": "...", "buttons": [{"id", "title"}]}         (max 3)
        {"type": "list", "text": "...", "button": "...", "rows": [{"id", "title", "description"}]}  (max 10)
    """
    base = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to}
    kind = message.get("type")

    if kind == "buttons":
        return {**base, "type": "interactive", "interactive": {
            "type": "button",
            "body": {"text": _truncate(message["text"], MAX_INTERACTIVE_BODY)},
            "action": {"buttons": [
                {"type": "reply", "reply": {"id": b["id"][:256], "title": _truncate(b["title"], MAX_BUTTON_TITLE)}}
                for b in message["buttons"][:3]
            ]},
        }}

    if kind == "list":
        return {**base, "type": "interactive", "interactive": {
            "type": "list",
            "body": {"text": _truncate(message["text"], MAX_INTERACTIVE_BODY)},
            "action": {
                "button": _truncate(message.get("button", "Choose"), MAX_BUTTON_TITLE),
                "sections": [{"title": _truncate(message.get("section", "Options"), MAX_ROW_TITLE), "rows": [
                    {
                        "id": r["id"][:200],
                        "title": _truncate(r["title"], MAX_ROW_TITLE),
                        **({"description": _truncate(r["description"], MAX_ROW_DESCRIPTION)} if r.get("description") else {}),
                    }
                    for r in message["rows"][:10]
                ]}],
            },
        }}

    return {**base, "type": "text", "text": {"preview_url": False, "body": _truncate(message.get("text", ""), MAX_TEXT)}}


def upload_media(content: bytes, mime: str, filename: str = "reply.ogg") -> Optional[str]:
    """Upload a file (e.g. a voice reply) and return its WhatsApp media id."""
    cfg = _config()
    try:
        response = httpx.post(
            f"{GRAPH_URL}/{cfg['version']}/{cfg['phone_number_id']}/media",
            headers={"Authorization": f"Bearer {cfg['token']}"},
            data={"messaging_product": "whatsapp", "type": mime},
            files={"file": (filename, content, mime)},
            timeout=30,
        )
        response.raise_for_status()
        return response.json().get("id")
    except httpx.HTTPError as e:
        logger.error("WhatsApp media upload failed: %s", e)
        return None


def send_message(to: str, message: Dict[str, Any]) -> bool:
    """Send one message. Returns False (without raising) when not configured or on error."""
    cfg = _config()
    if not is_configured():
        logger.info("WhatsApp key not set: not sending %s message to %s", message.get("type"), _mask(to))
        return False

    if message.get("type") == "audio":
        import base64

        media_id = upload_media(base64.b64decode(message["audio_base64"]), message.get("mime", "audio/ogg"))
        if not media_id:
            return False
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to,
                   "type": "audio", "audio": {"id": media_id}}
    elif message.get("type") == "document":
        import base64

        pdf_bytes: Optional[bytes] = None
        if message.get("document_base64"):
            pdf_bytes = base64.b64decode(message["document_base64"])
        elif message.get("session_id"):
            from utils.pdf_filler import build_session_bundle_pdf
            from utils.scheme_store import get_scheme_store
            from utils.stores import SessionStore

            pdf_bytes = build_session_bundle_pdf(
                SessionStore().get_session(message["session_id"]),
                get_scheme_store(),
            )
        if not pdf_bytes:
            return False
        filename = message.get("filename", "NitiSarathi_Forms.pdf")
        media_id = upload_media(pdf_bytes, message.get("mime", "application/pdf"), filename=filename)
        if not media_id:
            return False
        doc_obj: Dict[str, Any] = {"id": media_id, "filename": filename}
        if message.get("caption"):
            doc_obj["caption"] = _truncate(message["caption"], MAX_INTERACTIVE_BODY)
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to,
                   "type": "document", "document": doc_obj}
    else:
        payload = to_graph_payload(to, message)

    url = f"{GRAPH_URL}/{cfg['version']}/{cfg['phone_number_id']}/messages"
    try:
        response = httpx.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {cfg['token']}"},
            timeout=20,
        )
        if response.status_code >= 400:
            logger.error("WhatsApp send failed (%s): %s", response.status_code, response.text[:300])
            return False
        return True
    except httpx.HTTPError as e:
        logger.error("WhatsApp send error: %s", e)
        return False


def send_messages(to: str, messages: List[Dict[str, Any]]) -> None:
    for message in messages:
        send_message(to, message)


def mark_as_read(message_id: str) -> None:
    """Show blue ticks so the user knows we're working on it."""
    cfg = _config()
    if not is_configured() or not message_id:
        return
    try:
        httpx.post(
            f"{GRAPH_URL}/{cfg['version']}/{cfg['phone_number_id']}/messages",
            json={"messaging_product": "whatsapp", "status": "read", "message_id": message_id},
            headers={"Authorization": f"Bearer {cfg['token']}"},
            timeout=10,
        )
    except httpx.HTTPError:
        pass


def download_media(media_id: str) -> Optional[bytes]:
    """Fetch a voice note / media file by id (two calls: metadata, then the file)."""
    cfg = _config()
    if not is_configured():
        return None
    headers = {"Authorization": f"Bearer {cfg['token']}"}
    try:
        meta = httpx.get(f"{GRAPH_URL}/{cfg['version']}/{media_id}", headers=headers, timeout=20)
        meta.raise_for_status()
        media_url = meta.json().get("url")
        if not media_url:
            return None
        file_response = httpx.get(media_url, headers=headers, timeout=60)
        file_response.raise_for_status()
        return file_response.content
    except httpx.HTTPError as e:
        logger.error("WhatsApp media download failed: %s", e)
        return None


def _mask(phone: str) -> str:
    return f"…{phone[-4:]}" if phone else "?"
