"""
Document Upload & OCR Auto-Prefill API.

POST /api/documents/extract   Upload a PDF or image (Aadhaar, PAN, Income Cert, ITR,
                              Udyam, DPIIT, Electricity Bill, 7/12, Bank Passbook).
                              If `session_id` is given, merges extracted fields directly
                              into that session's profile so future questions skip them.
"""
import hashlib
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from agents.supervisor import Supervisor
from utils import apisetu_client
from utils.document_ocr import extract_document, merge_document_into_profile
from utils.scheme_store import get_scheme_store
from utils.stores import SessionStore

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _web_session_id(session_key: str) -> str:
    return "web-" + hashlib.sha256(session_key.encode()).hexdigest()[:24]


@router.post("/extract")
async def extract_uploaded_document(
    file: UploadFile = File(...),
    session_id: Optional[str] = Form(None),
    session_key: Optional[str] = Form(None),
    doc_type: Optional[str] = Form(None),
    track: Optional[str] = Form(None),
):
    """Extract structured, masked fields from a document and optionally prefill a session."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file uploaded")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB limit")

    result = extract_document(content, filename=file.filename or "", doc_type_hint=doc_type)

    prefilled_fields = []
    updated_profile = None
    resolved_id = session_id or (_web_session_id(session_key) if session_key else None)

    if resolved_id:
        store = SessionStore()
        session = store.get_session(resolved_id)
        if not session:
            # Allow uploading a document even before the first voice turn
            sup = Supervisor(session_store=store, scheme_store=get_scheme_store())
            sup.start_session(session_id=resolved_id, language="en")
            session = store.get_session(resolved_id) or {}
            session["intake_stage"] = "LOCATION"
            if track in ("family", "startup"):
                session["profile"]["track"] = track
        profile, prefilled_fields = merge_document_into_profile(session.get("profile") or {}, result["fields"])
        session["profile"] = profile
        store.update_session(resolved_id, session)
        updated_profile = profile

    return {
        "status": "SUCCESS",
        "session_id": resolved_id,
        "doc_type": result["doc_type"],
        "extracted_fields": result["fields"],
        "prefilled_fields": prefilled_fields,
        "profile": updated_profile,
        "text_preview": result["text_preview"],
    }


class ApiSetuVerifyRequest(BaseModel):
    cert_type: str
    params: Dict[str, Any] = {}


@router.get("/apisetu/status")
def apisetu_status():
    """Report optional API Setu (MeitY) certificate verification integration status."""
    return apisetu_client.status()


@router.post("/apisetu/verify")
def apisetu_verify(req: ApiSetuVerifyRequest):
    """Run live API Setu certificate lookup when partner keys are configured."""
    res = apisetu_client.verify_certificate(req.cert_type, req.params)
    if res.get("status") == "unsupported_type":
        raise HTTPException(status_code=400, detail=f"Unsupported cert_type: {req.cert_type}")
    return res
