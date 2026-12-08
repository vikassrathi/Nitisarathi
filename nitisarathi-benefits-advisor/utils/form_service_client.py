"""HTTP client + local-engine bridge connecting NitiSarathi to `form-filler-service`."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_APP_ROOT = Path(__file__).resolve().parent.parent
_SERVICE_CANDIDATES = (_REPO_ROOT / "form-filler-service", _APP_ROOT / "form-filler-service")


def get_form_filler_url() -> str:
    return (os.getenv("FORM_FILLER_SERVICE_URL") or "").strip().rstrip("/")


def _ensure_local_engine_on_path() -> bool:
    for svc_dir in _SERVICE_CANDIDATES:
        if svc_dir.is_dir():
            s = str(svc_dir)
            if s not in sys.path:
                sys.path.append(s)
            return True
    return False


def fill_via_form_service(
    pdf_path: Path,
    profile: Optional[Dict[str, Any]],
    scheme: Optional[Dict[str, Any]] = None,
    timeout_s: float = 35.0,
) -> Optional[bytes]:
    """Call `form-filler-service` POST /fill when configured, or fall back to in-process engine."""
    if not pdf_path.is_file():
        return None
    base_url = get_form_filler_url()
    if base_url:
        try:
            with httpx.Client(timeout=httpx.Timeout(timeout_s, connect=2.0)) as client:
                with pdf_path.open("rb") as fh:
                    files = {"pdf_file": (pdf_path.name, fh, "application/pdf")}
                    data = {
                        "form_name": pdf_path.name,
                        "profile_json": json.dumps(profile or {}, ensure_ascii=False),
                        "scheme_json": json.dumps(scheme or {}, ensure_ascii=False),
                    }
                    resp = client.post(f"{base_url}/fill", files=files, data=data)
                if resp.status_code == 200 and resp.content[:4] == b"%PDF":
                    return resp.content
                logger.warning(
                    "form-filler-service returned status=%s for %s",
                    resp.status_code,
                    pdf_path.name,
                )
        except Exception as exc:
            logger.warning("form-filler-service /fill failed for %s: %s", pdf_path.name, exc)

    # Local in-process universal engine fallback when service folder is bundled alongside app
    if _ensure_local_engine_on_path():
        try:
            from engine.analyzer import analyze_pdf  # type: ignore
            from engine.mapper import build_or_load_schema  # type: ignore
            from engine.renderer import render_filled_pdf  # type: ignore
            from engine.values import extract_fill_values  # type: ignore

            pdf_bytes = pdf_path.read_bytes()
            analyzed = analyze_pdf(pdf_bytes, form_name=pdf_path.name)
            schema = build_or_load_schema(pdf_bytes, pdf_path.name, analyzed)
            values = extract_fill_values(profile, scheme)
            filled_bytes, _ = render_filled_pdf(pdf_bytes, schema, values, profile=profile)
            if filled_bytes[:4] == b"%PDF":
                return filled_bytes
        except Exception as exc:
            logger.warning("Local universal engine /fill fallback failed for %s: %s", pdf_path.name, exc)
    return None


def missing_fields_via_form_service(
    pdf_path: Path,
    profile: Optional[Dict[str, Any]],
    scheme: Optional[Dict[str, Any]] = None,
    timeout_s: float = 25.0,
) -> Optional[Dict[str, Any]]:
    """Query missing/present citizen profile fields for an actual official PDF."""
    if not pdf_path.is_file():
        return None

    base_url = get_form_filler_url()
    if base_url:
        try:
            with httpx.Client(timeout=httpx.Timeout(timeout_s, connect=2.0)) as client:
                with pdf_path.open("rb") as fh:
                    files = {"pdf_file": (pdf_path.name, fh, "application/pdf")}
                    data = {
                        "form_name": pdf_path.name,
                        "profile_json": json.dumps(profile or {}, ensure_ascii=False),
                        "scheme_json": json.dumps(scheme or {}, ensure_ascii=False),
                    }
                    resp = client.post(f"{base_url}/missing-fields", files=files, data=data)
                if resp.status_code == 200:
                    return resp.json()
        except Exception as exc:
            logger.warning("form-filler-service /missing-fields failed: %s", exc)

    # Local in-process engine fallback when service folder sits beside NitiSarathi
    if _ensure_local_engine_on_path():
        try:
            from engine.analyzer import analyze_pdf  # type: ignore
            from engine.mapper import build_or_load_schema, compute_missing_fields  # type: ignore
            from engine.values import extract_fill_values  # type: ignore

            pdf_bytes = pdf_path.read_bytes()
            analyzed = analyze_pdf(pdf_bytes, form_name=pdf_path.name)
            schema = build_or_load_schema(pdf_bytes, pdf_path.name, analyzed)
            values = extract_fill_values(profile, scheme)
            report = compute_missing_fields(schema, values)
            return {
                "form_name": pdf_path.name,
                "page_count": analyzed.get("page_count", 0),
                **report,
            }
        except Exception as exc:
            logger.warning("Local universal engine missing-fields fallback failed: %s", exc)
    return None


def analyze_via_form_service(pdf_path: Path, timeout_s: float = 25.0) -> Optional[Dict[str, Any]]:
    base_url = get_form_filler_url()
    if not base_url or not pdf_path.is_file():
        return None
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout_s, connect=2.0)) as client:
            with pdf_path.open("rb") as fh:
                files = {"pdf_file": (pdf_path.name, fh, "application/pdf")}
                resp = client.post(f"{base_url}/analyze", files=files, data={"form_name": pdf_path.name})
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        logger.warning("form-filler-service /analyze failed: %s", exc)
    return None
