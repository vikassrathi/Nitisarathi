"""
Official & Pre-Filled Government PDF Form Endpoints.

GET /api/forms/official                List bundled downloadable official GoI PDFs
GET /api/forms/official/raw/{filename} Download raw blank official GoI PDF
GET /api/forms/{scheme_id}/pdf         Download pre-filled PDF (optional ?session_id=)
GET /api/forms/session/{session_id}/bundle  Download combined pre-filled PDF packet for all eligible schemes
"""
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response

from utils.pdf_filler import (
    OFFICIAL_FORMS_DIR,
    build_session_bundle_pdf,
    build_session_forms_zip,
    generate_scheme_pdf,
    get_scheme_missing_fields,
    list_official_pdfs,
)
from utils.scheme_store import get_scheme_store
from utils.stores import SessionStore

router = APIRouter()


def _safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_") or "nitisarathi_form"


@router.get("/official")
async def get_official_forms():
    """List bundled downloadable official Government of India PDFs and mapped schemes."""
    schemes = get_scheme_store().get_all_schemes()
    mapped = [
        {
            "scheme_id": s.get("scheme_id"),
            "name": s.get("name"),
            "official_pdf": s.get("official_pdf"),
            "portal": (s.get("application") or {}).get("portal"),
        }
        for s in schemes
        if s.get("official_pdf")
    ]
    return {"files": list_official_pdfs(), "mapped_schemes": mapped}


@router.get("/official/raw/{filename}")
async def download_raw_official_pdf(filename: str):
    """Download an unmodified official GoI PDF."""
    safe = os_basename(filename)
    path = (OFFICIAL_FORMS_DIR / safe).resolve()
    if not path.is_file() or path.parent != OFFICIAL_FORMS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Official PDF not found")
    return FileResponse(str(path), media_type="application/pdf", filename=safe)


def os_basename(name: str) -> str:
    return name.replace("\\", "/").split("/")[-1]


@router.get("/{scheme_id}/pdf")
async def download_scheme_pdf(
    scheme_id: str,
    session_id: Optional[str] = Query(None, description="Optional session_id to pre-fill fields"),
):
    """Generate and return a pre-filled application PDF (with official GoI pages attached when available)."""
    scheme = get_scheme_store().get_scheme_by_id(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")

    profile = None
    reasons = None
    if session_id:
        session = SessionStore().get_session(session_id)
        if session:
            profile = session.get("profile")
            matched = next(
                (s for s in (session.get("final_schemes") or []) if s.get("scheme_id") == scheme_id),
                None,
            )
            if matched:
                reasons = matched.get("reasons")

    pdf_bytes = generate_scheme_pdf(scheme, profile=profile, reasons=reasons)
    fname = f"{_safe_filename(scheme_id)}_{_safe_filename(scheme.get('name', 'form'))}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/{scheme_id}/missing-fields")
async def get_scheme_form_missing_fields(
    scheme_id: str,
    session_id: Optional[str] = Query(None, description="Optional session_id to evaluate provided fields"),
):
    """Detect fields on the actual official PDF that are missing from the user's current profile."""
    scheme = get_scheme_store().get_scheme_by_id(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")
    profile = None
    if session_id:
        session = SessionStore().get_session(session_id)
        if session:
            profile = session.get("profile")
    return get_scheme_missing_fields(scheme, profile=profile)


@router.get("/session/{session_id}/bundle")
async def download_session_bundle(session_id: str):
    """Download a single combined pre-filled PDF for all eligible schemes in the session."""
    session = SessionStore().get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    final_schemes = session.get("final_schemes") or []
    if not final_schemes:
        raise HTTPException(status_code=400, detail="No eligible schemes found in this session yet")

    pdf_bytes = build_session_bundle_pdf(session, get_scheme_store())
    fname = f"NitiSarathi_{_safe_filename(session_id[:12])}_All_Forms.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/session/{session_id}/zip")
async def download_session_forms_zip(session_id: str):
    """Download a ZIP archive with individual pre-filled PDFs named after each eligible scheme."""
    session = SessionStore().get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    result = build_session_forms_zip(session, get_scheme_store())
    if not result:
        raise HTTPException(status_code=400, detail="No eligible schemes found in this session yet")

    zip_bytes, _ = result
    fname = f"NitiSarathi_{_safe_filename(session_id[:12])}_Scheme_Forms.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
