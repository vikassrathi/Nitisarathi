"""
Server-side PDF generator & Official GoI Form Pre-Filler.

1. Generates a structured Portal Pre-Fill & Submission Summary PDF (Page 1)
   populated from the user's conversation + OCR-extracted documents.
2. When a scheme maps to an official downloadable GoI PDF in
   `data/forms/official/`, annotates matched fields on the actual official PDF
   using PyMuPDF (`pymupdf`) and appends all official pages.
3. Also supports building a merged multi-scheme PDF packet for a session.
"""
import io
import logging
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pymupdf
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
OFFICIAL_FORMS_DIR = BASE_DIR / "data" / "forms" / "official"

# Field label placement rules per official PDF:
# (search_label, profile_value_key, dx_pts, dy_pts, max_chars)
PDF_LABEL_PLACEMENTS: Dict[str, List[Tuple[str, str, float, float, int]]] = {
    "pmsby_form.pdf": [
        ("Name of", "applicant_name", 135, 0, 38),
        ("Address", "address", 95, 0, 52),
        ("Date of Birth", "dob_or_age", 90, 0, 18),
        ("Aadhaar", "aadhaar_masked", 95, 0, 20),
        ("Nominee", "nominee_name", 130, 0, 32),
    ],
    "pmjjby_form.pdf": [
        ("Name of", "applicant_name", 135, 0, 38),
        ("Address", "address", 95, 0, 52),
        ("Date of Birth", "dob_or_age", 90, 0, 18),
        ("Aadhaar", "aadhaar_masked", 95, 0, 20),
        ("Nominee", "nominee_name", 130, 0, 32),
    ],
    "pmuy_kyc_en.pdf": [
        ("First Name", "applicant_name", 70, 0, 32),
        ("Date of Birth", "dob_or_age", 60, 0, 18),
        ("Address", "address", 75, 0, 48),
        ("District", "district", 55, 0, 22),
        ("State", "state", 45, 0, 22),
        ("Aadhaar", "aadhaar_masked", 85, 0, 20),
    ],
    "nss_form1.pdf": [
        ("Address", "address", 85, 0, 50),
        ("PAN", "pan_masked", 45, 0, 16),
        ("Aadhaar", "aadhaar_masked", 85, 0, 20),
        ("Nominee", "nominee_name", 90, 0, 30),
    ],
    "mudra_pnb.pdf": [
        ("Name of", "enterprise_or_name", 95, 0, 38),
        ("Constitution", "entity_type", 85, 0, 22),
        ("PAN", "pan_masked", 45, 0, 16),
        ("Address", "address", 80, 0, 50),
        ("Activity", "sector", 75, 0, 34),
    ],
}


def _safe_ascii(val: Any) -> str:
    """Keep PDF Helvetica rendering safe (falls back cleanly for non-Latin chars)."""
    text = str(val or "").strip()
    if not text:
        return ""
    return text.encode("latin-1", "replace").decode("latin-1")


