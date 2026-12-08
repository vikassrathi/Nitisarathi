"""
Startup & Sector-Specific Intake Handler.

Completely isolated from Family/BPL intake:
- Detects startup / business / sector intent (e.g., renewable energy, electricity,
  EV, AI/deeptech, biotech, agritech, manufacturing, textiles, exports).
- Collects startup clarity fields (sector, state, entity type, DPIIT/Udyam status,
  years in operation, annual turnover, founder profile) in any order—even from
  one spoken paragraph or uploaded documents (PAN, Udyam, DPIIT, ITR).
"""
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from agents.contracts import IntakeStage
from agents.prompts.intake import CASTE_CATEGORY_MAPPING
from utils import azure_ai

logger = logging.getLogger(__name__)

STARTUP_TRIGGER_KEYWORDS = (
    "startup", "start up", "start-up", "founder", "entrepreneur", "incorporate",
    "dpiit", "udyam", "msme", "seed fund", "pvt ltd", "private limited", "llp",
    "proprietary", "proprietorship", "renewable energy", "electricity startup",
    "solar business", "solar company", "ev charging", "clean energy",
    "स्टार्टअप", "बिज़नेस", "कंपनी", "उद्यम", "व्यापार", "व्यवसाय",
)

SECTOR_KEYWORDS: List[Tuple[str, Tuple[str, ...]]] = [
    ("electricity", (
        "electricity", "power sector", "smart grid", "microgrid", "discom",
        "power distribution", "substation", "smart meter", "grid", "बिजली", "विद्युत",
    )),
    ("renewable_energy", (
        "renewable", "solar", "wind", "green hydrogen", "biogas", "biomass",
        "clean energy", "energy storage", "battery storage", "rooftop", "kusum",
        "surya ghar", "ireda", "सोलर", "सौर", "नवीकरणीय", "ऊर्जा",
    )),
    ("ev_mobility", (
        "ev", "electric vehicle", "charging station", "e-bike", "e-rickshaw",
        "mobility", "battery swap", "इलेक्ट्रिक वाहन", "ईवी", "चार्जिंग",
    )),
    ("biotech_health", (
        "biotech", "medtech", "healthcare", "medical device", "pharma", "diagnostic",
        "pharmacy", "jan aushadhi", "बायोटेक", "हेल्थटेक",
    )),
    ("agritech", (
        "agritech", "agri tech", "agri-tech", "cold storage", "warehouse",
        "hydroponic", "fisheries", "aquaculture", "horticulture", "dairy", "एग्रीटेक",
    )),
    ("food_processing", (
        "food processing", "food unit", "bakery", "food packaging", "spice", "mill", "फूड प्रोसेसिंग",
    )),
    ("ai_deeptech", (
        "ai", "artificial intelligence", "saas", "software", "deeptech", "deep tech",
        "iot", "robotics", "drone", "it startup", "app", "hardware",
        "सॉफ्टवेयर", "टेक", "एआई", "आईटी", "रोबोटिक्स", "ड्रोन", "डेटा",
    )),
    ("textiles", (
        "textile", "garment", "apparel", "handloom", "weaving", "कपड़ा", "टेक्सटाइल",
    )),
    ("exports", (
        "export", "import export", "overseas", "dgft", "निर्यात",
    )),
    ("manufacturing", (
        "manufacturing", "factory", "plant", "machinery", "industrial", "मैन्युफैक्चरिंग", "फैक्ट्री",
    )),
]

SECTOR_LABELS = {
    "en": {
        "renewable_energy": "Renewable Energy",
        "electricity": "Electricity & Smart Grid",
        "ev_mobility": "EV & Clean Mobility",
        "ai_deeptech": "AI / SaaS / DeepTech",
        "biotech_health": "Biotech & MedTech",
        "agritech": "AgriTech & Cold Chain",
        "food_processing": "Food Processing",
        "manufacturing": "Manufacturing & MSME",
        "textiles": "Textiles & Apparel",
        "exports": "Exports & Trade",
        "general": "General / Cross-Sector",
    },
    "hi": {
        "renewable_energy": "नवीकरणीय ऊर्जा (सोलर/बायो/ग्रीन एनर्जी)",
        "electricity": "बिजली और स्मार्ट ग्रिड",
        "ev_mobility": "ईवी और क्लीन मोबिलिटी",
        "ai_deeptech": "AI / सॉफ्टवेयर / डीप-टेक",
        "biotech_health": "बायोटेक और मेडटेक",
        "agritech": "एग्री-टेक और कोल्ड चेन",
        "food_processing": "फूड प्रोसेसिंग",
        "manufacturing": "मैन्युफैक्चरिंग और MSME",
        "textiles": "टेक्सटाइल और गारमेंट",
        "exports": "निर्यात (एक्सपोर्ट)",
        "general": "सामान्य स्टार्टअप / बिज़नेस",
    },
}

