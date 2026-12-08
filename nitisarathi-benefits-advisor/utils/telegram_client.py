"""
Telegram Bot API client for NitiSarathi.

Supports:
- Text messages (safe HTML formatting with automatic plain-text fallback)
- InlineKeyboard buttons & option lists (callback_data <= 64 bytes)
- Voice note download (getFile) and outgoing voice replies (sendVoice .ogg)
- Direct pre-filled PDF delivery inside chat (sendDocument multipart upload)
- Webhook registration & secret header validation
"""
import base64
import hmac
import html
import logging
import os
import re
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

BOT_API_URL = "https://api.telegram.org"
MAX_TEXT = 4096
MAX_CAPTION = 1024


def _config() -> Dict[str, str]:
    return {
        "token": os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        "username": os.getenv("TELEGRAM_BOT_USERNAME", "").strip().lstrip("@"),
        "webhook_secret": os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip(),
    }


def is_configured() -> bool:
    return bool(_config()["token"])


def bot_username() -> Optional[str]:
    return _config()["username"] or None


def secret_is_valid(header_value: Optional[str]) -> bool:
    expected = _config()["webhook_secret"]
    if not expected:
        return True
    return bool(header_value) and hmac.compare_digest(expected, header_value)


def _api_url(method: str) -> str:
    return f"{BOT_API_URL}/bot{_config()['token']}/{method}"


def _format_html(text: str) -> str:
    """Convert WhatsApp-style *bold* and standalone _italic_ to Telegram-safe HTML."""
    escaped = html.escape(text or "", quote=False)
    escaped = re.sub(r"\*([^*\n]+)\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(^|[\s(>])_([^_\n]+)_(?=[\s.,!?;:)<]|$)", r"\1<i>\2</i>", escaped)
    return escaped[:MAX_TEXT]


def _inline_keyboard(options: List[Dict[str, str]], per_row: int = 2) -> Dict[str, Any]:
    rows: List[List[Dict[str, str]]] = []
    current: List[Dict[str, str]] = []
    for opt in options:
        title = str(opt.get("title") or opt.get("id") or "")[:64]
        data = str(opt.get("id") or title).encode("utf-8")[:64].decode("utf-8", errors="ignore")
        current.append({"text": title, "callback_data": data})
        if len(current) >= per_row:
            rows.append(current)
            current = []
    if current:
        rows.append(current)
    return {"inline_keyboard": rows}