def _extract_fill_values(profile: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Flatten family/startup profile + OCR-extracted document fields into PDF values."""
    p = profile or {}
    loc = p.get("location") or {}
    hh = p.get("household") or {}
    st = p.get("startup") or {}
    members = p.get("family_members") or []
    head = next((m for m in members if m.get("relationship") == "self"), members[0] if members else {})
    spouse = next((m for m in members if m.get("relationship") == "spouse"), None)
    docs_data = p.get("extracted_documents") or {}

    name = st.get("founder_name") or head.get("name") or docs_data.get("name") or ""
    state = loc.get("state") or docs_data.get("state") or ""
    district = loc.get("district") or docs_data.get("district") or ""
    address = ", ".join(x for x in (loc.get("village"), district, state, docs_data.get("pincode")) if x)

    age = head.get("age") or st.get("founder_age")
    dob = docs_data.get("dob") or (f"Age {age} yrs" if age else "")
    income = st.get("annual_turnover") if st else hh.get("total_annual_income")

    return {
        "applicant_name": str(name),
        "enterprise_or_name": str(st.get("company_name") or name),
        "state": str(state),
        "district": str(district),
        "address": address,
        "dob_or_age": str(dob),
        "occupation": str(head.get("occupation") or ""),
        "income_or_turnover": f"Rs. {int(income):,}" if isinstance(income, (int, float)) else "",
        "aadhaar_masked": str(docs_data.get("aadhaar_masked") or "XXXX-XXXX-____"),
        "pan_masked": str(docs_data.get("pan_masked") or "__________"),
        "udyam_number": str(docs_data.get("udyam_number") or ("Registered" if st.get("udyam_registered") else "")),
        "dpiit_number": str(docs_data.get("dpiit_number") or ("Registered" if st.get("dpiit_registered") else "")),
        "sector": str(st.get("sector") or "").replace("_", " ").title(),
        "entity_type": str(st.get("entity_type") or "").replace("_", " ").upper(),
        "years_in_operation": str(st.get("years_in_operation") if st.get("years_in_operation") is not None else ""),
        "nominee_name": str((spouse or {}).get("name") or (members[1].get("name") if len(members) > 1 else "") or ""),
        "land_acres": str(hh.get("land_acres") if hh.get("land_acres") is not None else ""),
        "ration_card": str(hh.get("ration_card_type") or ""),
        "caste_category": str(hh.get("caste_category") or st.get("founder_category") or ""),
        "electricity_consumer_no": str(docs_data.get("consumer_number") or ""),
        "bank_ifsc": str(docs_data.get("ifsc") or ""),
    }


def _build_cover_pdf(scheme: Dict[str, Any], values: Dict[str, str], reasons: Optional[List[str]] = None) -> bytes:
    """Create a crisp A4 NitiSarathi Official Pre-Fill & Submission Guide Page."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, rightMargin=16 * mm, leftMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("NSTitle", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor("#123c69"), spaceAfter=4)
    sub_style = ParagraphStyle("NSSub", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#444444"), spaceAfter=8)
    sec_style = ParagraphStyle("NSSec", parent=styles["Heading3"], fontSize=10.5, textColor=colors.HexColor("#1b4332"), spaceBefore=8, spaceAfter=4)
    body_style = ParagraphStyle("NSBody", parent=styles["Normal"], fontSize=9, leading=13)

    story: List[Any] = []
    provider = "NGO / CSR Programme" if scheme.get("provider_type") == "ngo_csr" else "Government of India / State Scheme"
    story.append(Paragraph(f"NitiSarathi Pre-Filled Application & Submission Packet", title_style))
    story.append(Paragraph(f"{_safe_ascii(provider)}  |  Generated: {date.today().isoformat()}", sub_style))

    # Scheme info table
    app_info = scheme.get("application") or {}
    benefit = scheme.get("benefit") or {}
    meta_rows = [
        ["Scheme", _safe_ascii(f"{scheme.get('full_name') or scheme.get('name')} ({scheme.get('scheme_id')})")],
        ["Ministry / Provider", _safe_ascii(scheme.get("ministry") or "-")],
        ["Benefit", _safe_ascii(benefit.get("description") or "-")],
        ["Official Apply Portal", _safe_ascii(app_info.get("portal") or scheme.get("source_url") or "-")],
        ["Offline Office", _safe_ascii(app_info.get("offline_office") or "-")],
        ["Submission Process", _safe_ascii(app_info.get("process") or "-")],
    ]
    t1 = Table(meta_rows, colWidths=[42 * mm, 134 * mm])
    t1.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef4fb")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#c9d6e3")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t1)

    # Pre-filled applicant / startup profile
    track = scheme.get("track", "family")
    story.append(Paragraph("Pre-Filled Application Data (From Voice & Uploaded Documents)", sec_style))
    if track == "startup":
        field_rows = [
            ["Founder / Applicant Name", _safe_ascii(values["applicant_name"] or "____________________")],
            ["Enterprise / Entity Name", _safe_ascii(values["enterprise_or_name"] or "____________________")],
            ["Sector / Industry", _safe_ascii(values["sector"] or "____________________")],
            ["Legal Entity Type", _safe_ascii(values["entity_type"] or "____________________")],
            ["Years in Operation", _safe_ascii(values["years_in_operation"] or "____")],
            ["Annual Turnover / Income", _safe_ascii(values["income_or_turnover"] or "____________________")],
            ["Location (District, State)", _safe_ascii(values["address"] or "____________________")],
            ["PAN (Masked)", _safe_ascii(values["pan_masked"])],
            ["Aadhaar (Masked)", _safe_ascii(values["aadhaar_masked"])],
            ["Udyam / DPIIT Status", _safe_ascii(f"Udyam: {values['udyam_number'] or '-'} | DPIIT: {values['dpiit_number'] or '-'}")],
            ["Bank IFSC", _safe_ascii(values["bank_ifsc"] or "____________________")],
        ]
    else:
        field_rows = [
            ["Applicant Name", _safe_ascii(values["applicant_name"] or "____________________")],
            ["Age / DOB", _safe_ascii(values["dob_or_age"] or "____")],
            ["Occupation", _safe_ascii(values["occupation"] or "____________________")],
            ["Annual Family Income", _safe_ascii(values["income_or_turnover"] or "____________________")],
            ["Address (District, State)", _safe_ascii(values["address"] or "____________________")],
            ["Aadhaar (Masked)", _safe_ascii(values["aadhaar_masked"])],
            ["PAN (Masked)", _safe_ascii(values["pan_masked"])],
            ["Ration Card / Category", _safe_ascii(f"{values['ration_card'] or '-'} / {values['caste_category'] or '-'}")],
            ["Land Holding (Acres)", _safe_ascii(values["land_acres"] or "-")],
            ["Nominee Name", _safe_ascii(values["nominee_name"] or "____________________")],
            ["Electricity Consumer No.", _safe_ascii(values["electricity_consumer_no"] or "-")],
        ]

    t2 = Table(field_rows, colWidths=[52 * mm, 124 * mm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f4f9f4")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cde0cd")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t2)

    if reasons:
        story.append(Paragraph("Why You Qualify", sec_style))
        for r in reasons[:6]:
            story.append(Paragraph(f"• {_safe_ascii(r)}", body_style))

    docs_req = scheme.get("documents_required") or []
    if docs_req:
        story.append(Paragraph("Documents Required to Attach / Upload", sec_style))
        for d in docs_req:
            label = d.get("description") or d.get("doc_type") if isinstance(d, dict) else str(d)
            req = " (Mandatory)" if isinstance(d, dict) and d.get("mandatory") else ""
            story.append(Paragraph(f"[ ] {_safe_ascii(label)}{req}", body_style))

    story.append(Spacer(1, 6))
    if scheme.get("official_pdf"):
        story.append(Paragraph(
            f"Note: Attached pages below are the official Government form ({scheme['official_pdf']}) pre-annotated with your details.",
            sub_style,
        ))
    else:
        story.append(Paragraph(
            "Note: This scheme uses an online portal application (requires citizen Aadhaar OTP / CAPTCHA). Use the pre-filled data table above while submitting on the official link.",
            sub_style,
        ))

    doc.build(story)
    return buf.getvalue()