STARTUP_QUESTIONS = {
    "sector": {
        "en": "Which sector is your startup in? (e.g., Renewable Energy / Electricity, EV, Manufacturing, AgriTech, AI/Tech, Biotech, Textiles, or Exports)",
        "hi": "आपका स्टार्टअप किस क्षेत्र (सेक्टर) में है? (जैसे: सोलर / बिजली, EV, मैन्युफैक्चरिंग, एग्री-टेक, AI/टेक, बायोटेक, टेक्सटाइल या एक्सपोर्ट)",
        "mr": "तुमचा स्टार्टअप कोणत्या क्षेत्रात आहे? (उदा. सौर/वीज, EV, उत्पादन, अ‍ॅग्रीटेक, AI/टेक, बायोटेक, निर्यात)",
    },
    "state": {
        "en": "Which state and city will your startup be registered or operating in?",
        "hi": "आपका स्टार्टअप किस राज्य और शहर में रजिस्टर्ड या शुरू हो रहा है?",
        "mr": "तुमचा स्टार्टअप कोणत्या राज्यात आणि शहरात सुरू होत आहे?",
    },
    "entity_type": {
        "en": "What is your business stage or legal entity type? (Idea stage / Proprietorship / Partnership / LLP / Private Limited)",
        "hi": "आपकी कंपनी किस स्टेज या रूप में है? (सिर्फ़ आइडिया / प्रोपराइटरशिप / पार्टनरशिप / LLP / प्राइवेट लिमिटेड)",
        "mr": "तुमच्या व्यवसायाची स्थिती काय आहे? (फक्त कल्पना / प्रोप्रायटरशिप / पार्टनरशिप / LLP / प्रायव्हेट लिमिटेड)",
    },
    "registrations": {
        "en": "Do you already have DPIIT Startup recognition or Udyam MSME registration, and how many years old is the entity? (Say 'none, new' or upload your certificate.)",
        "hi": "क्या आपके पास DPIIT मान्यता या उद्यम (Udyam) रजिस्ट्रेशन है, और कंपनी कितने साल पुरानी है? ('नहीं, नई है' बोलें या प्रमाणपत्र अपलोड करें)",
        "mr": "तुमच्याकडे DPIIT किंवा उद्यम (Udyam) नोंदणी आहे का, आणि कंपनी किती वर्षे जुनी आहे?",
    },
    "annual_turnover": {
        "en": "What is your annual turnover or expected yearly revenue? (e.g., 0 / pre-revenue, 5 lakh, 12 lakh, 35 lakh, or 1 crore)",
        "hi": "आपका सालाना टर्नओवर या अनुमानित आय कितनी है? (जैसे: अभी शुरू / 0, 5 लाख, 12 लाख, 35 लाख, या 1 करोड़)",
        "mr": "तुमची वार्षिक उलाढाल किंवा अपेक्षित उत्पन्न किती आहे? (उदा. 0, 5 लाख, 12 लाख, 35 लाख, 1 कोटी)",
    },
    "founder_profile": {
        "en": "Last clarity check: founder's age, gender (women founders get extra Stand-Up India & 35% PMEGP benefits), and category (General/SC/ST/OBC, or say skip).",
        "hi": "आख़िरी सवाल: संस्थापक (Founder) की उम्र, जेंडर (महिलाओं को 35% PMEGP व स्टैंड-अप इंडिया लाभ मिलता है) और श्रेणी (General/SC/ST/OBC, या 'आगे' बोलें)।",
        "mr": "शेवटचा प्रश्न: संस्थापकाचे वय, लिंग आणि प्रवर्ग (General/SC/ST/OBC किंवा 'पुढे' म्हणा).",
    },
}


