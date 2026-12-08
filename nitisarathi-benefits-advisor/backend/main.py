"""
NitiSarathi FastAPI backend: the voice assistant, WhatsApp bot, schemes and news APIs.
"""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load root .env automatically for local uvicorn runs (no-op if absent in keyless Docker)
_root_env = Path(__file__).resolve().parent.parent.parent / ".env"
if _root_env.is_file():
    load_dotenv(_root_env, override=False)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

from backend.routers import assistant, auth, chat, documents, forms, news, schemes, telegram, whatsapp
from utils import apisetu_client, azure_ai, speech_to_text, telegram_client, whatsapp_client

# Lifespan context manager for startup/shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Optionally load the local speech model at startup"""
    if os.getenv("LOCAL_STT_PRELOAD", "").lower() == "true":
        from utils.speech_to_text import preload_in_background
        preload_in_background()
    yield
    # Cleanup on shutdown if needed

# FastAPI Application
app = FastAPI(
    title="NitiSarathi Benefits Advisor API",
    description="API for government benefits eligibility assessment and application roadmap",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json"
)

# CORS Configuration
origins = [
    "http://localhost:3000",
    "http://localhost:5173",
    "https://nitisarathi.in",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(chat.router, prefix="/api/chat", tags=["Chat"])
app.include_router(schemes.router, prefix="/api/schemes", tags=["Schemes"])
app.include_router(whatsapp.router, prefix="/api/whatsapp", tags=["WhatsApp"])
app.include_router(telegram.router, prefix="/api/telegram", tags=["Telegram"])
app.include_router(assistant.router, prefix="/api", tags=["Voice assistant"])
app.include_router(documents.router, prefix="/api/documents", tags=["Documents OCR"])
app.include_router(forms.router, prefix="/api/forms", tags=["Official PDF Forms"])
app.include_router(news.router, prefix="/api", tags=["News"])

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "nitisarathi-api",
        "version": "1.0.0",
        "llm_enabled": azure_ai.llm_configured(),
        "speech_provider": "azure" if azure_ai.speech_configured() else ("local" if speech_to_text.is_available() else None),
        "voice_replies": azure_ai.speech_configured(),
        "server_voice_enabled": speech_to_text.is_available(),
        # WhatsApp bot needs Meta WhatsApp Cloud API credentials
        "whatsapp_enabled": whatsapp_client.is_configured(),
        "whatsapp_number": whatsapp_client.display_number(),
        "telegram_enabled": telegram_client.is_configured(),
        "telegram_bot": telegram_client.bot_username(),
        "apisetu_enabled": apisetu_client.is_configured(),
    }

# Single-container deployments (Azure) also serve the built React app from STATIC_DIR
STATIC_DIR = os.getenv("STATIC_DIR", "")
if STATIC_DIR and os.path.isdir(STATIC_DIR):
    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC_DIR, "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404)
        candidate = os.path.realpath(os.path.join(STATIC_DIR, full_path))
        if full_path and candidate.startswith(os.path.realpath(STATIC_DIR)) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))
else:
    @app.get("/")
    async def root():
        """Root endpoint"""
        return {
            "message": "NitiSarathi Benefits Advisor API",
            "docs": "/api/docs"
        }

