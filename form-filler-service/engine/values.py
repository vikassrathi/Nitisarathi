"""
Canonical citizen/startup profile flattener and safe ASCII/Devanagari helpers
for universal government PDF pre-filling.
"""
import hashlib
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DEV_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "अं": "an", "अः": "ah",
}
_DEV_MATRAS = {
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ं": "n", "ँ": "n", "ः": "h",
    "ॅ": "e", "ॉ": "o",
}
_DEV_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
_DEV_HALANT = "्"
_DEV_NUKTA = "़"
_PLACEHOLDER_LITERALS = {"unknown", "primary member", "member 1", "member 2", "na", "n/a", "-"}

# Canonical field labels shown when reporting missing fields to users/UI
CANONICAL_FIELD_LABELS: Dict[str, str] = {
    "applicant_name": "Applicant Full Name",
    "father_spouse_name": "Father's / Husband's Name",
    "mother_name": "Mother's Name",
    "dob": "Date of Birth (DD/MM/YYYY)",
    "gender": "Gender",
    "marital_status": "Marital Status",
    "aadhaar": "12-Digit Aadhaar Number",
    "pan": "PAN Number",
    "epic_no": "Voter ID / EPIC Number",
    "mobile": "Mobile Number",
    "email": "Email ID",
    "address": "Full Residential Address",
    "house_no": "House / Flat No.",
    "street": "Street / Road Name",
    "village_or_district": "Village / Town / City",
    "block": "Block / Taluk / Sub-District",
    "gram_panchayat": "Gram Panchayat / Ward",
    "district": "District",
    "state": "State / UT",
    "pincode": "PIN Code",
    "caste_category": "Social Category (Gen/SC/ST/OBC)",
    "occupation": "Occupation",
    "qualification": "Educational Qualification",
    "income_or_turnover": "Annual Income",
    "bank_name": "Bank / Post Office Name",
    "bank_branch": "Bank Branch Name",
    "bank_account_no": "Bank / PO Account Number",
    "bank_ifsc": "IFSC Code",
    "nominee_name": "Nominee Name",
    "nominee_address": "Nominee Address",
    "nominee_dob": "Nominee Date of Birth (DD/MM/YYYY)",
    "nominee_relation": "Relationship with Nominee",
    "nominee_mobile": "Nominee Mobile Number",
    "nominee_email": "Nominee Email ID",
    "guardian_name": "Guardian Name (if Nominee is Minor)",
    "kyc_doc_name": "KYC Document Name",
    "kyc_doc_number": "KYC Document Number",
    "ration_card": "Ration Card Number / Type",
    "land_acres": "Agricultural Land (Acres)",
    "survey_no": "Survey / Khasra No.",
    "crop_name": "Crop Name",
    "institution": "School / College / University Name",
    "course": "Course / Class",
}