def _has_keyword(text: str, kw: str) -> bool:
    kw_clean = kw.strip().lower()
    if not kw_clean:
        return False
    low = (text or "").lower()
    if kw_clean.isascii():
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw_clean)}(?![a-z0-9])", low))
    return kw_clean in low


def is_startup_intent(text: str) -> bool:
    if any(_has_keyword(text, kw) for kw in STARTUP_TRIGGER_KEYWORDS):
        return True
    # Only auto-switch on sector keywords when paired with business/idea intent (prevents citizen occupation hijacking)
    low = (text or "").lower()
    if detect_sector(text) is not None and any(_has_keyword(low, hint) for hint in ("idea", "business", "company", "enterprise", "venture", "unit", "plant", "factory", "store", "shop", "आइडिया", "शुरू")):
        return True
    return False


def detect_sector(text: str) -> Optional[str]:
    for sector, kws in SECTOR_KEYWORDS:
        if any(_has_keyword(text, kw) for kw in kws):
            return sector
    return None


def _parse_turnover(text: str) -> Optional[int]:
    low = text.lower()
    if any(w in low for w in ("pre-revenue", "pre revenue", "no revenue", "idea stage", "zero", "अभी शुरू", "शुरुआत", "ज़ीरो", "ज़िरो", "शून्य", "कुछ नहीं", "0")):
        if re.search(r"\b0\b|pre.?revenue|no revenue|zero|अभी शुरू|ज़ीरो|ज़िरो|शून्य|कुछ नहीं", low):
            return 0
    m = re.search(r"(\d+(?:\.\d+)?)\s*(crore|cr|lakh|lac|lakhs|thousand|hazaar|k|करोड़|लाख|हज़ार|हजार)(?:\b|$|\s)", low)
    if m:
        num = float(m.group(1))
        unit = m.group(2)
        if unit in ("crore", "cr", "करोड़"):
            return int(num * 10000000)
        if unit in ("lakh", "lac", "lakhs", "लाख"):
            return int(num * 100000)
        return int(num * 1000)
    m2 = re.search(r"\b(\d{5,10})\b", low.replace(",", ""))
    if m2:
        return int(m2.group(1))
    return None


