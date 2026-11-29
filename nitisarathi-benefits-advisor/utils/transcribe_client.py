"""
Voice transcription (ASR) and text-to-speech (TTS) clients
Uses Amazon Transcribe for ASR and Amazon Polly for TTS
"""

import base64
import io
import logging
from typing import Optional

import boto3
from botocore.exceptions import ClientError

from config.settings import settings

logger = logging.getLogger(__name__)

# Initialize clients
transcribe_client = boto3.client("transcribe", region_name=settings.aws.region)
polly_client = boto3.client("polly", region_name=settings.aws.region)
s3_client = boto3.client("s3", region_name=settings.aws.region)

# Language code mapping
LANGUAGE_MAP = {
    "hi": {"transcribe": "hi-IN", "polly": "hi-IN", "polly_voice": "Aditi"},
    "en": {"transcribe": "en-IN", "polly": "en-IN", "polly_voice": "Kajal"},
    "mr": {"transcribe": "mr-IN", "polly": "hi-IN", "polly_voice": "Aditi"},  # Marathi uses Hindi voice
}


def convert_audio_to_wav(audio_bytes: bytes) -> bytes:
    """
    Convert audio bytes (webm, mp3, ogg, etc.) to WAV format.

    Browser audio recorders typically output WebM format which AWS Transcribe
    doesn't support directly. This converts to WAV.

    Args:
        audio_bytes: Raw audio data from browser

    Returns:
        WAV-formatted audio bytes
    """
    from pydub import AudioSegment

    # Try to detect and convert the audio format
    audio_buffer = io.BytesIO(audio_bytes)

    # Try different formats - webm is most common from browsers
    formats_to_try = ["webm", "ogg", "mp3", "wav", "m4a"]
    audio = None
    last_error = None

    for fmt in formats_to_try:
        try:
            audio_buffer.seek(0)
            audio = AudioSegment.from_file(audio_buffer, format=fmt)
            logger.info(f"Successfully decoded audio as {fmt}")
            break
        except Exception as e:
            last_error = e
            continue

    if audio is None:
        logger.error(f"Could not decode audio in any supported format: {last_error}")
        raise Exception(f"Unsupported audio format: {last_error}")

    # Convert to WAV
    wav_buffer = io.BytesIO()
    audio.export(
        wav_buffer,
        format="wav",
        parameters=["-ar", "16000", "-ac", "1"]  # 16kHz mono for better transcription
    )
    wav_buffer.seek(0)
    wav_bytes = wav_buffer.read()

    logger.info(f"Converted audio to WAV: {len(wav_bytes)} bytes")
    return wav_bytes


def transcribe_audio(audio_bytes: bytes, language: str = "hi") -> str:
    """
    Transcribe audio to text using Amazon Transcribe.

    For synchronous transcription of short audio clips.
    Automatically converts browser audio formats (WebM) to WAV.

    Args:
        audio_bytes: Audio data as bytes (WebM, WAV, MP3, or OGG format)
        language: Language code (hi, en, mr)

    Returns:
        Transcribed text

    Raises:
        Exception: If transcription fails
    """
    import uuid
    import time

    lang_config = LANGUAGE_MAP.get(language, LANGUAGE_MAP["hi"])
    language_code = lang_config["transcribe"]

    # Convert audio to WAV format (handles WebM from browser)
    try:
        wav_bytes = convert_audio_to_wav(audio_bytes)
    except Exception as e:
        logger.error(f"Audio conversion failed: {e}")
        raise Exception(f"Audio format conversion failed: {e}")

    # Upload audio to S3 for Transcribe to process
    job_name = f"nitisarathi-{uuid.uuid4().hex[:8]}"
    s3_key = f"temp-audio/{job_name}.wav"
    bucket = settings.aws.data_bucket

    try:
        # Upload converted WAV audio to S3
        s3_client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=wav_bytes,
            ContentType="audio/wav"
        )

        # Start transcription job
        media_uri = f"s3://{bucket}/{s3_key}"

        transcribe_client.start_transcription_job(
            TranscriptionJobName=job_name,
            Media={"MediaFileUri": media_uri},
            MediaFormat="wav",
            LanguageCode=language_code,
            Settings={
                "ShowSpeakerLabels": False,
                "ShowAlternatives": False
            }
        )

        # Poll for completion (max 60 seconds)
        max_attempts = 30
        for attempt in range(max_attempts):
            time.sleep(2)

            response = transcribe_client.get_transcription_job(
                TranscriptionJobName=job_name
            )

            status = response["TranscriptionJob"]["TranscriptionJobStatus"]

            if status == "COMPLETED":
                # Get transcript from result
                transcript_uri = response["TranscriptionJob"]["Transcript"]["TranscriptFileUri"]

                # Download and parse transcript
                import urllib.request
                import json

                with urllib.request.urlopen(transcript_uri) as resp:
                    transcript_data = json.loads(resp.read().decode("utf-8"))

                transcripts = transcript_data.get("results", {}).get("transcripts", [])
                if transcripts:
                    text = transcripts[0].get("transcript", "")
                    logger.info(f"Transcription complete: {len(text)} characters")
                    return text

                return ""

            elif status == "FAILED":
                failure_reason = response["TranscriptionJob"].get("FailureReason", "Unknown")
                raise Exception(f"Transcription failed: {failure_reason}")

        raise Exception("Transcription timed out")

    except ClientError as e:
        error_message = e.response.get("Error", {}).get("Message", str(e))
        logger.error(f"Transcription failed: {error_message}")
        raise Exception(f"Transcription failed: {error_message}")

    finally:
        # Cleanup: Delete temp audio from S3 (transcription jobs auto-expire)
        try:
            s3_client.delete_object(Bucket=bucket, Key=s3_key)
        except Exception:
            pass  # Ignore cleanup errors


