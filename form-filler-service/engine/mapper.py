"""
Semantic Field Mapper & Missing-Fields Analyzer.

Maps extracted PDF Slot geometries -> canonical NitiSarathi profile keys using:
  Tier 1: Rich Bilingual (English + Hindi) contextual rule engine.
  Tier 2: Optional Azure OpenAI GPT refinement (runs once per unseen PDF and caches
          `<stem>.schema.json`, so runtime filling is < 40ms with zero LLM latency).
Also computes what fields a form needs that the citizen profile has vs. is missing.
"""
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .values import CANONICAL_FIELD_LABELS

logger = logging.getLogger(__name__)

SCHEMAS_DIR = Path(__file__).resolve().parent.parent / "schemas"
SCHEMAS_DIR.mkdir(parents=True, exist_ok=True)

# Labels that belong ONLY to bank/government officials, signatures, or conditional insurer headers
_SKIP_PATTERNS = re.compile(
    r"(for\s+office|office\s+use|official\s+use|for\s+bank\s+use|signature|thumb\s+impression|"
    r"rubber\s+stamp|seal\s+and\s+signature|counter\s+signature|verification\s+officer|"
    r"policy\s+no|master\s+policy|application\s+sl|sl\.\s*no|if\s+yes,?\s*details|"
    r"enrolment\s+id|\beid\b|consumer\s+number\s*\(if\s+allotted|dealer/distributor|"
    r"paste\s+(your\s+)?photo|relationship\s+to\s+head|not\s+applicable|लागू\s+नहीं|"
    r"aadhaar\s+card\s+of|identity\s+card\s+of|aadhaar\s+enrolment\s+slip|page\s+of\s+pass\s+book|mcp\s+card|"
    r"नामांकन\s+पर्ची|आंगनवाड़ी\s+कार्यकर्ता|post\s+office\s+name|डाकघर\s+का\s+नाम|"
    r"पेंशन\s*विवरण|अंशदान\s*की\s*आवधिकता|"
    r"कार्यालय\s+उपयोग|बैंक\s+द्वारा\s+भरा|केवल\s+कार्यालय|हस्ताक्षर|मुहर|मोहर|अंगूठे\s+का\s+निशान)",
    re.I,
)


