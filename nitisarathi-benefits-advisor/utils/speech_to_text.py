"""
Server-side speech-to-text for WhatsApp voice notes and the web mic.

Provider chain (first configured one that succeeds):
  1. Azure AI Speech (hi-IN / mr-IN / en-IN)         AZURE_SPEECH_KEY
  2. Azure AI transcription model (Foundry)        AZURE_AI_KEY + deployment
  3. Local speech model (keyless, CPU)              model cached in LOCAL_STT_CACHE_DIR

Env:
    LOCAL_STT_MODEL      tiny | base | small (default) | medium
    LOCAL_STT_CACHE_DIR  model cache directory (default /models)
    LOCAL_STT_PRELOAD    true to load the model at startup
"""
import logging
import os
import tempfile
import threading
import time
from typing import Optional

logger = logging.getLogger(__name__)

_model = None
_model_lock = threading.Lock()

# Hint text nudges the local model toward Devanagari output and domain words
_PROMPTS = {
    "hi": "मध्य प्रदेश, उत्तर प्रदेश, बिहार, राजस्थान, महाराष्ट्र, गुजरात, इंदौर, पटना, लखनऊ। "
          "सरकारी योजना, राशन कार्ड, बीपीएल, अंत्योदय, किसान, मजदूर, गाँव, शहर, लाख, एकड़, कच्चा, पक्का।",
    "mr": "महाराष्ट्र, पुणे, नाशिक, नागपूर, औरंगाबाद। "
          "सरकारी योजना, रेशन कार्ड, बीपीएल, शेतकरी, मजूर, गाव, शहर, लाख, एकर, कच्चे, पक्के।",
    "en": "Government schemes, ration card, BPL, farmer, labourer, village, lakh, acres.",
}


def local_stt_installed() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def is_available() -> bool:
    from utils import azure_ai
    return azure_ai.speech_configured() or azure_ai.transcribe_configured() or local_stt_installed()


def _get_model():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from faster_whisper import WhisperModel

                size = os.getenv("LOCAL_STT_MODEL", "small")
                default_cache = "/models" if os.access("/", os.W_OK) or os.path.isdir("/models") else os.path.join(tempfile.gettempdir(), "nitisarathi-models")
                cache = os.getenv("LOCAL_STT_CACHE_DIR", default_cache)
                logger.info("Loading local speech model '%s' (first load downloads it)", size)
                # More threads than real cores slows CTranslate2 down (esp. in Docker)
                threads = int(os.getenv("LOCAL_STT_THREADS", "0") or 0) or min(4, os.cpu_count() or 4)
                _model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=threads, download_root=cache)
                logger.info("Local speech model ready")
    return _model


def preload_in_background() -> None:
    if local_stt_installed():
        threading.Thread(target=_get_model, daemon=True).start()


def transcribe(audio_bytes: bytes, language: Optional[str] = None) -> str:
    """Transcribe with the best configured provider, falling back down the chain."""
    from utils import azure_ai

    if azure_ai.speech_configured():
        try:
            started = time.time()
            text = azure_ai.speech_to_text(audio_bytes, language)
            logger.info("Azure Speech transcribed in %.1fs (lang=%s)", time.time() - started, language)
            if text:
                return text
        except Exception as e:
            logger.warning("Azure Speech failed, trying next provider: %s", e)
    if azure_ai.transcribe_configured():
        try:
            started = time.time()
            text = azure_ai.transcribe(audio_bytes, language)
            logger.info("Azure AI transcribed in %.1fs (lang=%s)", time.time() - started, language)
            if text:
                return text
        except Exception as e:
            logger.warning("Azure AI transcription failed, trying the local speech model: %s", e)
    return transcribe_local(audio_bytes, language)


def transcribe_local(audio_bytes: bytes, language: Optional[str] = None) -> str:
    """
    Transcribe audio (ogg/opus, webm, mp3, wav...) to text.

    Args:
        audio_bytes: Raw audio file bytes
        language: "hi" | "mr" | "en", or None to auto-detect

    Returns:
        Transcribed text ("" if nothing was recognised)
    """
    if not local_stt_installed():
        raise RuntimeError("No speech-to-text provider available")

    started = time.time()
    lang = language if language in _PROMPTS else None
    with tempfile.NamedTemporaryFile(suffix=".audio") as tmp:
        tmp.write(audio_bytes)
        tmp.flush()
        segments, info = _get_model().transcribe(
            tmp.name,
            language=lang,
            beam_size=1,
            # A single greedy pass: the default temperature fallback can re-decode
            # a noisy clip up to 6 times (minutes on CPU)
            temperature=0.0,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=True,
            initial_prompt=_PROMPTS.get(lang or "", None),
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()

    logger.info("Transcribed %.1fs audio in %.1fs (lang=%s, detected=%s)", info.duration, time.time() - started, lang, info.language)
    return text
