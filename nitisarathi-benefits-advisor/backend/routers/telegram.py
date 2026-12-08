"""
Telegram Bot channel endpoints.

POST /api/telegram/webhook   Incoming Telegram updates (message / voice / callback_query)
POST /api/telegram/simulate  Run the Telegram flow locally without a bot token
GET  /api/telegram/status    Configuration status
"""
import base64
import json
import logging
import threading
from collections import OrderedDict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel

from utils import speech_to_text, telegram_client

logger = logging.getLogger(__name__)
router = APIRouter()

_seen_updates: "OrderedDict[int, None]" = OrderedDict()
_seen_lock = threading.Lock()
_SEEN_MAX = 2000


def _first_time(update_id: int) -> bool:
    with _seen_lock:
        if update_id in _seen_updates:
            return False
        _seen_updates[update_id] = None
        if len(_seen_updates) > _SEEN_MAX:
            _seen_updates.popitem(last=False)
        return True


def _normalize_telegram_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return text
    stripped = text.strip()
    if stripped.startswith("/start") or stripped.lower() in {"/new", "/restart", "/reset"}:
        return "restart"
    return text


def _process_update(update: Dict[str, Any]) -> None:
    from backend.whatsapp_bot import WhatsAppBot

    cb = update.get("callback_query")
    if cb:
        telegram_client.answer_callback_query(cb.get("id", ""))
        msg = cb.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        reply_id = cb.get("data")
        if chat_id is None:
            return
        telegram_client.send_chat_action(chat_id, "typing")
        replies = WhatsAppBot().handle_message(f"tg-{chat_id}", reply_id=reply_id, channel="telegram")
        telegram_client.send_messages(chat_id, replies)
        return

    msg = update.get("message")
    if not msg:
        return
    chat_id = (msg.get("chat") or {}).get("id")
    if chat_id is None:
        return

    text = _normalize_telegram_text(msg.get("text") or msg.get("caption"))
    audio: Optional[bytes] = None
    unsupported = False

    voice = msg.get("voice") or msg.get("audio")
    if voice and voice.get("file_id"):
        telegram_client.send_chat_action(chat_id, "record_voice")
        audio = telegram_client.download_file(voice["file_id"]) or b""
    elif text is None:
        unsupported = True
    else:
        telegram_client.send_chat_action(chat_id, "typing")

    replies = WhatsAppBot().handle_message(
        f"tg-{chat_id}", text=text, audio=audio, unsupported=unsupported, channel="telegram"
    )
    telegram_client.send_messages(chat_id, replies)


@router.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    if not telegram_client.secret_is_valid(request.headers.get("X-Telegram-Bot-Api-Secret-Token")):
        raise HTTPException(status_code=401, detail="Invalid secret token")

    raw = await request.body()
    try:
        update = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    update_id = update.get("update_id")
    if isinstance(update_id, int):
        if _first_time(update_id):
            background_tasks.add_task(_process_update, update)
    elif update.get("message") or update.get("callback_query"):
        background_tasks.add_task(_process_update, update)

    return {"ok": True}


class TelegramSimulateRequest(BaseModel):
    chat_id: str = "demo-user"
    text: Optional[str] = None
    reply_id: Optional[str] = None
    audio_base64: Optional[str] = None
    language: Optional[str] = None


class TelegramSimulateResponse(BaseModel):
    replies: List[Dict[str, Any]]
    telegram_payloads: List[Dict[str, Any]]
    session_id: Optional[str] = None
    complete: bool = False


@router.post("/simulate", response_model=TelegramSimulateResponse)
def simulate(request: TelegramSimulateRequest):
    """Run the Telegram bot locally without calling Telegram API."""
    from backend.whatsapp_bot import WhatsAppBot

    audio = base64.b64decode(request.audio_base64) if request.audio_base64 else None
    language = request.language if request.language in ("en", "hi", "mr") else None
    text = _normalize_telegram_text(request.text)
    bot = WhatsAppBot()
    replies = bot.handle_message(
        f"tg-sim-{request.chat_id}",
        text=text,
        audio=audio,
        reply_id=request.reply_id,
        language=language,
        channel="telegram",
    )
    payloads = [telegram_client.to_telegram_payloads(request.chat_id, r) for r in replies]
    return TelegramSimulateResponse(
        replies=replies,
        telegram_payloads=payloads,
        session_id=bot.session_id,
        complete=bot.completed,
    )


@router.get("/status")
async def status():
    return {
        "configured": telegram_client.is_configured(),
        "bot_username": telegram_client.bot_username(),
        "voice_notes": speech_to_text.is_available(),
        "secret_check": bool(telegram_client._config()["webhook_secret"]),
    }
