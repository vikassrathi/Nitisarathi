"""
Azure AI clients (all optional; each feature falls back when its key is missing)

- Azure AI Foundry models (AZURE_AI_ENDPOINT + AZURE_AI_KEY):
    chat()        -> chat model: understanding free-form answers, summaries
    transcribe()  -> transcription model: backup speech-to-text
- Azure AI Speech (AZURE_SPEECH_KEY + AZURE_SPEECH_REGION):
    speech_to_text() -> hi-IN / mr-IN / en-IN recognition (~1-2 s)
    text_to_speech() -> neural Hindi/Marathi/English voices (OGG/Opus, WhatsApp voice notes)
"""
import logging
import os
import subprocess
import tempfile
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

LOCALES = {"hi": "hi-IN", "mr": "mr-IN", "en": "en-IN"}
VOICES = {
    "hi": "hi-IN-Priya:MAI-Voice-2.1-Flash",
    "mr": "mr-IN-AarohiNeural",
    "en": "en-IN-Priya:MAI-Voice-2.1",
}
FALLBACK_VOICES = {
    "hi": "hi-IN-SwaraNeural",
    "mr": "mr-IN-AarohiNeural",
    "en": "en-IN-NeerjaNeural",
}


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


# ---------- Azure AI Foundry models ----------

def llm_configured() -> bool:
    return bool(_env("AZURE_AI_ENDPOINT") and _env("AZURE_AI_KEY") and _env("AZURE_AI_CHAT_DEPLOYMENT"))


def transcribe_configured() -> bool:
    return bool(_env("AZURE_AI_ENDPOINT") and _env("AZURE_AI_KEY") and _env("AZURE_AI_TRANSCRIBE_DEPLOYMENT"))


def _deployment_url(deployment: str, path: str) -> str:
    endpoint = _env("AZURE_AI_ENDPOINT").rstrip("/")
    version = _env("AZURE_AI_API_VERSION", "2025-04-01-preview")
    return f"{endpoint}/openai/deployments/{deployment}/{path}?api-version={version}"


def chat(prompt: str, system_prompt: Optional[str] = None, max_tokens: int = 1024,
         temperature: float = 0.3, json_mode: bool = False) -> str:
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    response = httpx.post(
        _deployment_url(_env("AZURE_AI_CHAT_DEPLOYMENT"), "chat/completions"),
        json=body,
        headers={"api-key": _env("AZURE_AI_KEY")},
        timeout=60,
    )
    if response.status_code == 429:
        raise RuntimeError("Rate limit exceeded. Please retry later.")
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"] or ""


def transcribe(audio_bytes: bytes, language: Optional[str] = None, filename: str = "audio.ogg") -> str:
    data = {"language": language} if language in LOCALES else {}
    response = httpx.post(
        _deployment_url(_env("AZURE_AI_TRANSCRIBE_DEPLOYMENT"), "audio/transcriptions"),
        headers={"api-key": _env("AZURE_AI_KEY")},
        files={"file": (filename, audio_bytes)},
        data=data,
        timeout=60,
    )
    response.raise_for_status()
    return (response.json().get("text") or "").strip()


# ---------- Azure AI Speech ----------

def speech_configured() -> bool:
    return bool(_env("AZURE_SPEECH_KEY") and _env("AZURE_SPEECH_REGION"))


def to_ogg_opus(audio_bytes: bytes) -> bytes:
    """Azure Speech short-audio REST accepts OGG/Opus or WAV; convert anything else (e.g. browser WebM)."""
    if audio_bytes[:4] == b"OggS":
        return audio_bytes
    with tempfile.NamedTemporaryFile(suffix=".in") as src, tempfile.NamedTemporaryFile(suffix=".ogg") as dst:
        src.write(audio_bytes)
        src.flush()
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", src.name, "-ac", "1", "-ar", "16000",
             "-c:a", "libopus", "-b:a", "24k", dst.name],
            check=True, timeout=30,
        )
        return open(dst.name, "rb").read()


def speech_to_text(audio_bytes: bytes, language: Optional[str] = None) -> str:
    region = _env("AZURE_SPEECH_REGION")
    locale = LOCALES.get(language or "", "hi-IN")
    response = httpx.post(
        f"https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1",
        params={"language": locale, "format": "simple"},
        headers={
            "Ocp-Apim-Subscription-Key": _env("AZURE_SPEECH_KEY"),
            "Content-Type": "audio/ogg; codecs=opus",
        },
        content=to_ogg_opus(audio_bytes),
        timeout=30,
    )
    response.raise_for_status()
    result = response.json()
    if result.get("RecognitionStatus") != "Success":
        logger.info("Azure Speech: %s", result.get("RecognitionStatus"))
        return ""
    return (result.get("DisplayText") or "").strip()


def _build_expressive_ssml(text: str, lang: str, expressive: bool = True) -> str:
    from xml.sax.saxutils import escape

    voice = VOICES[lang] if expressive else FALLBACK_VOICES[lang]
    safe = escape((text or "")[:1500])
    if expressive and lang == "hi":
        return (
            f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' "
            f"xmlns:mstts='https://www.w3.org/2001/mstts' xml:lang='{LOCALES[lang]}'>"
            f"<voice name='{voice}'>"
            f"<mstts:express-as style='happy'>{safe}</mstts:express-as>"
            f"</voice></speak>"
        )
    if expressive and lang == "en":
        return (
            f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' "
            f"xml:lang='{LOCALES[lang]}'>"
            f"<voice name='{voice}'>{safe}</voice></speak>"
        )
    if lang in ("en", "hi"):
        return (
            f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' "
            f"xmlns:mstts='https://www.w3.org/2001/mstts' xml:lang='{LOCALES[lang]}'>"
            f"<voice name='{voice}'>"
            f"<mstts:express-as style='cheerful'>{safe}</mstts:express-as>"
            f"</voice></speak>"
        )
    return (
        f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='{LOCALES[lang]}'>"
        f"<voice name='{voice}'>{safe}</voice></speak>"
    )


def text_to_speech(text: str, language: str = "hi") -> Optional[bytes]:
    """Expressive neural voice bytes (OGG/Opus) via Azure MAI-Voice-2.1, falling back cleanly."""
    if not speech_configured() or not text or not text.strip():
        return None

    lang = language if language in VOICES else "hi"
    for expressive in (True, False):
        ssml = _build_expressive_ssml(text, lang, expressive=expressive)
        try:
            response = httpx.post(
                f"https://{_env('AZURE_SPEECH_REGION')}.tts.speech.microsoft.com/cognitiveservices/v1",
                headers={
                    "Ocp-Apim-Subscription-Key": _env("AZURE_SPEECH_KEY"),
                    "Content-Type": "application/ssml+xml",
                    "X-Microsoft-OutputFormat": "ogg-24khz-16bit-mono-opus",
                    "User-Agent": "nitisarathi",
                },
                content=ssml.encode("utf-8"),
                timeout=30,
            )
            response.raise_for_status()
            return response.content
        except httpx.HTTPError as e:
            logger.warning("Azure TTS attempt (expressive=%s) failed: %s", expressive, e)
    return None