def _annotate_official_pdf(pdf_path: Path, values: Dict[str, str]) -> bytes:
    """Open an official GoI PDF and write matched field values in blue ink."""
    doc = pymupdf.open(str(pdf_path))
    placements = PDF_LABEL_PLACEMENTS.get(pdf_path.name, [])
    blue = (0.05, 0.2, 0.55)

    for label, key, dx, dy, max_chars in placements:
        val = _safe_ascii(values.get(key, ""))[:max_chars]
        if not val or val.startswith("____"):
            continue
        for page in doc:
            rects = page.search_for(label)
            if rects:
                r = rects[0]
                x = min(r.x0 + dx, page.rect.width - 90)
                y = r.y1 - 2 + dy
                page.insert_text((x, y), val, fontsize=9, fontname="helv", color=blue)
                break

    out = doc.tobytes()
    doc.close()
    return out


def generate_scheme_pdf(
    scheme: Dict[str, Any],
    profile: Optional[Dict[str, Any]] = None,
    reasons: Optional[List[str]] = None,
) -> bytes:
    """
    Build a complete PDF for a scheme:
    Page 1 = Pre-filled application & portal submission packet
    Pages 2..N = Annotated official Government PDF (when `official_pdf` exists)
    """
    values = _extract_fill_values(profile)
    cover_bytes = _build_cover_pdf(scheme, values, reasons=reasons)

    official_name = scheme.get("official_pdf")
    if not official_name:
        return cover_bytes

    official_path = OFFICIAL_FORMS_DIR / official_name
    if not official_path.is_file():
        logger.warning("Official PDF %s not found; returning cover sheet only", official_path)
        return cover_bytes

    try:
        filled_official = _annotate_official_pdf(official_path, values)
        merged = pymupdf.open(stream=cover_bytes, filetype="pdf")
        official_doc = pymupdf.open(stream=filled_official, filetype="pdf")
        merged.insert_pdf(official_doc)
        result = merged.tobytes()
        merged.close()
        official_doc.close()
        return result
    except Exception:
        logger.exception("Failed to merge official PDF %s", official_name)
        return cover_bytes


def generate_bundle_pdf(
    schemes: List[Dict[str, Any]],
    profile: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Merge pre-filled PDFs for all eligible schemes in a session into one downloadable packet."""
    merged = pymupdf.open()
    for scheme in schemes[:12]:
        part = generate_scheme_pdf(scheme, profile=profile, reasons=scheme.get("reasons"))
        part_doc = pymupdf.open(stream=part, filetype="pdf")
        merged.insert_pdf(part_doc)
        part_doc.close()
    result = merged.tobytes()
    merged.close()
    return result


def list_official_pdfs() -> List[Dict[str, Any]]:
    """List bundled downloadable official government PDFs."""
    if not OFFICIAL_FORMS_DIR.is_dir():
        return []
    out = []
    for p in sorted(OFFICIAL_FORMS_DIR.glob("*.pdf")):
        out.append({"filename": p.name, "size_bytes": p.stat().st_size})
    return out
