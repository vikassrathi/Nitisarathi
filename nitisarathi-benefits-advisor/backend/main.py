"""
NitiSarathi FastAPI Backend
Main application entry point with AWS Lambda handler support
"""
import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

# Local mode must start before any module creates boto3 clients
from config.local_mode import should_use_local_mode, start_local_aws, is_local_mode
if should_use_local_mode():
    start_local_aws()

from backend.routers import assistant, auth, chat, news, schemes, voice, documents, whatsapp
from backend.dependencies import init_aws_clients
from utils import azure_ai, speech_to_text, whatsapp_client

# Lifespan context manager for startup/shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize AWS clients on startup"""
    await init_aws_clients()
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
    "https://*.cloudfront.net",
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
app.include_router(voice.router, prefix="/api/voice", tags=["Voice"])
app.include_router(documents.router, prefix="/api/documents", tags=["Documents"])
app.include_router(whatsapp.router, prefix="/api/whatsapp", tags=["WhatsApp"])
app.include_router(assistant.router, prefix="/api", tags=["Voice assistant"])
app.include_router(news.router, prefix="/api", tags=["News"])

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "nitisarathi-api",
        "version": "1.0.0",
        "mode": "local" if is_local_mode() else "aws",
        "llm_enabled": azure_ai.llm_configured() or not is_local_mode(),
        "speech_provider": "azure" if azure_ai.speech_configured() else ("local" if speech_to_text.is_available() else None),
        "voice_replies": azure_ai.speech_configured(),
        "server_voice_enabled": not is_local_mode() or speech_to_text.is_available(),
        # WhatsApp bot needs Meta WhatsApp Cloud API credentials
        "whatsapp_enabled": whatsapp_client.is_configured(),
        "whatsapp_number": whatsapp_client.display_number(),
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

# AWS Lambda Handler (via Mangum)
handler = Mangum(app, lifespan="off")