def to_telegram_payloads(chat_id: int | str, message: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a channel-agnostic bot reply dict into a normalized Telegram send spec."""
    kind = message.get("type")
    if kind in ("buttons", "list"):
        items = message.get("buttons", []) if kind == "buttons" else message.get("rows", [])
        per_row = 2 if len(items) <= 4 else 1
        return {
            "method": "sendMessage",
            "json": {
                "chat_id": chat_id,
                "text": _format_html(message.get("text", "")),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
                "reply_markup": _inline_keyboard(items, per_row=per_row),
            },
            "fallback_text": (message.get("text") or "")[:MAX_TEXT],
        }
    if kind == "document":
        return {"method": "sendDocument", "chat_id": chat_id, "message": message}
    if kind == "audio":
        return {"method": "sendVoice", "chat_id": chat_id, "message": message}
    return {
        "method": "sendMessage",
        "json": {
            "chat_id": chat_id,
            "text": _format_html(message.get("text", "")),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        "fallback_text": (message.get("text") or "")[:MAX_TEXT],
    }


def send_chat_action(chat_id: int | str, action: str = "typing") -> None:
    if not is_configured():
        return
    try:
        httpx.post(_api_url("sendChatAction"), json={"chat_id": chat_id, "action": action}, timeout=8)
    except httpx.HTTPError:
        pass


def answer_callback_query(callback_query_id: str) -> None:
    if not is_configured() or not callback_query_id:
        return
    try:
        httpx.post(_api_url("answerCallbackQuery"), json={"callback_query_id": callback_query_id}, timeout=8)
    except httpx.HTTPError:
        pass


def download_file(file_id: str) -> Optional[bytes]:
    """Download a Telegram voice/media file by file_id."""
    if not is_configured() or not file_id:
        return None
    try:
        meta = httpx.get(_api_url("getFile"), params={"file_id": file_id}, timeout=15)
        meta.raise_for_status()
        file_path = (meta.json().get("result") or {}).get("file_path")
        if not file_path:
            return None
        file_resp = httpx.get(f"{BOT_API_URL}/file/bot{_config()['token']}/{file_path}", timeout=45)
        file_resp.raise_for_status()
        return file_resp.content
    except httpx.HTTPError as e:
        logger.error("Telegram file download failed: %s", e)
        return None


def send_message(chat_id: int | str, message: Dict[str, Any]) -> bool:
    if not is_configured():
        logger.info("TELEGRAM_BOT_TOKEN not set: skipping %s message", message.get("type"))
        return False

    spec = to_telegram_payloads(chat_id, message)
    method = spec["method"]
    try:
        if method == "sendMessage":
            payload = spec["json"]
            resp = httpx.post(_api_url("sendMessage"), json=payload, timeout=20)
            if resp.status_code == 400:
                # Fallback cleanly without HTML parse_mode if an entity was malformed
                plain = {k: v for k, v in payload.items() if k != "parse_mode"}
                plain["text"] = spec["fallback_text"]
                resp = httpx.post(_api_url("sendMessage"), json=plain, timeout=20)
            if resp.status_code >= 400:
                logger.error("Telegram sendMessage failed (%s): %s", resp.status_code, resp.text[:300])
                return False
            return True

        if method == "sendDocument":
            msg = spec["message"]
            doc_bytes: Optional[bytes] = None
            mime = msg.get("mime", "application/pdf")
            if msg.get("document_base64"):
                doc_bytes = base64.b64decode(msg["document_base64"])
            elif msg.get("session_id"):
                from utils.pdf_filler import build_session_bundle_pdf, build_session_forms_zip
                from utils.scheme_store import get_scheme_store
                from utils.stores import SessionStore

                sess = SessionStore().get_session(msg["session_id"])
                store = get_scheme_store()
                if mime == "application/zip" or str(msg.get("filename", "")).endswith(".zip"):
                    zip_res = build_session_forms_zip(sess, store)
                    doc_bytes = zip_res[0] if zip_res else None
                    mime = "application/zip"
                else:
                    doc_bytes = build_session_bundle_pdf(sess, store)
            if not doc_bytes:
                return False
            default_ext = ".zip" if mime == "application/zip" else ".pdf"
            filename = msg.get("filename", f"NitiSarathi_Forms{default_ext}")
            caption = _format_html(msg.get("caption") or "")[:MAX_CAPTION]
            resp = httpx.post(
                _api_url("sendDocument"),
                data={"chat_id": str(chat_id), "caption": caption, "parse_mode": "HTML"},
                files={"document": (filename, doc_bytes, mime)},
                timeout=45,
            )
            if resp.status_code == 400:
                resp = httpx.post(
                    _api_url("sendDocument"),
                    data={"chat_id": str(chat_id), "caption": (msg.get("caption") or "")[:MAX_CAPTION]},
                    files={"document": (filename, doc_bytes, mime)},
                    timeout=45,
                )
            if resp.status_code >= 400:
                logger.error("Telegram sendDocument failed (%s): %s", resp.status_code, resp.text[:300])
                return False
            return True

        if method == "sendVoice":
            msg = spec["message"]
            audio_b64 = msg.get("audio_base64")
            if not audio_b64:
                return False
            audio_bytes = base64.b64decode(audio_b64)
            resp = httpx.post(
                _api_url("sendVoice"),
                data={"chat_id": str(chat_id)},
                files={"voice": ("reply.ogg", audio_bytes, "audio/ogg")},
                timeout=30,
            )
            if resp.status_code >= 400:
                logger.error("Telegram sendVoice failed (%s): %s", resp.status_code, resp.text[:300])
                return False
            return True
    except httpx.HTTPError as e:
        logger.error("Telegram %s error: %s", method, e)
        return False
    return False


def send_messages(chat_id: int | str, messages: List[Dict[str, Any]]) -> None:
    for msg in messages:
        send_message(chat_id, msg)


def set_webhook(webhook_url: str, secret_token: Optional[str] = None) -> Dict[str, Any]:
    if not is_configured():
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    payload: Dict[str, Any] = {
        "url": webhook_url,
        "allowed_updates": ["message", "callback_query"],
    }
    if secret_token:
        payload["secret_token"] = secret_token
    resp = httpx.post(_api_url("setWebhook"), json=payload, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_me() -> Dict[str, Any]:
    if not is_configured():
        return {}
    resp = httpx.get(_api_url("getMe"), timeout=15)
    resp.raise_for_status()
    return resp.json().get("result") or {}
