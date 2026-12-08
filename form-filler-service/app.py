"""Universal PDF Form Analyzer, Semantic Mapper, and QA-Verified Filler Microservice.

Run locally:
    uvicorn app:app --host 0.0.0.0 --port 8001
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from engine.analyzer import analyze_pdf
from engine.mapper import build_or_load_schema, compute_missing_fields
from engine.renderer import render_from_schema
from engine.validator import validate_filled_pdf
from engine.values import extract_fill_values

app = FastAPI(
    title="NitiSarathi Universal Form Filler Service",
    description="Detects fillable boxes, comb grids, checkboxes, and underlines across arbitrary Government of India PDFs, maps fields semantically, fills them without overlap, and verifies collision QA.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _parse_json_field(raw: Optional[str], default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not raw or not raw.strip():
        return dict(default or {})
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else dict(default or {})
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc


async def _read_pdf_bytes(
    pdf_file: Optional[UploadFile],
    pdf_base64: Optional[str],
    pdf_path: Optional[str],
    default_name: str = "form.pdf",
) -> tuple[bytes, str]:
    if pdf_file is not None:
        raw = await pdf_file.read()
        return raw, (pdf_file.filename or default_name)
    if pdf_base64:
        try:
            raw = base64.b64decode(pdf_base64)
            return raw, default_name
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid pdf_base64: {exc}") from exc
    if pdf_path:
        p = Path(pdf_path)
        if not p.is_file():
            raise HTTPException(status_code=404, detail=f"PDF path not found: {pdf_path}")
        return p.read_bytes(), p.name
    raise HTTPException(status_code=400, detail="Provide one of pdf_file, pdf_base64, or pdf_path.")


class FillJsonRequest(BaseModel):
    pdf_base64: Optional[str] = None
    pdf_path: Optional[str] = None
    form_name: Optional[str] = None
    profile: Dict[str, Any] = {}
    scheme: Optional[Dict[str, Any]] = None
    force_refresh: bool = False
    return_json: bool = False


@app.get("/health")
def health() -> Dict[str, Any]:
    schemas_dir = Path(__file__).resolve().parent / "schemas"
    cached_count = len(list(schemas_dir.glob("*.schema.json"))) if schemas_dir.exists() else 0
    return {
        "status": "ok",
        "service": "form-filler-service",
        "version": "1.0.0",
        "cached_schemas": cached_count,
    }


@app.post("/analyze")
async def analyze_endpoint(
    pdf_file: Optional[UploadFile] = File(None),
    pdf_base64: Optional[str] = Form(None),
    pdf_path: Optional[str] = Form(None),
    form_name: Optional[str] = Form(None),
    force_refresh: bool = Form(False),
) -> Dict[str, Any]:
    pdf_bytes, detected_name = await _read_pdf_bytes(pdf_file, pdf_base64, pdf_path)
    name = form_name or detected_name
    analyzed = analyze_pdf(pdf_bytes, form_name=name)
    schema = build_or_load_schema(pdf_bytes, name, analyzed, force_refresh=force_refresh)
    return {
        "form_name": name,
        "page_count": analyzed.get("page_count", 0),
        "raw_slots": len(analyzed.get("slots", [])),
        "mapped_slots": len([s for s in schema.get("slots", []) if not s.get("skip")]),
        "schema": schema,
    }


@app.post("/missing-fields")
async def missing_fields_endpoint(
    pdf_file: Optional[UploadFile] = File(None),
    pdf_base64: Optional[str] = Form(None),
    pdf_path: Optional[str] = Form(None),
    form_name: Optional[str] = Form(None),
    profile_json: Optional[str] = Form(None),
    scheme_json: Optional[str] = Form(None),
    force_refresh: bool = Form(False),
) -> Dict[str, Any]:
    pdf_bytes, detected_name = await _read_pdf_bytes(pdf_file, pdf_base64, pdf_path)
    name = form_name or detected_name
    profile = _parse_json_field(profile_json)
    scheme = _parse_json_field(scheme_json)
    analyzed = analyze_pdf(pdf_bytes, form_name=name)
    schema = build_or_load_schema(pdf_bytes, name, analyzed, force_refresh=force_refresh)
    values = extract_fill_values(profile, scheme)
    report = compute_missing_fields(schema, values)
    return {
        "form_name": name,
        "page_count": analyzed.get("page_count", 0),
        **report,
    }


def _run_fill_pipeline(
    pdf_bytes: bytes,
    form_name: str,
    profile: Dict[str, Any],
    scheme: Optional[Dict[str, Any]],
    force_refresh: bool = False,
) -> Dict[str, Any]:
    analyzed = analyze_pdf(pdf_bytes, form_name=form_name)
    schema = build_or_load_schema(pdf_bytes, form_name, analyzed, force_refresh=force_refresh)
    values = extract_fill_values(profile, scheme)
    missing_report = compute_missing_fields(schema, values)
    filled_bytes, render_stats = render_from_schema(pdf_bytes, schema, values)
    qa_report = validate_filled_pdf(pdf_bytes, filled_bytes)
    return {
        "filled_bytes": filled_bytes,
        "schema": schema,
        "missing_report": missing_report,
        "render_stats": render_stats,
        "qa_report": qa_report,
    }


@app.post("/fill")
async def fill_endpoint(
    pdf_file: Optional[UploadFile] = File(None),
    pdf_base64: Optional[str] = Form(None),
    pdf_path: Optional[str] = Form(None),
    form_name: Optional[str] = Form(None),
    profile_json: Optional[str] = Form(None),
    scheme_json: Optional[str] = Form(None),
    force_refresh: bool = Form(False),
    return_json: bool = Form(False),
):
    pdf_bytes, detected_name = await _read_pdf_bytes(pdf_file, pdf_base64, pdf_path)
    name = form_name or detected_name
    profile = _parse_json_field(profile_json)
    scheme = _parse_json_field(scheme_json)
    result = _run_fill_pipeline(pdf_bytes, name, profile, scheme, force_refresh=force_refresh)

    filled_bytes: bytes = result["filled_bytes"]
    qa = result["qa_report"]
    render_stats = result["render_stats"]
    missing_report = result["missing_report"]

    if return_json:
        return JSONResponse(
            {
                "form_name": name,
                "filled_pdf_base64": base64.b64encode(filled_bytes).decode("ascii"),
                "render_stats": render_stats,
                "qa": qa,
                "missing_fields": missing_report,
            }
        )

    headers = {
        "Content-Disposition": f'attachment; filename="filled_{Path(name).name}"',
        "X-QA-Passed": str(bool(qa.get("passed", True))).lower(),
        "X-QA-Collisions": str(len(qa.get("collisions", []))),
        "X-Filled-Slots": str(render_stats.get("filled_slots", 0)),
        "X-Missing-Count": str(missing_report.get("missing_count", 0)),
    }
    return Response(content=filled_bytes, media_type="application/pdf", headers=headers)


@app.post("/fill-json")
async def fill_json_endpoint(req: FillJsonRequest):
    pdf_bytes, detected_name = await _read_pdf_bytes(None, req.pdf_base64, req.pdf_path, req.form_name or "form.pdf")
    name = req.form_name or detected_name
    result = _run_fill_pipeline(pdf_bytes, name, req.profile, req.scheme, force_refresh=req.force_refresh)
    filled_bytes: bytes = result["filled_bytes"]
    qa = result["qa_report"]
    render_stats = result["render_stats"]
    missing_report = result["missing_report"]

    if req.return_json:
        return JSONResponse(
            {
                "form_name": name,
                "filled_pdf_base64": base64.b64encode(filled_bytes).decode("ascii"),
                "render_stats": render_stats,
                "qa": qa,
                "missing_fields": missing_report,
            }
        )

    headers = {
        "Content-Disposition": f'attachment; filename="filled_{Path(name).name}"',
        "X-QA-Passed": str(bool(qa.get("passed", True))).lower(),
        "X-QA-Collisions": str(len(qa.get("collisions", []))),
        "X-Filled-Slots": str(render_stats.get("filled_slots", 0)),
        "X-Missing-Count": str(missing_report.get("missing_count", 0)),
    }
    return Response(content=filled_bytes, media_type="application/pdf", headers=headers)


@app.post("/validate")
async def validate_endpoint(
    blank_pdf: UploadFile = File(...),
    filled_pdf: UploadFile = File(...),
) -> Dict[str, Any]:
    blank_bytes = await blank_pdf.read()
    filled_bytes = await filled_pdf.read()
    return validate_filled_pdf(blank_bytes, filled_bytes)