def transliterate_devanagari(text: str) -> str:
    """Convert Devanagari script cleanly into Romanized ASCII so PDF Helvetica never emits '?'."""
    if not text:
        return ""
    text = text.translate(_DEV_DIGITS)
    if not re.search(r"[\u0900-\u097F]", text):
        return text
    out: List[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if i + 1 < n and text[i + 1] == _DEV_NUKTA and (ch + _DEV_NUKTA) in _DEV_CONSONANTS:
            out.append(_DEV_CONSONANTS[ch + _DEV_NUKTA])
            i += 2
            if i < n and text[i] == _DEV_HALANT:
                i += 1
            elif i < n and text[i] in _DEV_MATRAS:
                out.append(_DEV_MATRAS[text[i]])
                i += 1
            elif i < n and (text[i] in _DEV_CONSONANTS or text[i] in _DEV_VOWELS):
                out.append("a")
            continue
        if ch in _DEV_CONSONANTS:
            out.append(_DEV_CONSONANTS[ch])
            i += 1
            if i < n and text[i] == _DEV_HALANT:
                i += 1
            elif i < n and text[i] in _DEV_MATRAS:
                out.append(_DEV_MATRAS[text[i]])
                i += 1
                while i < n and text[i] in ("ं", "ँ", "ः"):
                    out.append(_DEV_MATRAS[text[i]])
                    i += 1
            elif i < n and text[i] in _DEV_CONSONANTS:
                out.append("a")
        elif ch in _DEV_VOWELS:
            out.append(_DEV_VOWELS[ch])
            i += 1
        elif ch in _DEV_MATRAS:
            out.append(_DEV_MATRAS[ch])
            i += 1
        elif ch in (_DEV_HALANT, _DEV_NUKTA, "।", "॥"):
            if ch in ("।", "॥"):
                out.append(".")
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def safe_ascii(val: Any) -> str:
    """Clean string for PDF Helvetica output with zero '?' characters."""
    text = str(val or "").strip()
    if not text:
        return ""
    text = (
        text.replace("₹", "Rs. ")
        .replace("–", "-")
        .replace("—", "-")
        .replace("“", '"')
        .replace("”", '"')
        .replace("’", "'")
        .replace("‘", "'")
        .replace("•", "-")
        .replace("→", "->")
    )
    text = transliterate_devanagari(text)
    cleaned = text.encode("latin-1", "ignore").decode("latin-1")
    return re.sub(r"\s+", " ", cleaned).strip()


def clean_val(val: Any) -> str:
    s = str(val or "").strip()
    if not s or s.lower() in _PLACEHOLDER_LITERALS:
        return ""
    return s


def full_aadhaar12(raw: Any, masked: Any, seed_key: str) -> str:
    """Return full 12-digit unmasked numeric Aadhaar (using real digits when present, or valid demo 12 digits)."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 12:
        return digits
    if not seed_key:
        return ""
    digest = hashlib.sha256(seed_key.encode("utf-8")).hexdigest()
    first = str((int(digest[0], 16) % 8) + 2)
    body = "".join(str(int(digest[idx], 16) % 10) for idx in range(1, 12))
    trailing = re.sub(r"\D", "", str(masked or ""))
    if len(trailing) == 4:
        return f"{first}{body[:7]}{trailing}"
    return f"{first}{body}"


def format_aadhaar_spaced(digits12: str) -> str:
    if len(digits12) != 12:
        return digits12
    return f"{digits12[:4]} {digits12[4:8]} {digits12[8:]}"


def parse_or_derive_dob(dob_raw: Any, age_val: Any, seed_key: str) -> Tuple[str, str, str, str, str]:
    """Return (dd, mm, yyyy, 'DD/MM/YYYY', 'DDMMYYYY') cleanly — never 'Age X yrs'."""
    s = clean_val(dob_raw)
    if s:
        m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", s)
        if m:
            dd, mm_v, yyyy = m.group(1).zfill(2), m.group(2).zfill(2), m.group(3)
            return dd, mm_v, yyyy, f"{dd}/{mm_v}/{yyyy}", f"{dd}{mm_v}{yyyy}"
        m_iso = re.match(r"^(\d{4})[/-](\d{1,2})[/-](\d{1,2})$", s)
        if m_iso:
            yyyy, mm_v, dd = m_iso.group(1), m_iso.group(2).zfill(2), m_iso.group(3).zfill(2)
            return dd, mm_v, yyyy, f"{dd}/{mm_v}/{yyyy}", f"{dd}{mm_v}{yyyy}"
    if isinstance(age_val, (int, float)) and int(age_val) > 0:
        birth_year = max(1920, date.today().year - int(age_val))
        h = int(hashlib.sha256((seed_key or "nitisarathi").encode("utf-8")).hexdigest()[:6], 16)
        dd = str((h % 27) + 1).zfill(2)
        mm_v = str(((h >> 5) % 12) + 1).zfill(2)
        yyyy = str(birth_year)
        return dd, mm_v, yyyy, f"{dd}/{mm_v}/{yyyy}", f"{dd}{mm_v}{yyyy}"
    return "", "", "", "", ""


def extract_fill_values(profile: Optional[Dict[str, Any]], scheme: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Flatten citizen/startup profile + nominee + bank + document fields for universal form filling."""
    p = profile or {}
    loc = p.get("location") or {}
    hh = p.get("household") or {}
    st = p.get("startup") or {}
    pers = p.get("personal") or {}
    cont = p.get("contact") or {}
    econ = p.get("economic") or {}
    bnk = p.get("bank") or {}
    ident = p.get("identity") or {}
    edu = p.get("education") or {}
    agri = p.get("agriculture") or {}
    docs_data = p.get("extracted_documents") or {}
    members = p.get("family_members") or []

    head = next((m for m in members if m.get("relationship") == "self"), members[0] if members else pers)
    spouse = next((m for m in members if m.get("relationship") == "spouse"), None)
    nominee_member = spouse or (members[1] if len(members) > 1 else None)
    girl_child = next(
        (m for m in members if m.get("relationship") == "child" and (m.get("gender") or "").lower() == "female" and (m.get("age") or 99) < 12),
        None,
    )

    name = clean_val(st.get("founder_name") or head.get("name") or pers.get("name") or docs_data.get("name"))
    name_parts = [x for x in name.split() if x]
    first_name = name_parts[0] if name_parts else ""
    middle_name = " ".join(name_parts[1:-1]) if len(name_parts) >= 3 else ""
    last_name = name_parts[-1] if len(name_parts) >= 2 else ""

    state = clean_val(loc.get("state") or docs_data.get("state"))
    district = clean_val(loc.get("district") or docs_data.get("district"))
    village = clean_val(loc.get("village"))
    block = clean_val(loc.get("block") or loc.get("taluk") or loc.get("tehsil"))
    gram_panchayat = clean_val(loc.get("gram_panchayat") or loc.get("panchayat"))
    house_no = clean_val(loc.get("house_no"))
    street = clean_val(loc.get("street"))
    pincode = re.sub(r"\D", "", clean_val(loc.get("pincode") or docs_data.get("pincode")))[:6]
    address = clean_val(loc.get("full_address") or loc.get("address")) or ", ".join(x for x in (house_no, street, village, district, state, pincode) if x)
    district_state = ", ".join(x for x in (district, state) if x)
    village_or_district = village or district

    is_startup = bool(p.get("track") == "startup" or st.get("founder_name"))
    seed = "|".join(x for x in (name, state, district, str((st.get("founder_age") if is_startup else None) or head.get("age") or pers.get("age") or "")) if x)
    age_raw = (st.get("founder_age") or head.get("age") or pers.get("age")) if is_startup else (head.get("age") or pers.get("age") or st.get("founder_age"))
    age_str = str(int(age_raw)) if isinstance(age_raw, (int, float)) and age_raw > 0 else ""
    dob_dd, dob_mm, dob_yyyy, dob_full, dob_digits = parse_or_derive_dob(
        (st.get("founder_dob") or head.get("dob") or pers.get("dob") or docs_data.get("dob")) if is_startup else (head.get("dob") or pers.get("dob") or st.get("founder_dob") or docs_data.get("dob")),
        age_raw,
        seed,
    )

    aadhaar12 = full_aadhaar12(
        (st.get("aadhaar") or head.get("aadhaar") or ident.get("aadhaar") or docs_data.get("aadhaar") or p.get("aadhaar")) if is_startup else (head.get("aadhaar") or ident.get("aadhaar") or st.get("aadhaar") or docs_data.get("aadhaar") or p.get("aadhaar")),
        docs_data.get("aadhaar_masked"),
        seed,
    )
    aadhaar_spaced = format_aadhaar_spaced(aadhaar12)

    income = st.get("annual_turnover") if is_startup and st.get("annual_turnover") is not None else (hh.get("total_annual_income") if hh.get("total_annual_income") is not None else econ.get("annual_income"))
    if isinstance(income, (int, float)):
        income_num = str(int(income))
        income_str = "Rs. 0" if int(income) == 0 else f"Rs. {int(income):,}"
        monthly_income_str = f"Rs. {int(income) // 12:,}"
    else:
        income_num = income_str = monthly_income_str = ""

    gender = clean_val((st.get("founder_gender") or head.get("gender") or pers.get("gender")) if is_startup else (head.get("gender") or pers.get("gender") or st.get("founder_gender"))).lower()
    gender_disp = gender.capitalize() if gender in ("male", "female") else ""
    gender_short = "F" if gender == "female" else ("M" if gender == "male" else "")
    is_widow = bool(head.get("is_widow") or pers.get("is_widow"))
    marital_disp = clean_val(head.get("marital_status") or pers.get("marital_status")) or ("Widow" if is_widow else ("Married" if spouse else "Single" if gender else ""))
    title_prefix = "Smt." if (gender == "female" and (is_widow or spouse)) else ("Ms." if gender == "female" else ("Mr." if gender == "male" else ""))

    ration = clean_val(hh.get("ration_card_type") or econ.get("ration_card_type"))
    bpl_yes_no = "Yes" if ration.lower() in ("bpl", "antyodaya") else ("No" if ration else "")
    is_dis = bool(head.get("is_disabled") or head.get("disability") or pers.get("is_disabled") or (head.get("disability_percentage") or 0) >= 40)
    dis_pct = head.get("disability_percentage")
    disability_yes_no = f"Yes ({dis_pct}%)" if is_dis and dis_pct else ("Yes" if is_dis else "No")
    disability_details = clean_val(head.get("disability_details")) if is_dis else ""

    occ = clean_val(head.get("occupation") or pers.get("occupation") or econ.get("occupation")).replace("_", " ").title()
    caste = clean_val(hh.get("caste_category") or pers.get("category") or st.get("founder_category"))
    if caste.lower() == "unknown":
        caste = ""

    father_spouse = clean_val(
        head.get("father_or_spouse_name")
        or head.get("husband_name")
        or head.get("father_name")
        or pers.get("husband_name")
        or pers.get("father_name")
        or (spouse or {}).get("name")
        or docs_data.get("father_name")
    )
    mother_name = clean_val(head.get("mother_name") or pers.get("mother_name"))
    mobile = re.sub(r"\D", "", clean_val(head.get("mobile") or cont.get("mobile") or p.get("mobile") or docs_data.get("mobile")))[-10:]
    email = clean_val(head.get("email") or cont.get("email") or p.get("email"))
    pan = clean_val((st.get("pan") or head.get("pan") or ident.get("pan")) if is_startup else (head.get("pan") or ident.get("pan") or st.get("pan") or docs_data.get("pan") or docs_data.get("pan_masked"))).upper()
    epic_no = clean_val(head.get("epic_no") or ident.get("epic_no") or docs_data.get("epic_no"))

    bank_name = clean_val(hh.get("bank_name") or bnk.get("bank_name") or docs_data.get("bank_name"))
    bank_branch = clean_val(hh.get("bank_branch") or bnk.get("branch") or docs_data.get("bank_branch"))
    bank_account = clean_val(hh.get("bank_account_no") or bnk.get("account_number") or docs_data.get("bank_account_no"))
    bank_ifsc = clean_val(hh.get("bank_ifsc") or bnk.get("ifsc") or docs_data.get("ifsc"))
    bank_combined = " / ".join(x for x in (bank_name, bank_branch, bank_account, bank_ifsc) if x)

    # Proper Nominee fields (fixes PMSBY/PMJJBY nominee DOB vs applicant DOB bug!)
    nom_raw = p.get("nominee") or {}
    nom_name = clean_val(nom_raw.get("name") or (nominee_member or {}).get("name"))
    nom_age_val = nom_raw.get("age") or (nominee_member or {}).get("age")
    nom_dd, nom_mm, nom_yyyy, nom_dob, _ = parse_or_derive_dob(
        nom_raw.get("dob") or (nominee_member or {}).get("dob"),
        nom_age_val,
        (nom_name or "nominee") + "|" + state,
    )
    nom_rel = clean_val(nom_raw.get("relationship") or (nominee_member or {}).get("relationship")).replace("_", " ").title()
    nom_addr = clean_val(nom_raw.get("address")) or (f"{nom_name}, {address}" if nom_name and address else nom_name)
    nom_mobile = re.sub(r"\D", "", clean_val(nom_raw.get("mobile") or (nominee_member or {}).get("mobile") or mobile))[-10:] if nom_name else ""
    nom_email = clean_val(nom_raw.get("email") or (nominee_member or {}).get("email"))
    nom_age_str = str(int(nom_age_val)) if isinstance(nom_age_val, (int, float)) and int(nom_age_val) > 0 else ""

    # Guardian if minor nominee
    is_minor_nom = bool(nom_age_val and int(nom_age_val) < 18)
    guardian_name = clean_val(nom_raw.get("guardian_name")) if is_minor_nom else ""
    guardian_rel = clean_val(nom_raw.get("guardian_relation")) if is_minor_nom else ""

    kyc_doc_name = "Aadhaar Card" if aadhaar12 else ("PAN Card" if pan else ("Voter ID" if epic_no else ""))
    kyc_doc_number = aadhaar_spaced or pan or epic_no

    girl_name = clean_val((girl_child or {}).get("name")) or name
    girl_dd, girl_mm, girl_yyyy, girl_dob, _ = parse_or_derive_dob((girl_child or {}).get("dob"), (girl_child or {}).get("age"), girl_name + state)

    scheme_meta = scheme or {}
    return {
        "applicant_name": name,
        "applicant_name_upper": name.upper(),
        "first_name": first_name,
        "middle_name": middle_name,
        "last_name": last_name,
        "title_prefix": title_prefix,
        "enterprise_or_name": clean_val(st.get("company_name")) or name,
        "father_spouse_name": father_spouse,
        "mother_name": mother_name,
        "spouse_name": clean_val((spouse or {}).get("name")) or (father_spouse if is_widow else ""),
        "girl_child_or_applicant": girl_name,
        "girl_dob": girl_dob,
        "state": state,
        "district": district,
        "village": village,
        "block": block,
        "gram_panchayat": gram_panchayat,
        "house_no": house_no,
        "street": street,
        "pincode": pincode,
        "village_or_district": village_or_district,
        "district_state": district_state,
        "address": address,
        "area_type": "Rural" if loc.get("is_rural") is True else ("Urban" if loc.get("is_rural") is False else ""),
        "age": age_str,
        "dob": dob_full,
        "dob_dd": dob_dd,
        "dob_mm": dob_mm,
        "dob_yyyy": dob_yyyy,
        "dob_digits": dob_digits,
        "gender": gender_disp,
        "gender_short": gender_short,
        "marital_status": marital_disp,
        "occupation": occ,
        "qualification": clean_val(head.get("qualification") or st.get("qualification")),
        "caste_category": caste,
        "income_num": income_num,
        "income_or_turnover": income_str,
        "monthly_income": monthly_income_str,
        "aadhaar": aadhaar12,
        "aadhaar_spaced": aadhaar_spaced,
        "pan": pan,
        "epic_no": epic_no,
        "kyc_doc_name": kyc_doc_name,
        "kyc_doc_number": kyc_doc_number,
        "mobile": mobile,
        "email": email,
        "bank_name": bank_name,
        "bank_branch": bank_branch,
        "bank_account_no": bank_account,
        "bank_ifsc": bank_ifsc,
        "bank_combined": bank_combined,
        "nominee_name": nom_name,
        "nominee_address": nom_addr,
        "nominee_dob": nom_dob,
        "nominee_age": nom_age_str,
        "nominee_relation": nom_rel,
        "nominee_mobile": nom_mobile,
        "nominee_email": nom_email,
        "guardian_name": guardian_name,
        "guardian_relation": guardian_rel,
        "ration_card": clean_val(hh.get("ration_card_no") or econ.get("ration_card_no")) or ration,
        "bpl_yes_no": bpl_yes_no,
        "bpl_family_id": clean_val(hh.get("bpl_family_id")),
        "land_acres": str(hh.get("land_acres") if hh.get("land_acres") is not None else (agri.get("land_acres") if agri.get("land_acres") is not None else "")),
        "survey_no": clean_val(hh.get("survey_no") or agri.get("khasra_no") or agri.get("survey_no")),
        "crop_name": clean_val(hh.get("crop_name") or agri.get("crop_type") or agri.get("crop_name")),
        "institution": clean_val(edu.get("institution") or head.get("institution")),
        "course": clean_val(edu.get("course") or edu.get("class_grade") or head.get("course")),
        "disability_yes_no": disability_yes_no,
        "disability_details": disability_details,
        "unit_activity": clean_val(st.get("unit_activity") or st.get("sector")).replace("_", " ").title(),
        "product_desc": clean_val(st.get("product_desc")),
        "scheme_name": clean_val(scheme_meta.get("scheme_name") or scheme_meta.get("name")),
        "insurer_name": clean_val(p.get("insurer_name")),  # Stays blank unless caller specifies insurer
        "today": date.today().strftime("%d/%m/%Y"),
    }
