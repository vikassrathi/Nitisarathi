"""
Document OCR & Structured Auto-Prefill Extractor (keyless-first + optional AI).

Supports PDFs (text layer via PyMuPDF or scanned-page rasterization) and images
(via RapidOCR ONNX on CPU, plus optional LLM refinement when configured).
Extracts Indian citizen & startup documents:
  - Aadhaar, PAN, Income Certificate / ITR, Ration Card, Land Records (7/12),
    Bank Passbook (IFSC), Electricity Bill (Consumer No.), Udyam Certificate,
    DPIIT Startup Recognition, Incorporation Certificate (CIN/LLPIN).
"""
import logging
import re
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pymupdf

from agents.prompts.intake import STATE_MAPPING

logger = logging.getLogger(__name__)

_ocr_engine = None
_ocr_lock = threading.Lock()

# Common Indian state names sorted longest-first for reliable text matching
_STATES = sorted(
    {v for v in STATE_MAPPING.values()},
    key=len,
    reverse=True,
)


def _get_ocr():
    global _ocr_engine
    if _ocr_engine is None:
        with _ocr_lock:
            if _ocr_engine is None:
                from rapidocr_onnxruntime import RapidOCR

                _ocr_engine = RapidOCR()
    return _ocr_engine


def extract_text_from_bytes(file_bytes: bytes, filename: str = "") -> str:
    """Extract raw text from PDF or image bytes without requiring external keys."""
    is_pdf = filename.lower().endswith(".pdf") or file_bytes[:4] == b"%PDF"
    if is_pdf:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
        pages_text = [page.get_text("text") for page in doc[:3]]
        joined = "\n".join(pages_text).strip()
        if len(joined) >= 40:
            doc.close()
            return joined
        # Scanned PDF fallback: render first 2 pages to PNG bytes and run OCR
        ocr_chunks: List[str] = []
        for page in doc[:2]:
            pix = page.get_pixmap(dpi=180)
            ocr_chunks.append(_ocr_image_bytes(pix.tobytes("png")))
        doc.close()
        return "\n".join(ocr_chunks).strip()

    return _ocr_image_bytes(file_bytes)


def _ocr_image_bytes(img_bytes: bytes) -> str:
    try:
        result, _ = _get_ocr()(img_bytes)
        if not result:
            return ""
        return "\n".join(item[1] for item in result if len(item) >= 2)
    except Exception:
        logger.exception("RapidOCR failed on image")
        return ""


def _detect_doc_type(text: str, hint: Optional[str] = None) -> str:
    if hint and hint != "auto":
        return hint
    low = text.lower()
    if "udyam" in low or re.search(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}", text, re.I):
        return "udyam_certificate"
    if "dipp" in low or "department for promotion of industry" in low or "startup india" in low:
        return "dpiit_certificate"
    if "certificate of incorporation" in low or re.search(r"\b[UL]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b", text):
        return "incorporation_certificate"
    if "income tax" in low or "acknowledgement" in low or "assessment year" in low or "gross total income" in low:
        return "itr"
    if "income certificate" in low or "aay praman" in low or "आय प्रमाण" in low or "annual income" in low:
        return "income_certificate"
    if "permanent account number" in low or re.search(r"\b[A-Z]{5}\d{4}[A-Z]\b", text):
        return "pan_card"
    if "aadhaar" in low or "unique identification" in low or re.search(r"\b\d{4}\s?\d{4}\s?\d{4}\b", text):
        return "aadhaar"
    if "electricity" in low or "consumer no" in low or "discom" in low or "kwh" in low:
        return "electricity_bill"
    if "ration" in low or "antyodaya" in low or "bpl" in low or "nfsa" in low:
        return "ration_card"
    if "caste certificate" in low or "scheduled caste" in low or "scheduled tribe" in low or "other backward" in low or "जाति प्रमाण" in low:
        return "caste_certificate"
    if "udid" in low or "unique disability" in low or "disability certificate" in low or "विकलांग" in low:
        return "disability_certificate"
    if "khata" in low or "khasra" in low or "7/12" in low or "satbara" in low or "jamabandi" in low:
        return "land_records"
    if "ifsc" in low or "passbook" in low or "account no" in low:
        return "bank_account"
    return "general_document"


