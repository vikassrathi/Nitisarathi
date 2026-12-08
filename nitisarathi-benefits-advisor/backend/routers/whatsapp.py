"""
WhatsApp channel endpoints (Meta WhatsApp Cloud API)

GET  /api/whatsapp/webhook   Meta's verification handshake
POST /api/whatsapp/webhook   Incoming messages (signature-checked, processed in the background)
POST /api/whatsapp/simulate  Run the bot without WhatsApp keys (returns the replies as JSON)
GET  /api/whatsapp/status    What is configured
"""
import base64
import json
import logging
import threading
from collections import OrderedDict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel

from utils import speech_to_text, twilio_whatsapp_client, whatsapp_client

logger = logging.getLogger(__name__)
router = APIRouter()

# Meta retries deliveries; remember recent message ids so each is handled once
_seen_ids: "OrderedDict[str, None]" = OrderedDict()
_seen_lock = threading.Lock()
_SEEN_MAX = 2000


def _first_time(message_id: str) -> bool:
    with _seen_lock:
        if message_id in _seen_ids:
            return False
        _seen_ids[message_id] = None
        if len(_seen_ids) > _SEEN_MAX:
            _seen_ids.popitem(last=False)
        return True


@router.get("/webhook")
async def verify_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    """Meta calls this once when you save the webhook URL in the app dashboard."""
    if hub_mode == "subscribe" and whatsapp_client.verify_token_matches(hub_verify_token):
        return PlainTextResponse(hub_challenge or "")
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    raw = await request.body()
    if not whatsapp_client.signature_is_valid(raw, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for message in value.get("messages", []) or []:
                if message.get("id") and _first_time(message["id"]):
                    background_tasks.add_task(_process_incoming, message)
            # value["statuses"] (sent/delivered/read receipts) are ignored

    # Reply fast; Meta retries if the webhook is slow
    return {"status": "received"}


def _process_incoming(message: Dict[str, Any]) -> None:
    """Runs in a worker thread: transcribe, run the pipeline, send replies."""
    from backend.whatsapp_bot import WhatsAppBot

    phone = message.get("from", "")
    kind = message.get("type")
    whatsapp_client.mark_as_read(message.get("id", ""))

    text = reply_id = None
    audio = None
    unsupported = False

    if kind == "text":
        text = (message.get("text") or {}).get("body")
    elif kind == "audio":
        audio = whatsapp_client.download_media((message.get("audio") or {}).get("id", "")) or b""
    elif kind == "interactive":
        interactive = message.get("interactive") or {}
        reply = interactive.get("button_reply") or interactive.get("list_reply") or {}
        reply_id = reply.get("id") or reply.get("title")
    elif kind == "button":
        button = message.get("button") or {}
        reply_id = button.get("payload") or button.get("text")
    else:
        unsupported = True

    replies = WhatsAppBot().handle_message(phone, text=text, audio=audio, reply_id=reply_id, unsupported=unsupported)
    whatsapp_client.send_messages(phone, replies)


class SimulateRequest(BaseModel):
    phone: str = "919999999999"
    text: Optional[str] = None
    reply_id: Optional[str] = None
    audio_base64: Optional[str] = None
    # Set by the website (language already chosen there): skips the language buttons
    language: Optional[str] = None


class SimulateResponse(BaseModel):
    replies: List[Dict[str, Any]]
    session_id: Optional[str] = None
    complete: bool = False


@router.post("/simulate", response_model=SimulateResponse)
def simulate(request: SimulateRequest):
    """
    Talk to the WhatsApp bot without WhatsApp: same logic, replies returned as JSON.
    Used for local testing and the in-app WhatsApp demo.
    """
    from backend.whatsapp_bot import WhatsAppBot

    audio = base64.b64decode(request.audio_base64) if request.audio_base64 else None
    language = request.language if request.language in ("en", "hi", "mr") else None
    bot = WhatsAppBot()
    replies = bot.handle_message(
        "sim-" + request.phone, text=request.text, audio=audio, reply_id=request.reply_id, language=language
    )
    return SimulateResponse(replies=replies, session_id=bot.session_id, complete=bot.completed)


@router.get("/media/{media_id}.ogg")
async def get_temp_audio(media_id: str):
    """Serve short-lived generated TTS audio clips for Twilio WhatsApp MediaUrl."""
    audio_bytes = twilio_whatsapp_client.get_temp_audio(media_id)
    if not audio_bytes:
        raise HTTPException(status_code=404, detail="Audio clip expired or not found")
    return Response(content=audio_bytes, media_type="audio/ogg")


def _process_twilio_incoming(
    from_addr: str,
    body: Optional[str],
    media_url: Optional[str],
    media_type: Optional[str],
    public_base_url: str,
) -> None:
    from backend.whatsapp_bot import WhatsAppBot

    phone = from_addr.replace("whatsapp:", "").strip()
    audio: Optional[bytes] = None
    unsupported = False
    text: Optional[str] = (body or "").strip() or None

    if media_url and (media_type or "").startswith("audio/"):
        audio = twilio_whatsapp_client.download_media(media_url) or b""
    elif media_url and text is None:
        unsupported = True

    if text and not unsupported and audio is None:
        text = twilio_whatsapp_client.resolve_user_choice(phone, text)

    replies = WhatsAppBot().handle_message(
        f"tw-{phone}", text=text, audio=audio, unsupported=unsupported
    )
    payloads = twilio_whatsapp_client.format_replies_for_twilio(
        phone, replies, public_base_url=public_base_url
    )
    twilio_whatsapp_client.send_messages(from_addr, payloads)


@router.post("/twilio")
async def receive_twilio_webhook(request: Request, background_tasks: BackgroundTasks):
    """Twilio WhatsApp Sandbox / Sender webhook (application/x-www-form-urlencoded)."""
    form = await request.form()
    from_addr = str(form.get("From") or "").strip()
    if not from_addr:
        raise HTTPException(status_code=400, detail="Missing From")

    message_sid = str(form.get("MessageSid") or "").strip()
    body = str(form.get("Body") or "")
    num_media = int(str(form.get("NumMedia") or "0") or 0)
    media_url = str(form.get("MediaUrl0") or "") if num_media > 0 else None
    media_type = str(form.get("MediaContentType0") or "") if num_media > 0 else None
    base_url = str(request.base_url).rstrip("/")

    if not message_sid or _first_time(f"tw-{message_sid}"):
        background_tasks.add_task(
            _process_twilio_incoming, from_addr, body, media_url, media_type, base_url
        )

    return Response(content="<Response></Response>", media_type="application/xml")


class TwilioSimulateRequest(BaseModel):
    phone: str = "919999999999"
    text: Optional[str] = None
    audio_base64: Optional[str] = None


@router.post("/twilio/simulate")
def simulate_twilio(request: TwilioSimulateRequest, http_req: Request):
    """Simulate the exact Twilio WhatsApp numbered-choice + MediaUrl flow without Twilio keys."""
    from backend.whatsapp_bot import WhatsAppBot

    phone = request.phone.replace("whatsapp:", "").strip()
    audio = base64.b64decode(request.audio_base64) if request.audio_base64 else None
    text = twilio_whatsapp_client.resolve_user_choice(phone, request.text) if request.text else None
    bot = WhatsAppBot()
    replies = bot.handle_message(f"tw-sim-{phone}", text=text, audio=audio)
    payloads = twilio_whatsapp_client.format_replies_for_twilio(
        phone, replies, public_base_url=str(http_req.base_url).rstrip("/")
    )
    return {
        "replies": replies,
        "twilio_payloads": payloads,
        "session_id": bot.session_id,
        "complete": bot.completed,
    }


@router.get("/status")
async def status():
    provider = (
        "twilio"
        if twilio_whatsapp_client.is_configured()
        else ("meta" if whatsapp_client.meta_configured() else None)
    )
    return {
        "configured": whatsapp_client.is_configured(),
        "provider": provider,
        "display_number": whatsapp_client.display_number(),
        "sandbox_join": twilio_whatsapp_client.sandbox_join_code(),
        "voice_notes": speech_to_text.is_available(),
        "signature_check": bool(whatsapp_client._config()["app_secret"]),
    }