def synthesize_speech(text: str, language: str = "hi") -> bytes:
    """
    Convert text to speech using Amazon Polly.

    Args:
        text: Text to convert to speech
        language: Language code (hi, en, mr)

    Returns:
        Audio bytes (MP3 format)

    Raises:
        Exception: If synthesis fails
    """
    lang_config = LANGUAGE_MAP.get(language, LANGUAGE_MAP["hi"])
    voice_id = lang_config["polly_voice"]

    # Polly has a 3000 character limit per request
    if len(text) > 3000:
        logger.warning("Text exceeds Polly limit, truncating to 3000 characters")
        text = text[:3000]

    try:
        response = polly_client.synthesize_speech(
            Text=text,
            OutputFormat="mp3",
            VoiceId=voice_id,
            Engine="neural"  # Use neural engine for better quality
        )

        # Read audio stream
        audio_bytes = response["AudioStream"].read()
        logger.info(f"Synthesized speech: {len(audio_bytes)} bytes")
        return audio_bytes

    except ClientError as e:
        error_code = e.response.get("Error", {}).get("Code", "Unknown")
        error_message = e.response.get("Error", {}).get("Message", str(e))

        # Fall back to standard engine if neural not available
        if error_code == "InvalidParameterValue":
            logger.warning("Neural engine not available, falling back to standard")
            try:
                response = polly_client.synthesize_speech(
                    Text=text,
                    OutputFormat="mp3",
                    VoiceId=voice_id,
                    Engine="standard"
                )
                return response["AudioStream"].read()
            except Exception as fallback_error:
                logger.error(f"Fallback TTS also failed: {str(fallback_error)}")
                raise

        logger.error(f"Speech synthesis failed: {error_message}")
        raise Exception(f"Speech synthesis failed: {error_message}")


def transcribe_audio_streaming(audio_stream: io.BytesIO, language: str = "hi") -> str:
    """
    Transcribe audio using streaming API (for real-time transcription).

    Note: This is a placeholder for future implementation of
    Amazon Transcribe Streaming.

    Args:
        audio_stream: Audio data stream
        language: Language code

    Returns:
        Transcribed text
    """
    # For MVP, use batch transcription
    audio_bytes = audio_stream.read()
    return transcribe_audio(audio_bytes, language)


def get_supported_languages() -> list[dict]:
    """
    Get list of supported languages for voice features.

    Returns:
        List of language info dicts with code, name, and support details
    """
    return [
        {
            "code": "hi",
            "name": "Hindi",
            "name_native": "हिन्दी",
            "asr_supported": True,
            "tts_supported": True,
            "voice": "Aditi"
        },
        {
            "code": "en",
            "name": "English",
            "name_native": "English",
            "asr_supported": True,
            "tts_supported": True,
            "voice": "Kajal"
        },
        {
            "code": "mr",
            "name": "Marathi",
            "name_native": "मराठी",
            "asr_supported": True,
            "tts_supported": True,  # Uses Hindi voice
            "voice": "Aditi",
            "note": "TTS uses Hindi voice for Marathi"
        }
    ]
