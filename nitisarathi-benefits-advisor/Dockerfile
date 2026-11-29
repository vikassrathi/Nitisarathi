# NitiSarathi backend (FastAPI). Starts with no keys: in-memory sessions, rule-based answers.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# ffmpeg: audio conversion for server-side voice
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# Local speech-to-text for WhatsApp voice notes (keyless; model downloads on first use)
RUN pip install "faster-whisper>=1.0.0"
ENV LOCAL_STT_CACHE_DIR=/models

COPY agents ./agents
COPY backend ./backend
COPY data ./data
COPY utils ./utils

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