def _rule_map_slot(slot: Dict[str, Any]) -> Tuple[Optional[str], bool, Optional[str]]:
    """
    Deterministically map a slot -> (profile_key, skip, match_option).
    Handles English, bilingual Hindi/Devanagari, contextual sections, and comb sizes.
    """
    lbl = (slot.get("label") or "").strip()
    sec = (slot.get("section") or "").strip()
    opt = (slot.get("option_text") or "").strip()
    stype = slot.get("slot_type", "")
    cell_count = slot.get("cell_count") or 0
    combined = f"{sec} {lbl} {opt}".lower()

    if not combined.strip():
        return None, True, None

    # Office-only, signature, stamps, or already pre-printed insurer/policy placeholders
    if stype != "checkbox" and _SKIP_PATTERNS.search(f"{sec} {lbl}"):
        return None, True, None
    if re.match(r"^(no\.?|sl\.?\s*no\.?|न\.?|नं\.?|क्र\.?)$", lbl.strip().lower()):
        return None, True, None
    if "minor account holder" in lbl.lower():
        return None, True, None
    if "(name of insurer)" in combined or "name of insurer" in combined:
        return "insurer_name", False, None

    # Checkboxes mapped by option token + group
    if stype == "checkbox":
        o_low = opt.lower()
        l_low = lbl.lower()
        if re.search(r"\bmale\b|पुरुष|पु\.", o_low) and "female" not in o_low:
            return "gender", False, "Male"
        if re.search(r"\bfemale\b|महिला|स्त्री", o_low):
            return "gender", False, "Female"
        if re.search(r"\bmarried\b|विवाहित", o_low):
            return "marital_status", False, "Married"
        if re.search(r"\bwidow\b|विधवा", o_low):
            return "marital_status", False, "Widow"
        if re.search(r"\bgeneral\b|सामान्य", o_low):
            return "caste_category", False, "General"
        if re.search(r"\bobc\b|अन्य\s*पिछ", o_low):
            return "caste_category", False, "OBC"
        if re.search(r"\bsc\b|अनुसूचित\s*जाति", o_low):
            return "caste_category", False, "SC"
        if re.search(r"\bst\b|अनुसूचित\s*जनजाति", o_low):
            return "caste_category", False, "ST"
        if "bpl" in l_low and ("yes" in o_low or "हाँ" in o_low):
            return "bpl_yes_no", False, "Yes"
        if "disab" in l_low and ("no" in o_low or "नहीं" in o_low):
            return "disability_yes_no", False, "No"
        if "adhar" in combined or "aadhaar" in combined or "consent" in combined:
            if "yes" in o_low or "हाँ" in o_low:
                return "aadhaar", False, "__NONEMPTY__"
        return None, True, None

    # Context checks: Guardian vs Nominee vs Spouse/Husband vs Depositor/Proposer
    is_nominee = any(k in combined for k in ("nominee", "नामिति", "नामिती", "नामित", "नालमनी", "नािमित", "नामांकित", "नामांफकत"))
    is_guardian = any(k in combined for k in ("guardian", "appointee", "संरक्षक")) and not any(k in lbl.lower() for k in ("applicant/guardian", "name of guardian", "आवेदक/ संरक्षक", "आवेदक/संरक्षक", "आवेदक / संरक्षक"))

    # If label explicitly means Applicant OR Guardian ("आवेदक/संरक्षक का नाम"), fill applicant!
    if any(k in lbl.lower() for k in ("आवेदक/ संरक्षक", "आवेदक/संरक्षक", "आवेदक / संरक्षक", "applicant/guardian")):
        if "aadhaar" in lbl.lower() or "आधार" in lbl.lower():
            return "aadhaar_spaced", False, None
        if "pan" in lbl.lower() or "पैन" in lbl.lower():
            return "pan", False, None
        return "applicant_name", False, None

    # If both nominee & guardian appear (e.g. "Guardian / appointee (if nominee is minor)"), treat as guardian!
    if "guardian" in lbl.lower() or "appointee" in lbl.lower() or "संरक्षक" in lbl:
        if "relation" in lbl.lower() or "संबंध" in lbl:
            return "guardian_relation", False, None
        if "mobile" in lbl.lower() or "मोबाइल" in lbl:
            return None, True, None
        if "email" in lbl.lower() or "ई-मेल" in lbl or "ईमेल" in lbl:
            return None, True, None
        return "guardian_name", False, None

    if is_nominee:
        if any(k in lbl.lower() for k in ("date of birth", "dob", "जन्म", "जन्मनर्धथ")):
            return "nominee_dob", False, None
        if any(k in lbl.lower() for k in ("relation", "संबंध", "रिश्ता")):
            return "nominee_relation", False, None
        if any(k in lbl.lower() for k in ("mobile", "phone", "मोबाइल")):
            return "nominee_mobile", False, None
        if "email" in lbl.lower() or "ई-मेल" in lbl or "ईमेल" in lbl:
            return "nominee_email", False, None
        if "age" in lbl.lower() or "आयु" in lbl or "उम्र" in lbl:
            return "nominee_age", False, None
        if ("address" in lbl.lower() or "पता" in lbl or "पर्ा" in lbl) and ("name" in lbl.lower() or "नाम" in lbl):
            return "nominee_address", False, None
        if "address" in lbl.lower() or "पता" in lbl or "पर्ा" in lbl:
            return "nominee_address", False, None
        return "nominee_name", False, None

    # Comb box hints by box count + label
    if stype == "comb_grid":
        if cell_count == 12 or ("aadhaar" in combined or "aadhar" in combined or "आधार" in combined or "card number" in lbl.lower()):
            return "aadhaar", False, None
        if (cell_count == 8 and ("birth" in combined or "dob" in combined or "dd mm" in combined or "जन्म" in combined)) or (
            any(k in combined for k in ("date of birth", "dob", "dd mm", "ddmmyyyy", "जन्मतिथि", "जन्म तिथि", "जन्म दिनांक"))
        ):
            return "dob_digits", False, None
        if cell_count == 6 and ("pin" in combined or "पिन" in combined):
            return "pincode", False, None
        if cell_count == 10 and ("mobile" in combined or "phone" in combined or "मोबाइल" in combined):
            return "mobile", False, None

    # Core standard fields (English + Hindi + Marathi + Gujarati + Kannada + Tamil + Bengali)
    l_low = lbl.lower()
    if any(k in l_low for k in ("aadhaar", "aadhar", "आधार", "यूनिक आईडी", "uid", "આધાર", "ಆಧಾರ್", "ஆதார்", "আধার")):
        return "aadhaar_spaced", False, None
    if re.search(r"\bpan\b|permanent account number|पैन|પાન|ಪ್ಯಾನ್|பான்", l_low):
        return "pan", False, None
    if any(k in l_low for k in ("ifsc", "आईएफएससी", "आईएफ़एससी", "ifs/bank", "આઇએફએસસી", "आयएफएससी", "ಐಎಫ್‌ಎಸ್‌ಸಿ")):
        return "bank_ifsc", False, None
    if any(k in l_low for k in ("account no", "a/c no", "saving a/c", "खाता सं", "खार्ा सं", "खाता क्र", "खाते क्रमांक", "खाता*", "ખાતા નં", "ખારા નં", "ಬ್ಯಾಂಕ್ ಖಾತೆ", "ಖಾತೆ", "வங்கி கணக்கு", "হিসাব নম্বর")):
        return "bank_account_no", False, None
    if any(k in l_low for k in ("bank / post office", "bank/ post office", "bank name", "name of bank", "name of the bank", "बैंक का नाम", "ब क का नाम", "बैंक/डाकघर", "बैंक/डाकर्र", "बँकेचे", "બેંકનું નામ", "બેંક", "ಬ್ಯಾಂಕ್", "வங்கி பெயர்")):
        return "bank_name", False, None
    if "branch" in l_low or "शाखा" in l_low or "શાખા" in l_low or "ಶಾಖೆ" in l_low or "கிளை" in l_low:
        return "bank_branch", False, None
    if any(k in l_low for k in ("kyc* document", "kyc document", "name of the kyc", "identity proof", "केवाईसी प्रपत्र", "पहचान पत्र")):
        return "kyc_doc_name", False, None
    if any(k in l_low for k in ("kyc* id", "kyc id", "identity number", "केवाईसी आईडी", "पहचान पत्र सं")):
        return "kyc_doc_number", False, None
    if any(k in l_low for k in ("father", "husband", "spouse", "पिता", "वपर्ा", "पति", "पत्नी", "जीवन साथी", "पनर्", "पत्नीचे", "पतीचे", "વડીલ", "પિતા", "પતિ", "ಪತಿಯ", "ತಂದೆ", "தந்தை", "கணவர்", "পিতার", "স্বামীর")):
        return "father_spouse_name", False, None
    if any(k in l_low for k in ("mother", "माता", "मार्ा", "आईचे", "માતા", "ತಾಯಿ", "தாய்")):
        return "mother_name", False, None
    if any(k in l_low for k in ("date of birth", "dob", "dd/mm/year", "dd/mm/yyyy", "जन्मतिथि", "जन्म तिथि", "जन्म दिनांक", "दिन/माह/वर्ष", "जन्मनर्धथ", "જન્મ તારીખ", "જન્મતારીખ", "ಹುಟ್ಟಿದ ದಿನಾಂಕ", "பிறந்த தேதி", "জন্ম তারিখ")):
        return "dob", False, None
    if re.search(r"\bage\b|आयु|उम्र|वय|ઉંમર|વય|ವಯಸ್ಸು|வயது|বয়স", l_low):
        return "age", False, None
    if any(k in l_low for k in ("gender", "sex", "लिंग", "લિંગ", "ಲಿಂಗ", "பாலினம்", "লিঙ্গ")):
        return "gender", False, None
    if any(k in l_low for k in ("marital", "वैवाहिक", "लग्न", "લગ્ન", "વિવાહિત", "ವೈವಾಹಿಕ")):
        return "marital_status", False, None
    if any(k in l_low for k in ("email", "e-mail", "ई-मेल", "ईमेल", "ઈ-મેલ", "ઈમેલ")):
        return "email", False, None
    if any(k in l_low for k in ("mobile", "phone", "telephone", "मोबाइल", "मोबाईल", "दूरभाष", "મોબાઈલ", "મોબાઇલ", "ಮೊಬೈಲ್", "கைபேசி", "মোবাইল")):
        return "mobile", False, None
    if any(k in l_low for k in ("pin code", "pincode", "pin*", "पिन कोड", "पिन", "पिनकोड", "वपन कोड", "वपन", "પીનકોડ", "પિનકોડ", "ಪಿನ್", "பின்")) or l_low.strip(": ") in ("pin", "pin no"):
        return "pincode", False, None
    # Sub-district / block / tehsil MUST be checked BEFORE bare 'district'
    if any(k in l_low for k in ("subdistrict", "sub district", "sub-district", "block", "taluk", "tehsil", "उपजिला", "उप-जिला", "उप जिला", "ब्लाक", "ब्लॉक", "प्रखंड", "तहसील", "तालुका", "તાલુકો", "ತಾಲ್ಲೂಕು", "வட்டாரம்")):
        return "block", False, None
    if (any(k in l_low for k in ("village", "town", "locality", "गाँव", "गांव", "ग्राम", "शहर", "नगर", "मोहल्ला", "िाम", "गाव", "ગામ", "ಗ್ರಾಮ", "கிராமம்")) or re.search(r"\bcity\b", l_low)) and not any(c in l_low for c in ("code", "कोड", "संख्या")):
        return "village_or_district", False, None
    if any(k in l_low for k in ("district", "जिला", "जिले", "जजले", "जिल्हा", "જિલ્લો", "જિલ્લા", "ಜಿಲ್ಲೆ", "மாவட்டம்", "জেলা")):
        return "district", False, None
    if any(k in l_low for k in ("state", "राज्य", "રાજ્ય", "ರಾಜ್ಯ", "மாநிலம்", "রাজ্য")):
        return "state", False, None
    if any(k in l_low for k in ("panchayat", "पंचायत", "ग्रामपंचायत", "પંચાયત")):
        return "gram_panchayat", False, None
    if any(k in l_low for k in ("house no", "house/ flat", "मकान", "घर नं", "ઘર નં")):
        return "house_no", False, None
    if any(k in l_low for k in ("street", "road", "गली", "सड़क", "શેરી")):
        return "street", False, None
    if any(k in l_low for k in ("address", "पता", "पर्ा", "पत्ता", "સરનામું", "સરનામુ", "ವಿಳಾಸ", "முகவரி", "ঠিকানা")):
        return "address", False, None
    if any(k in l_low for k in ("category", "caste", "community", "श्रेणी", "जाति", "वर्ग", "જ્ઞાતિ", "વર્ગ", "ವರ್ಗ", "சமூகப்பிரிவு", "வகுப்பு")):
        return "caste_category", False, None
    if any(k in l_low for k in ("occupation", "profession", "व्यवसाय", "पेशा", "વ્યવસાય", "ઉદ્યોગ")):
        return "occupation", False, None
    if any(k in l_low for k in ("college", "university", "institution", "institute", "school", "महाविद्यालय", "विश्वविद्यालय", "कॉलेज", "શાળા", "કોલેજ", "கல்லூரி")):
        return "institution", False, None
    if any(k in l_low for k in ("course", "qualification", "योग्यता", "शिक्षण", "લાયકાત")):
        return "course", False, None
    if any(k in l_low for k in ("income", "वार्षिक पारिवारिक आय", "पारिवारिक आय", "आय", "उत्पन्न", "આવક", "ಆದಾಯ", "வருமானம்")):
        return "income_or_turnover", False, None
    if any(k in l_low for k in ("disability", "disabled", "दिव्यांग", "विकलांग", "अशक्तता", "अशतर्र्ा")):
        if "detail" in l_low or "विवरण" in l_low or "वववरण" in l_low:
            return "disability_details", False, None
        return "disability_yes_no", False, None
    if any(k in l_low for k in ("ration card", "राशन कार्ड", "रेशनकार्ड", "રેશનકાર્ડ", "குடும்ப அட்டை")):
        return "ration_card", False, None
    if any(k in l_low for k in ("epic", "voter", "मतदाता", "મતદાર")):
        return "epic_no", False, None
    if any(k in l_low for k in ("survey", "khasra", "खसरा", "સર્વે", "சர்வே")):
        return "survey_no", False, None
    if any(k in l_low for k in ("area in acre", "land", "एकड़", "જમીન", "நில")):
        return "land_acres", False, None
    if any(k in l_low for k in ("crop", "फसल", "પાક", "பயிர்")):
        return "crop_name", False, None
    if any(k in l_low for k in ("enterprise", "company", "उद्यम", "નிறுவனம்")):
        return "enterprise_or_name", False, None
    if any(k in l_low for k in ("first name", "प्रथम नाम")):
        return "first_name", False, None
    if any(k in l_low for k in ("last name", "अंतिम नाम")):
        return "last_name", False, None
    if any(k in l_low for k in ("scheme", "योजना", "યોજના", "திட்டம்")):
        return "scheme_name", False, None
    if any(k in l_low for k in ("date", "दिनांक", "तिथि", "तारीख", "તારીખ", "ದಿನಾಂಕ", "தேதி")):
        return "today", False, None
    if any(k in l_low for k in ("place", "स्थान", "ठिकाण", "સ્થળ")):
        return "district", False, None
    if l_low.strip(": ") in ("name", "full name", "name:", "पूरा नाम", "नाम", "नाव", "નામ", "ಹೆಸರು", "பெயர்") or any(k in l_low for k in (
        "account holder", "applicant", "beneficiary", "depositor", "proposer", "head of",
        "pensioner", "member", "subscriber", "student", "sportsperson", "consumer",
        "certified that", "ms./mr", "shri/smt", "girl", "child",
        "मुखिया", "नाम", "आवेदक", "लाभार्थी", "खाताधारक", "खार्ाधारक", "बालिका",
        "संपूर्ण नाव", "महिलेचे", "લાભાર્થી", "દિકરીનું નામ", "વિદ્યાર્થી", "ಅರ್ಜಿದಾರರ", "ಯಜಮಾನಿಯ", "ಹೆಸರು", "பெயர்", "নাম",
    )):
        return "applicant_name", False, None

    return None, False, None