def _mask_aadhaar(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    return f"XXXX-XXXX-{digits[-4:]}" if len(digits) == 12 else ""


def _mask_pan(raw: str) -> str:
    raw = raw.strip().upper()
    return f"{raw[:2]}XXX{raw[5:]}" if len(raw) == 10 else ""


def _parse_money(text: str) -> Optional[int]:
    """Parse Indian rupee amounts like '12,00,000', '4.8 lakh', '350000'."""
    m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lac|lakhs)\b", text, re.I)
    if m_lakh:
        return int(float(m_lakh.group(1)) * 100000)
    m_cr = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", text, re.I)
    if m_cr:
        return int(float(m_cr.group(1)) * 10000000)
    m_num = re.search(r"(?:rs\.?|inr|₹)?\s*([\d,]{4,12})(?:\.\d{1,2})?", text, re.I)
    if m_num:
        digits = m_num.group(1).replace(",", "")
        if digits.isdigit():
            val = int(digits)
            if 1000 <= val <= 10000000000:
                return val
    return None


def parse_document_fields(text: str, doc_type_hint: Optional[str] = None) -> Dict[str, Any]:
    """Deterministically extract structured fields from OCR text."""
    doc_type = _detect_doc_type(text, doc_type_hint)
    fields: Dict[str, Any] = {"doc_type": doc_type}

    # Aadhaar (always masked)
    m_aadhaar = re.search(r"\b(\d{4}\s?\d{4}\s?\d{4})\b", text)
    if m_aadhaar:
        fields["aadhaar_masked"] = _mask_aadhaar(m_aadhaar.group(1))

    # PAN (always masked)
    m_pan = re.search(r"\b([A-Z]{5}\d{4}[A-Z])\b", text.upper())
    if m_pan:
        fields["pan_masked"] = _mask_pan(m_pan.group(1))

    # Udyam
    m_udyam = re.search(r"\b(UDYAM-[A-Z]{2}-\d{2}-\d{7})\b", text.upper())
    if m_udyam:
        fields["udyam_number"] = m_udyam.group(1)

    # DPIIT
    m_dpiit = re.search(r"\b(DIPP\d{4,8})\b", text.upper())
    if m_dpiit:
        fields["dpiit_number"] = m_dpiit.group(1)

    # IFSC
    m_ifsc = re.search(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", text.upper())
    if m_ifsc:
        fields["ifsc"] = m_ifsc.group(1)

    # Pincode & State
    m_pin = re.search(r"\b([1-8]\d{5})\b", text)
    if m_pin:
        fields["pincode"] = m_pin.group(1)
    low = text.lower()
    for state in _STATES:
        if state.lower() in low:
            fields["state"] = state
            break
    m_dist = re.search(r"(?:district|dist\.?|जिला|ज़िला)\s*[:\-]\s*([A-Za-z][A-Za-z .]{1,30})", text, re.I)
    if m_dist:
        fields["district"] = re.sub(r"\s+", " ", m_dist.group(1)).strip(" .,-").title()

    # Name heuristics
    m_name = re.search(
        r"(?:name\s*(?:of\s*(?:applicant|enterprise|company|entity|assessee))?\s*[:\-]\s*)([A-Za-z][A-Za-z .]{2,50})",
        text,
        re.I,
    )
    if m_name:
        cleaned = re.sub(r"\s+", " ", m_name.group(1)).strip(" .,-")
        if len(cleaned) >= 3:
            if doc_type in ("udyam_certificate", "dpiit_certificate", "incorporation_certificate"):
                fields["company_name"] = cleaned
            else:
                fields["name"] = cleaned

    # DOB / Age
    m_dob = re.search(r"(?:dob|date of birth|yob)\s*[:\-]?\s*(\d{2}[/-]\d{2}[/-]\d{4})", text, re.I)
    if m_dob:
        fields["dob"] = m_dob.group(1)
        try:
            year = int(m_dob.group(1)[-4:])
            age = datetime.now().year - year
            if 1 <= age <= 110:
                fields["age"] = age
        except ValueError:
            pass

    # Gender
    if re.search(r"\bfemale\b|महिला", text, re.I):
        fields["gender"] = "female"
    elif re.search(r"\bmale\b|पुरुष", text, re.I):
        fields["gender"] = "male"

    # Income / Turnover
    for line in text.splitlines():
        if any(k in line.lower() for k in ("annual income", "total income", "gross total income", "turnover", "net income")):
            amt = _parse_money(line)
            if amt is not None:
                if "turnover" in line.lower():
                    fields["annual_turnover"] = amt
                else:
                    fields["annual_income"] = amt
                break
    if doc_type in ("income_certificate", "itr") and "annual_income" not in fields:
        amt = _parse_money(text)
        if amt is not None:
            fields["annual_income"] = amt

    # Electricity consumer number
    m_cons = re.search(r"(?:consumer\s*(?:no|number|id)|ca\s*no)\s*[:\-#]?\s*([A-Z0-9]{6,16})", text, re.I)
    if m_cons:
        fields["consumer_number"] = m_cons.group(1)

    # Land acres
    m_land = re.search(r"(\d+(?:\.\d+)?)\s*(?:acres?|acre|hectares?|ha)\b", text, re.I)
    if m_land:
        val = float(m_land.group(1))
        if "hectare" in m_land.group(0).lower() or "ha" in m_land.group(0).lower():
            val = round(val * 2.471, 2)
        fields["land_acres"] = val

    # Entity type hints
    if "private limited" in low or "pvt ltd" in low or "pvt. ltd" in low:
        fields["entity_type"] = "pvt_ltd"
    elif "llp" in low or "limited liability partnership" in low:
        fields["entity_type"] = "llp"
    elif "partnership" in low:
        fields["entity_type"] = "partnership"
    elif "proprietorship" in low or "proprietor" in low:
        fields["entity_type"] = "proprietorship"

    # Ration card category
    if "antyodaya" in low or "aay" in low:
        fields["ration_card_type"] = "Antyodaya"
    elif "bpl" in low or "below poverty" in low:
        fields["ration_card_type"] = "BPL"
    elif "apl" in low:
        fields["ration_card_type"] = "APL"

    # Caste category (from Caste Certificate or explicit category lines)
    if re.search(r"\b(?:scheduled\s+tribe|st)\b|अनुसूचित\s+जनजाति", low):
        fields["caste_category"] = "ST"
    elif re.search(r"\b(?:scheduled\s+caste|sc)\b|अनुसूचित\s+जाति", low):
        fields["caste_category"] = "SC"
    elif re.search(r"\b(?:other\s+backward\s+class(?:es)?|obc)\b|अन्य\s+पिछड़ा", low):
        fields["caste_category"] = "OBC"
    elif re.search(r"\bews\b", low):
        fields["caste_category"] = "EWS"

    # Disability / UDID percentage
    m_dis = re.search(r"(?:percentage\s+of\s+disability|disability(?:\s*(?:percentage|percent|%))?)\s*[:\-]?\s*(\d{1,3})\s*%?", low)
    if m_dis:
        pct = min(100, max(0, int(m_dis.group(1))))
        if pct > 0:
            fields["disability_percentage"] = pct
            fields["is_disabled"] = pct >= 40
    elif doc_type == "disability_certificate":
        fields["is_disabled"] = True

    return fields


def merge_document_into_profile(profile: Dict[str, Any], extracted: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """
    Merge extracted document fields into a session profile (family or startup).
    Returns (updated_profile, list_of_prefilled_field_names).
    """
    p = dict(profile or {})
    loc = dict(p.get("location") or {})
    hh = dict(p.get("household") or {})
    st = dict(p.get("startup") or {})
    members = [dict(m) for m in (p.get("family_members") or [])]
    docs_store = dict(p.get("extracted_documents") or {})
    prefilled: List[str] = []

    doc_type = extracted.get("doc_type")
    if extracted.get("state") and not loc.get("state"):
        loc["state"] = extracted["state"]
        prefilled.append("location.state")
    if extracted.get("district") and not loc.get("district"):
        loc["district"] = extracted["district"]
        prefilled.append("location.district")

    # Ensure primary member exists when personal fields are extracted
    if any(extracted.get(k) for k in ("name", "age", "gender")) or doc_type:
        head = next((m for m in members if m.get("relationship") == "self"), None)
        if head is None:
            head = {"relationship": "self", "documents_held": []}
            members.insert(0, head)
        if extracted.get("name") and not head.get("name"):
            head["name"] = extracted["name"]
            prefilled.append("member.name")
        if extracted.get("age") and not head.get("age"):
            head["age"] = extracted["age"]
            prefilled.append("member.age")
        if extracted.get("gender") and not head.get("gender"):
            head["gender"] = extracted["gender"]
            prefilled.append("member.gender")
        if extracted.get("disability_percentage") is not None and head.get("disability_percentage") is None:
            pct = extracted["disability_percentage"]
            is_dis = bool(extracted.get("is_disabled", pct >= 40))
            head["disability_percentage"] = pct
            head["is_disabled"] = is_dis
            head["disability"] = is_dis
            prefilled.append("member.disability")
        elif extracted.get("is_disabled") and not head.get("is_disabled"):
            head["is_disabled"] = True
            head["disability"] = True
            prefilled.append("member.disability")
        held = list(head.get("documents_held") or [])
        if doc_type and doc_type not in held:
            held.append(doc_type)
            head["documents_held"] = held
            prefilled.append(f"document:{doc_type}")

    if extracted.get("annual_income") is not None and hh.get("total_annual_income") is None:
        hh["total_annual_income"] = extracted["annual_income"]
        prefilled.append("household.total_annual_income")
    if extracted.get("land_acres") is not None and hh.get("land_acres") is None:
        hh["land_acres"] = extracted["land_acres"]
        prefilled.append("household.land_acres")
    if extracted.get("ration_card_type") and not hh.get("ration_card_type"):
        hh["ration_card_type"] = extracted["ration_card_type"]
        prefilled.append("household.ration_card_type")
    if extracted.get("caste_category") and not hh.get("caste_category"):
        hh["caste_category"] = extracted["caste_category"]
        prefilled.append("household.caste_category")
    if doc_type == "bank_account" or extracted.get("ifsc"):
        hh.setdefault("has_bank_account", True)

    # Startup track fields
    if doc_type == "udyam_certificate" or extracted.get("udyam_number"):
        st["udyam_registered"] = True
        prefilled.append("startup.udyam_registered")
    if doc_type == "dpiit_certificate" or extracted.get("dpiit_number"):
        st["dpiit_registered"] = True
        prefilled.append("startup.dpiit_registered")
    if extracted.get("company_name") and not st.get("company_name"):
        st["company_name"] = extracted["company_name"]
        prefilled.append("startup.company_name")
    if extracted.get("entity_type") and not st.get("entity_type"):
        st["entity_type"] = extracted["entity_type"]
        prefilled.append("startup.entity_type")
    if extracted.get("annual_turnover") is not None and st.get("annual_turnover") is None:
        st["annual_turnover"] = extracted["annual_turnover"]
        prefilled.append("startup.annual_turnover")
    elif extracted.get("annual_income") is not None and st.get("annual_turnover") is None and p.get("track") == "startup":
        st["annual_turnover"] = extracted["annual_income"]
        prefilled.append("startup.annual_turnover")
    if extracted.get("name") and not st.get("founder_name"):
        st["founder_name"] = extracted["name"]

    for key in ("aadhaar_masked", "pan_masked", "udyam_number", "dpiit_number", "ifsc", "consumer_number", "dob", "pincode", "state", "name"):
        if extracted.get(key):
            docs_store[key] = extracted[key]

    p["location"] = loc
    p["household"] = hh
    p["family_members"] = members
    if st:
        p["startup"] = st
    p["extracted_documents"] = docs_store
    return p, prefilled


def extract_document(file_bytes: bytes, filename: str = "", doc_type_hint: Optional[str] = None) -> Dict[str, Any]:
    """Full pipeline: raw document bytes -> OCR text -> structured masked fields."""
    raw_text = extract_text_from_bytes(file_bytes, filename=filename)
    fields = parse_document_fields(raw_text, doc_type_hint=doc_type_hint)
    return {
        "doc_type": fields.get("doc_type"),
        "fields": fields,
        "text_preview": raw_text[:400],
    }