def _llm_extract_startup(
    text: str,
    profile: Dict[str, Any],
    last_field: Optional[str] = None,
    last_question: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Context-aware Azure AI Foundry extraction for natural startup speech (Hindi/Marathi/Hinglish/English).
    Returns extracted dict on success, or None when LLM is unconfigured / fails (triggers deterministic fallback).
    """
    if not azure_ai.llm_configured():
        return None
    import json

    system_prompt = (
        "You fill a Government of India Startup & Sector Benefits eligibility form from an Indian user's voice transcript "
        "(English, Hindi, Marathi, or Hinglish; may contain speech-recognition typos like 'mail' for 'male', filler words, or self-corrections).\n"
        "Return ONLY valid JSON with only the keys mentioned or clearly implied in USER_SAID (omit or null anything not stated):\n"
        "{\n"
        '  "sector": "renewable_energy"|"electricity"|"ev_mobility"|"ai_deeptech"|"biotech_health"|"agritech"|"food_processing"|"manufacturing"|"textiles"|"exports"|"general"|null,\n'
        '  "state": string|null (official English Indian state name, infer from city if unambiguous e.g. Jaipur->Rajasthan),\n'
        '  "district": string|null (city/district name only, never include filler words like "I live in"),\n'
        '  "entity_type": "idea"|"proprietorship"|"partnership"|"llp"|"pvt_ltd"|"section8"|null,\n'
        '  "years_in_operation": number|null,\n'
        '  "annual_turnover": integer|null (INR per year; 0 for pre-revenue/idea/zero),\n'
        '  "dpiit_registered": boolean|null,\n'
        '  "udyam_registered": boolean|null,\n'
        '  "is_exporter": boolean|null,\n'
        '  "founder_name": string|null,\n'
        '  "founder_age": integer|null,\n'
        '  "founder_gender": "male"|"female"|null,\n'
        '  "founder_category": "SC"|"ST"|"OBC"|"GENERAL"|null\n'
        "}\n"
        "Rules:\n"
        "- Use CURRENT_QUESTION to interpret short replies (e.g., 'no'/'none'/'सिर्फ़ आइडिया' to entity_type -> 'idea'; '0'/'nothing' to annual_turnover -> 0; 'no'/'none' to registrations -> dpiit_registered=false, udyam_registered=false, years_in_operation=0).\n"
        "- Interpret Indian numbers ('5 lakh'=500000, '12 lakh'=1200000, '1 crore'=10000000) and speech typos sensibly in context."
    )
    current = {
        "location": profile.get("location") or {},
        "startup": profile.get("startup") or {},
    }
    user_prompt = (
        f"CURRENT_FORM: {json.dumps(current, ensure_ascii=False)}\n"
        f"CURRENT_QUESTION (field: {last_field or 'initial'}): {last_question or ''}\n"
        f"USER_SAID: {text}"
    )
    try:
        raw = azure_ai.chat(user_prompt, system_prompt=system_prompt, max_tokens=500, temperature=0.0, json_mode=True)
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception as exc:
        logger.warning("Startup LLM extraction failed, falling back to rules: %s", exc)
        return None


def extract_startup_fields(
    user_message: str,
    profile: Dict[str, Any],
    intake_agent: Any,
    last_field: Optional[str] = None,
    last_question: Optional[str] = None,
    raw_message: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Extract startup & location details:
    - Uses Azure Foundry LLM first when configured (skipping regexes when it succeeds).
    - Falls back to deterministic parser when running keyless or if LLM errors.
    """
    p = dict(profile or {})
    p["track"] = "startup"
    st = dict(p.get("startup") or {})
    loc = dict(p.get("location") or {})
    existing_members = p.get("family_members") or []
    existing_self = next((m for m in existing_members if m.get("relationship") == "self"), {})
    if existing_self.get("name") and existing_self.get("name") != "Founder" and not st.get("founder_name"):
        st["founder_name"] = existing_self["name"]
    if existing_self.get("age") and not st.get("founder_age"):
        st["founder_age"] = existing_self["age"]
    if existing_self.get("gender") and not st.get("founder_gender"):
        st["founder_gender"] = existing_self["gender"]

    llm_data = _llm_extract_startup(raw_message or user_message, p, last_field=last_field, last_question=last_question)
    if llm_data is not None:
        if llm_data.get("state"):
            loc["state"] = intake_agent._normalize_state(str(llm_data["state"]))
        if llm_data.get("district"):
            loc["district"] = str(llm_data["district"]).strip().title()
        loc.setdefault("is_rural", False)
        loc.setdefault("rural_urban", "urban")
        for k in (
            "sector", "entity_type", "years_in_operation", "annual_turnover",
            "dpiit_registered", "udyam_registered", "is_exporter",
            "founder_name", "founder_age", "founder_gender", "founder_category",
        ):
            if llm_data.get(k) is not None:
                st[k] = llm_data[k]
        if st.get("entity_type") == "idea":
            st.setdefault("dpiit_registered", False)
            st.setdefault("udyam_registered", False)
            st.setdefault("years_in_operation", 0)
        st.setdefault("is_exporter", st.get("sector") == "exports")
        p["location"] = loc
        p["startup"] = st
        p["family_members"] = [{
            "relationship": "self",
            "name": st.get("founder_name") or existing_self.get("name") or "Founder",
            "age": st.get("founder_age") or existing_self.get("age"),
            "gender": st.get("founder_gender") or existing_self.get("gender"),
            "occupation": "self_employed",
            "documents_held": list(st.get("documents_held") or []),
        }]
        return p

    # --- Keyless deterministic fallback below ---
    low = f" {user_message.lower()} "

    # 2. Deterministic location extraction
    loc_data = intake_agent._extract_location(user_message, p, "en")
    if loc_data.get("state") and not loc.get("state"):
        loc["state"] = loc_data["state"]
    if loc_data.get("district") and not loc.get("district"):
        loc["district"] = loc_data["district"]
    loc.setdefault("is_rural", False)
    loc.setdefault("rural_urban", "urban")

    # 3. Sector detection
    sec = detect_sector(user_message)
    if sec:
        st["sector"] = sec
    elif last_field == "sector" and not st.get("sector"):
        st["sector"] = "general"

    # 4. Entity type
    if any(w in low for w in ("pvt ltd", "private limited", "pvt. ltd", "प्राइवेट लिमिटेड", "प्रा. लि.")):
        st["entity_type"] = "pvt_ltd"
    elif any(w in low for w in ("llp", "limited liability", "एलएलपी")):
        st["entity_type"] = "llp"
    elif any(w in low for w in ("partnership", "पार्टनरशिप", "साझेदारी")):
        st["entity_type"] = "partnership"
    elif any(w in low for w in ("proprietor", "प्रोपराइटर", "प्रोप्राइटर", "sole")):
        st["entity_type"] = "proprietorship"
    elif any(w in low for w in ("section 8", "sec 8", "ngo", "trust", "society", "nonprofit", "non-profit", "सेक्शन 8", "एनजीओ", "ट्रस्ट", "सोसाइटी")):
        st["entity_type"] = "section8"
    elif any(w in low for w in (
        "idea", "sirf", "just starting", "starting", "plan to start", "new startup",
        "आइडिया", "आईडिया", "आइडया", "सिर्फ", "सिर्फ़", "केवल", "शुरू करना", "शुरुआत", "सोच रहा", "सोच रही", "प्रारंभिक", "अभि",
    )):
        st.setdefault("entity_type", "idea")
    elif last_field == "entity_type" and re.search(r"\b(not registered|unregistered|none|no|nope|nahi|nahin|skip)\b", low):
        st["entity_type"] = "idea"
    elif last_field == "entity_type" and any(w in low for w in ("नहीं", "नाही", "आगे")):
        st["entity_type"] = "idea"

    # Idea stage is pre-registration: auto-fill registration flags so we don't ask entity age/DPIIT
    if st.get("entity_type") == "idea":
        st.setdefault("dpiit_registered", False)
        st.setdefault("udyam_registered", False)
        st.setdefault("years_in_operation", 0)

    # 5. Registrations & years (clause-scoped negation so "Udyam registered, not DPIIT" & "उद्यम नोंदणी आहे डीपीआईआईटी नाही" parse accurately)
    clauses = [c for c in re.split(r"[,.;]+|\b(?:and|but)\b|आहे|है|और|लेकिन", low) if c.strip()]
    def _has_reg(keywords: tuple) -> Optional[bool]:
        matched = [c for c in clauses if any(k in c for k in keywords)]
        if not matched:
            return None
        neg_pat = r"\b(no|not|neither|nor|without|nahi|nahin|never|none)\b|नहीं|नाही|बिना"
        for c in matched:
            if re.search(neg_pat, c):
                return False
        return True

    dpiit_val = _has_reg(("dpiit", "डीपीआईआईटी", "डीपीआइआइटी"))
    if dpiit_val is not None:
        st["dpiit_registered"] = dpiit_val
    udyam_val = _has_reg(("udyam", "msme", "उद्यम"))
    if udyam_val is not None:
        st["udyam_registered"] = udyam_val
    if "both" in low or "दोनों" in low:
        both_neg = bool(re.search(r"\b(neither|no|not|nahi|nahin)\b|नहीं", low))
        st["dpiit_registered"] = not both_neg
        st["udyam_registered"] = not both_neg
    if last_field == "registrations":
        if re.search(r"\b(none|neither|nothing|no|nope|not yet|new|nahi|nahin|skip)\b", low) or any(
            w in low for w in ("नहीं", "नाही", "नई", "नया", "आगे")
        ):
            st.setdefault("dpiit_registered", False)
            st.setdefault("udyam_registered", False)
            st.setdefault("years_in_operation", 0)

    m_yrs = re.search(r"(\d+)\s*(?:years?|yrs?|साल|वर्ष)", low)
    if m_yrs:
        st["years_in_operation"] = int(m_yrs.group(1))
    elif any(w in low for w in ("just starting", "new startup", "new company", "idea stage", "शुरू कर रहा", "शुरू करना")):
        st.setdefault("years_in_operation", 0)

    # 6. Turnover / income
    if last_field == "annual_turnover" or any(w in low for w in ("turnover", "revenue", "lakh", "crore", "लाख", "करोड़", "income", "कमाई")):
        amt = _parse_turnover(user_message)
        if amt is not None:
            st["annual_turnover"] = amt
    if last_field == "annual_turnover" and st.get("annual_turnover") is None:
        if any(w in low for w in ("skip", "आगे", "don't know", "पता नहीं")):
            st["annual_turnover"] = 0

    # 7. Exporter
    if "export" in low or "निर्यात" in low:
        st["is_exporter"] = True
    else:
        st.setdefault("is_exporter", st.get("sector") == "exports")

    # 8. Founder profile (extract on ANY turn so name/age/gender spoken early are kept!)
    existing_members = p.get("family_members") or []
    existing_self = next((m for m in existing_members if m.get("relationship") == "self"), {})
    if existing_self.get("name") and existing_self.get("name") != "Founder" and not st.get("founder_name"):
        st["founder_name"] = existing_self["name"]
    if existing_self.get("age") and not st.get("founder_age"):
        st["founder_age"] = existing_self["age"]
    if existing_self.get("gender") and not st.get("founder_gender"):
        st["founder_gender"] = existing_self["gender"]

    m_name = re.search(
        r"(?:my name is|name is|i am|i'm|मेरा नाम)\s+([A-Za-z\u0900-\u097F]{2,25})(?:\s|,|$)",
        user_message,
        re.I,
    )
    if m_name:
        cand_name = m_name.group(1).strip()
        if cand_name.lower() not in {"starting", "male", "female", "mail", "age", "startup", "from", "living"}:
            st["founder_name"] = cand_name.title() if cand_name.isascii() else cand_name
    elif last_field == "founder_profile":
        m_lead = re.match(r"^\s*([A-Za-z\u0900-\u097F]{2,25})(?=[\s,]|$)", user_message)
        if m_lead:
            cand_name = m_lead.group(1).strip()
            stop = {
                "male", "female", "man", "woman", "boy", "girl", "general", "gen", "obc", "sc", "st",
                "ews", "ebc", "skip", "none", "age", "founder", "पुरुष", "महिला", "औरत", "सामान्य",
                "जनरल", "ओबीसी", "एससी", "एसटी", "आगे", "उम्र",
            }
            if cand_name.lower() not in stop:
                st["founder_name"] = cand_name.title() if cand_name.isascii() else cand_name

    m_age = re.search(r"(?:age(?:\s+is)?|aged|उम्र)\s*(\d{2})\b|\b(\d{2})\s*(?:years?|yrs?|साल)\b", low)
    if not m_age and (last_field == "founder_profile" or re.search(r"\b(male|female|woman|man)\b|पुरुष|महिला", low)):
        m_age = re.search(r"(?:^|[\s,])(\d{2})(?=[\s,]|$)", low)
    if m_age:
        age = int(m_age.group(1) or (m_age.group(2) if m_age.lastindex and m_age.lastindex >= 2 else 0))
        if 18 <= age <= 85:
            st["founder_age"] = age

    # Check female before male
    if re.search(r"\b(female|woman|women|girl|lady)\b|महिला|औरत|स्त्री", low):
        st["founder_gender"] = "female"
    elif re.search(r"\b(male|man|men|boy|gentleman)\b|पुरुष|आदमी", low):
        st["founder_gender"] = "male"

    for token, cat in CASTE_CATEGORY_MAPPING.items():
        if re.search(rf"\b{re.escape(token)}\b", low) if token.isascii() else token in user_message:
            st["founder_category"] = cat
            break

    if last_field == "founder_profile":
        st.setdefault("founder_age", 28)
        st.setdefault("founder_gender", "male")
        st.setdefault("founder_category", "GENERAL")

    p["location"] = loc
    p["startup"] = st
    p["family_members"] = [{
        "relationship": "self",
        "name": st.get("founder_name") or existing_self.get("name") or "Founder",
        "age": st.get("founder_age") or existing_self.get("age"),
        "gender": st.get("founder_gender") or existing_self.get("gender"),
        "occupation": "self_employed",
        "documents_held": list(st.get("documents_held") or []),
    }]
    return p


def next_startup_step(profile: Dict[str, Any], language: str) -> Tuple[IntakeStage, Optional[str], Optional[str]]:
    """Return the next startup clarity question, or IntakeStage.COMPLETE when ready."""
    lang = language if language in ("en", "hi", "mr") else "en"
    st = profile.get("startup") or {}
    loc = profile.get("location") or {}

    if not st.get("sector"):
        return IntakeStage.HOUSEHOLD, "sector", STARTUP_QUESTIONS["sector"][lang]
    if not loc.get("state"):
        return IntakeStage.LOCATION, "state", STARTUP_QUESTIONS["state"][lang]
    if not st.get("entity_type"):
        return IntakeStage.HOUSEHOLD, "entity_type", STARTUP_QUESTIONS["entity_type"][lang]
    if st.get("entity_type") != "idea" and (
        st.get("dpiit_registered") is None or st.get("udyam_registered") is None or st.get("years_in_operation") is None
    ):
        return IntakeStage.HOUSEHOLD, "registrations", _format_registrations_question(st, lang)
    if st.get("annual_turnover") is None:
        return IntakeStage.HOUSEHOLD, "annual_turnover", STARTUP_QUESTIONS["annual_turnover"][lang]
    if (st.get("founder_age") is None or st.get("founder_gender") is None) and not profile.get("_startup_founder_asked"):
        return IntakeStage.HOUSEHOLD, "founder_profile", _format_founder_question(st, lang)

    return IntakeStage.COMPLETE, None, None


def _format_registrations_question(st: Dict[str, Any], lang: str) -> str:
    """Skip asking Udyam/DPIIT/years if already prefilled from OCR or an earlier turn."""
    need_dpiit = st.get("dpiit_registered") is None
    need_udyam = st.get("udyam_registered") is None
    need_years = st.get("years_in_operation") is None
    if need_dpiit and need_udyam and need_years:
        return STARTUP_QUESTIONS["registrations"][lang]
    if need_dpiit and not need_udyam and not need_years:
        return {
            "en": "Do you also have DPIIT Startup recognition? (Say yes or no.)",
            "hi": "क्या आपके पास DPIIT स्टार्टअप मान्यता भी है? (हाँ या नहीं बोलें)",
            "mr": "तुमच्याकडे DPIIT स्टार्टअप मान्यताही आहे का? (हो किंवा नाही म्हणा)",
        }[lang]
    if need_dpiit and not need_udyam and need_years:
        return {
            "en": "Do you also have DPIIT Startup recognition, and how many years old is the company?",
            "hi": "क्या आपके पास DPIIT मान्यता भी है, और कंपनी कितने साल पुरानी है?",
            "mr": "तुमच्याकडे DPIIT मान्यता आहे का, आणि कंपनी किती वर्षे जुनी आहे?",
        }[lang]
    if need_years and not need_dpiit and not need_udyam:
        return {
            "en": "How many years has your company been operating?",
            "hi": "आपकी कंपनी कितने साल से चल रही है?",
            "mr": "तुमची कंपनी किती वर्षांपासून सुरू आहे?",
        }[lang]
    return STARTUP_QUESTIONS["registrations"][lang]


def _format_founder_question(st: Dict[str, Any], lang: str) -> str:
    """Ask only for founder fields that have not already been captured earlier in the chat."""
    need_age = st.get("founder_age") is None
    need_gender = st.get("founder_gender") is None
    if need_age and need_gender:
        return STARTUP_QUESTIONS["founder_profile"][lang]
    if need_gender:
        return {
            "en": "Last clarity check: founder's gender (women founders get extra Stand-Up India & 35% PMEGP benefits), and category (General/SC/ST/OBC, or say skip).",
            "hi": "आख़िरी सवाल: संस्थापक (Founder) का जेंडर (महिलाओं को 35% PMEGP व स्टैंड-अप इंडिया लाभ मिलता है) और श्रेणी (General/SC/ST/OBC, या 'आगे' बोलें)।",
            "mr": "शेवटचा प्रश्न: संस्थापकाचे लिंग आणि प्रवर्ग (General/SC/ST/OBC किंवा 'पुढे' म्हणा).",
        }[lang]
    if need_age:
        return {
            "en": "Last clarity check: founder's age, and category (General/SC/ST/OBC, or say skip).",
            "hi": "आख़िरी सवाल: संस्थापक (Founder) की उम्र और श्रेणी (General/SC/ST/OBC, या 'आगे' बोलें)।",
            "mr": "शेवटचा प्रश्न: संस्थापकाचे वय आणि प्रवर्ग (General/SC/ST/OBC किंवा 'पुढे' म्हणा).",
        }[lang]
    return STARTUP_QUESTIONS["founder_profile"][lang]