def _azure_ai_refine(slots: List[Dict[str, Any]], form_name: str) -> Dict[str, Dict[str, Any]]:
    """
    Optional Azure AI GPT semantic mapping for ambiguous/unmapped slots.
    Runs once per PDF when AZURE_AI_ENDPOINT + AZURE_AI_KEY + AZURE_AI_CHAT_DEPLOYMENT are set.
    """
    endpoint = os.getenv("AZURE_AI_ENDPOINT", "").strip().rstrip("/")
    api_key = os.getenv("AZURE_AI_KEY", "").strip()
    deployment = os.getenv("AZURE_AI_CHAT_DEPLOYMENT", "").strip()
    version = os.getenv("AZURE_AI_API_VERSION", "2025-04-01-preview").strip()
    if not (endpoint and api_key and deployment):
        return {}

    compact = [
        {
            "id": s["slot_id"],
            "p": s["page"],
            "t": s["slot_type"],
            "n": s.get("cell_count"),
            "sec": s.get("section", ""),
            "lbl": (s.get("label") or "")[:90],
            "opt": (s.get("option_text") or "")[:40],
        }
        for s in slots[:80]
        if not s.get("profile_key") and not s.get("skip")
    ]
    if not compact:
        return {}

    allowed_keys = list(CANONICAL_FIELD_LABELS.keys()) + ["dob_digits", "today", "insurer_name", "guardian_relation", "disability_yes_no", "bpl_yes_no", "aadhaar_spaced"]
    prompt = (
        f"Map extracted PDF form slots for '{form_name}' to canonical profile keys.\n"
        f"Allowed keys: {', '.join(allowed_keys)}.\n"
        f"Set skip=true for official-only/signature/stamp/insurer/policy/conditional irrelevant fields.\n"
        f"Return JSON: {{\"mappings\": {{\"<slot_id>\": {{\"profile_key\": \"<key|null>\", \"skip\": false, \"match_option\": null}}}}}}.\n"
        f"Slots: {json.dumps(compact, ensure_ascii=False)}"
    )
    try:
        resp = httpx.post(
            f"{endpoint}/openai/deployments/{deployment}/chat/completions?api-version={version}",
            json={
                "messages": [
                    {"role": "system", "content": "You map Government of India PDF form fields accurately. Output strict JSON."},
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": 1200,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
            },
            headers={"api-key": api_key},
            timeout=25,
        )
        if resp.status_code == 200:
            raw = resp.json()["choices"][0]["message"]["content"]
            parsed = json.loads(raw)
            return parsed.get("mappings") or {}
    except Exception as exc:
        logger.info("Azure AI form slot refinement skipped (%s): %s", form_name, exc)
    return {}


def _schema_cache_path(pdf_bytes: bytes, form_name: str) -> Tuple[Path, str]:
    digest = hashlib.sha256(pdf_bytes).hexdigest()[:10]
    safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(form_name).stem).strip("_") or "form"
    return SCHEMAS_DIR / f"{safe_stem}_{digest}.schema.json", digest


