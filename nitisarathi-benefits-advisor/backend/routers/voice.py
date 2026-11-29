"""
Voice API endpoints
Audio transcription and text-to-speech
"""
import base64
from typing import Optional
from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from backend.dependencies import get_settings
from config.local_mode import is_local_mode
from utils import speech_to_text

router = APIRouter()


def _require_server_voice():
    """Server-side voice needs AWS keys; in local mode the browser handles speech."""
    if is_local_mode():
        raise HTTPException(
            status_code=503,
            detail="Voice key not set: server-side speech is disabled in local mode. Use browser voice."
        )

# Request/Response Models
class TranscribeRequest(BaseModel):
    """Audio transcription request"""
    audio_base64: str
    language: str = "hi"
    format: str = "webm"

class TranscribeResponse(BaseModel):
    """Transcription response"""
    text: str
    language: str
    confidence: Optional[float] = None

class SynthesizeRequest(BaseModel):
    """Text-to-speech request"""
    text: str
    language: str = "hi"
    voice: str = "female"

class SynthesizeResponse(BaseModel):
    """TTS response"""
    audio_base64: str
    format: str = "mp3"
    duration_seconds: Optional[float] = None

@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_audio_endpoint(request: TranscribeRequest):
    """Transcribe audio to text"""
    audio_bytes = base64.b64decode(request.audio_base64)
    if is_local_mode() and speech_to_text.is_available():
        return TranscribeResponse(text=speech_to_text.transcribe(audio_bytes, request.language), language=request.language)
    _require_server_voice()
    try:
        from utils.transcribe_client import transcribe_audio as do_transcribe

        # Transcribe using AWS Transcribe (function takes bytes directly)
        text = do_transcribe(audio_bytes, request.language)

        return TranscribeResponse(
            text=text,
            language=request.language,
            confidence=None  # Not returned by function
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@router.post("/transcribe-file", response_model=TranscribeResponse)
async def transcribe_audio_file(
    file: UploadFile = File(...),
    language: str = Form("hi")
):
    """Transcribe uploaded audio file"""
    _require_server_voice()
    try:
        from utils.transcribe_client import transcribe_audio as do_transcribe

        # Read file content directly
        content = await file.read()

        # Transcribe (function takes bytes directly and handles format conversion)
        text = do_transcribe(content, language)

        return TranscribeResponse(
            text=text,
            language=language,
            confidence=None  # Not returned by function
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@router.post("/synthesize", response_model=SynthesizeResponse)
async def synthesize_speech_endpoint(request: SynthesizeRequest):
    """Convert text to speech"""
    _require_server_voice()
    try:
        from utils.transcribe_client import synthesize_speech as do_synthesize

        # Synthesize speech (function returns bytes directly)
        audio_bytes = do_synthesize(request.text, request.language)

        # Encode audio to base64
        audio_base64 = base64.b64encode(audio_bytes).decode("utf-8")

        return SynthesizeResponse(
            audio_base64=audio_base64,
            format="mp3",
            duration_seconds=None  # Not returned by function
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Speech synthesis failed: {str(e)}")

@router.get("/languages")
async def get_supported_languages():
    """Get list of supported languages for voice"""
    return {
        "languages": [
            {"code": "hi", "name": "Hindi", "name_native": "हिन्दी"},
            {"code": "en", "name": "English", "name_native": "English"},
            {"code": "mr", "name": "Marathi", "name_native": "मराठी"}
        ],
        "default": "hi"
    }