def load_cached_schema(pdf_bytes: bytes, form_name: str) -> Optional[Dict[str, Any]]:
    """Return cached schema JSON from disk if already analyzed for this exact PDF."""
    schema_path, _ = _schema_cache_path(pdf_bytes, form_name)
    if schema_path.is_file():
        try:
            return json.loads(schema_path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def get_or_analyze_schema(
    pdf_bytes: bytes,
    form_name: str,
    analyze_fn: Any,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Load cached schema immediately (~5ms) or run analyze_fn once and cache the result."""
    if not force_refresh:
        cached = load_cached_schema(pdf_bytes, form_name)
        if cached is not None:
            return cached
    analyzed = analyze_fn(pdf_bytes, form_name=form_name)
    return build_or_load_schema(pdf_bytes, form_name, analyzed, force_refresh=True)


def build_or_load_schema(
    pdf_bytes: bytes,
    form_name: str,
    analyzed: Dict[str, Any],
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Build or load cached `<stem>_<hash>.schema.json` with semantic mappings for every slot."""
    schema_path, digest = _schema_cache_path(pdf_bytes, form_name)

    if schema_path.is_file() and not force_refresh:
        try:
            return json.loads(schema_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    slots = []
    for raw_slot in analyzed.get("slots", []):
        s = dict(raw_slot)
        pkey, skip, mopt = _rule_map_slot(s)
        s["profile_key"] = pkey
        s["skip"] = skip
        s["match_option"] = mopt
        slots.append(s)

    # Optional Tier 2 Azure GPT refinement for any ambiguous remaining slots
    ai_map = _azure_ai_refine(slots, form_name)
    if ai_map:
        for s in slots:
            if not s["profile_key"] and not s["skip"] and s["slot_id"] in ai_map:
                upd = ai_map[s["slot_id"]] or {}
                if upd.get("skip"):
                    s["skip"] = True
                elif upd.get("profile_key"):
                    s["profile_key"] = upd["profile_key"]
                    s["match_option"] = upd.get("match_option")

    schema = {
        "form_name": form_name,
        "sha256_10": digest,
        "page_count": analyzed.get("page_count", 0),
        "pages": analyzed.get("pages", []),
        "slots": slots,
    }
    try:
        schema_path.write_text(json.dumps(schema, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        logger.warning("Could not persist schema cache %s: %s", schema_path, exc)
    return schema


def compute_missing_fields(schema: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
    """Identify every field the PDF requests and split into present vs missing from the profile."""
    requested_keys: List[str] = []
    for s in schema.get("slots", []):
        if s.get("skip"):
            continue
        k = s.get("profile_key")
        if k and k not in requested_keys and k not in ("today", "scheme_name"):
            requested_keys.append(k)

    present = []
    missing = []
    for k in requested_keys:
        norm_k = {"aadhaar_spaced": "aadhaar", "dob_digits": "dob", "first_name": "applicant_name", "last_name": "applicant_name"}.get(k, k)
        val = values.get(k) or values.get(norm_k)
        entry = {"key": norm_k, "label": CANONICAL_FIELD_LABELS.get(norm_k, norm_k.replace("_", " ").title())}
        if val:
            if entry not in present:
                present.append(entry)
        else:
            if entry not in missing and entry not in present:
                missing.append(entry)

    total = len(present) + len(missing)
    return {
        "total_mapped_fields": total,
        "present_count": len(present),
        "missing_count": len(missing),
        "coverage_pct": round((len(present) / total) * 100, 1) if total else 100.0,
        "present_fields": present,
        "missing_fields": missing,
    }
