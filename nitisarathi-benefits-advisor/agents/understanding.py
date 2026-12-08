"""
Spoken-answer understanding with an Azure AI Foundry chat model.

People speak in whole sentences: several family members at once, numbers in
words, Hinglish, corrections ("no, she is 12"). The rule parser in intake.py
handles one field at a time; this module turns any utterance into a
structured update of the family profile. The *rules* still decide what to
ask next and who is eligible; the LLM only fills the form.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from utils import azure_ai

logger = logging.getLogger(__name__)

OCCUPATIONS = ["farmer", "agricultural_laborer", "laborer", "street_vendor", "artisan", "domestic_worker",
               "sharecropper", "tenant_farmer", "ex_serviceman", "safai_karamchari", "health_worker",
               "artist", "sportsperson", "journalist", "fisherman", "tea_garden_worker", "teacher", "faculty",
               "self_employed", "employed", "student", "homemaker", "unemployed", "retired", "other"]
EDUCATION = ["elementary", "secondary", "higher_secondary", "graduate", "postgraduate"]
HOUSEHOLD_FIELDS = ["total_annual_income", "land_acres", "ration_card_type", "housing_type",
                    "caste_category", "has_bank_account"]

SYSTEM_PROMPT = f"""You fill a government-scheme family application form from what an Indian user SAID (speech
transcript; Hindi, English or Hinglish; may contain recognition errors and filler words).

Return ONLY JSON with this shape (omit or null anything not said; never guess):
{{
  "location": {{"state": str|null, "district": str|null, "village": str|null, "is_rural": bool|null,
               "state_hi": str|null, "district_hi": str|null, "village_hi": str|null}},
  "members": [{{
     "ref": "new" | "<id of an existing member in CURRENT FORM, e.g. m0, m2>",
     "name": str|null, "age": int|null, "gender": "male"|"female"|null,
     "relationship": "self"|"spouse"|"child"|"parent"|"sibling"|"grandparent"|"grandchild"|"in_law"|"other"|null,
     "occupation": one of {OCCUPATIONS} | null,
     "education": one of {EDUCATION} | null,
     "is_pregnant": bool|null, "is_widow": bool|null,
     "disability": bool|null, "disability_percentage": int|null
  }}],
  "household": {{
     "total_annual_income": int (rupees per year)|null, "land_acres": number|null,
     "ration_card_type": "BPL"|"APL"|"Antyodaya"|"None"|null,
     "housing_type": "kutcha"|"semi_pucca"|"pucca"|"homeless"|null,
     "caste_category": "SC"|"ST"|"OBC"|"GENERAL"|"UNKNOWN"|null,
     "has_bank_account": bool|null
  }},
  "no_more_members": bool,
  "no_special_situations": bool,
  "ack": str
}}

Rules:
- Always set gender when a word implies it (wife/mother/daughter/sister/पत्नी/माँ/बेटी = female;
  husband/father/son/brother = male).
- "self" is the speaker (head of family). Relationships are relative to the speaker
  (wife/husband/पत्नी/पति -> spouse; son/daughter/बेटा/बेटी -> child; mother/father/माँ/पिता -> parent;
  brother/sister/भाई/बहन -> sibling; grandfather/grandmother/dada/dadi/nana/nani/दादा/दादी/नाना/नानी -> grandparent;
  grandson/granddaughter/pota/poti/पोता/पोती/नाती -> grandchild; daughter-in-law/son-in-law/bahu/बहू/दामाद -> in_law).
- Location: "district" is the official district. If the user names a town, tehsil or village (e.g. "केकड़ी",
  "सरवाड़"), put it in "village" and fill the district and state you KNOW it belongs to (Kekri / Sarwar ->
  Ajmer district, Rajasthan). Only infer when you are confident; otherwise leave them null.
- Convert numbers in words to digits ("पैंतालीस"=45, "dhai lakh"=250000, "1.5 lakh"=150000). Monthly income x12.
- Always set location.is_rural=true when user mentions village/rural/gaon/gramin/गाँव/ग्रामीण/देहात,
  and location.is_rural=false when user mentions city/urban/shehar/town/शहर/नगर.
- Zero/no income phrases ("koi regular income nahi", "koi aamdani nahi", "no regular income", "कोई आय नहीं")
  -> household.total_annual_income=0. Widow/spouse death phrases ("pati ki death", "husband died", "विधवा")
  -> is_widow=true and gender="female" on the speaker.
- Studying / "पढ़ती है" / class N -> occupation "student" and education by class (1-8 elementary,
  9-10 secondary, 11-12 higher_secondary, college graduate). Wife at home -> homemaker. Daily wage/mazdoor -> laborer.
- Use the CURRENT QUESTION to interpret short answers. no_more_members=true ONLY when the user clearly says nobody
  else / that's all / "बस" / "और कोई नहीं" (never because a person was described);
  "no" to land -> land_acres 0; "no" to bank account -> has_bank_account false; "none"/"कोई नहीं" to the
  special-situations question -> no_special_situations=true; "no card" -> ration_card_type "None";
  "don't want to say"/"skip" for caste -> "UNKNOWN".
- "members" lists ONLY people mentioned in THIS utterance. Never repeat people already in the form unless
  this utterance changes them. A correction ("नहीं, उम्र 47 है", "she is 12 not 14") updates the existing
  member via ref = their id from CURRENT FORM (m0 is the speaker). "my wife is pregnant" -> ref of the
  spouse with is_pregnant=true.
- Speech-recognition errors: interpret sensibly in context. While listing family: "sun" = son, "doctor" = daughter,
  "dotter" = daughter. Ration cards: "anchayodhya"/"antyodhya"/"अंतोदय" = Antyodaya, "B P L" = BPL.
  Never create a member from filler words or questions ("how's wife?").
- Hindi category words: अनुसूचित जाति/दलित = SC; अनुसूचित जनजाति/आदिवासी = ST; अन्य पिछड़ा वर्ग/पिछड़ी जाति/ओबीसी = OBC;
  सामान्य/जनरल = GENERAL; "नहीं बताना" = UNKNOWN. Ration: बीपीएल/गरीबी रेखा से नीचे/लाल कार्ड = BPL; एपीएल/सामान्य कार्ड = APL;
  अंत्योदय/पीला कार्ड = Antyodaya.
- If the words are not a sensible answer to ANY field of the form (e.g. "naked" when asked about land), do NOT guess:
  return no members, an empty household and ack "". A clear answer to a different field (e.g. a ration card type
  while asked about land) is still recorded.
- Location names: "state"/"district"/"village" in English (official spelling); "state_hi"/"district_hi"/"village_hi"
  the same places in Devanagari (e.g. "Alwar" -> "अलवर", "Rajasthan" -> "राजस्थान").
- NAMES FOR PEOPLE ALREADY IN THE FORM: if the user says only names (no age, no relationship), e.g. "अभिषेक और पृथ्वी"
  or "बेटे का नाम अभिषेक", and CURRENT FORM has members without a name, those names belong to them: use their ids as
  ref (match by relationship/gender when said, otherwise in the order the unnamed members appear). NEVER add a new
  person for a bare name while an unnamed member exists. Also set gender when the name clearly implies it.
  When everyone in the form already has a name, a bare name answering "anyone else?" IS a new person:
  {{"ref": "new", "name": "<name>"}} (relationship null) - we will ask how they are related.
- Relationship words are not names: "dadi is 70" -> relationship grandparent, gender female, name null.
- "ack": ONE short confirmation of what you understood FROM THIS UTTERANCE ONLY, in {{language_name}}, max 15 words,
  for reading aloud, no emojis (e.g. "ठीक है, रमेश, 45 साल, मजदूर।"). Empty string if nothing was understood."""

LANGUAGE_NAMES = {"hi": "Hindi (Devanagari script)", "en": "English", "mr": "Marathi (Devanagari script)"}


# Relationship words the model sometimes uses as a ref instead of an id
RELATION_WORDS = {"wife": "spouse", "husband": "spouse", "spouse": "spouse", "son": "child", "daughter": "child",
                  "child": "child", "mother": "parent", "father": "parent", "parent": "parent",
                  "grandfather": "grandparent", "grandmother": "grandparent", "grandparent": "grandparent",
                  "grandson": "grandchild", "granddaughter": "grandchild", "grandchild": "grandchild",
                  "brother": "sibling", "sister": "sibling", "sibling": "sibling"}


NOT_NAMES = {"dada", "dadi", "nana", "nani", "dadaji", "dadiji", "maa", "papa", "wife", "husband", "son", "daughter",
             "mother", "father", "grandfather", "grandmother", "bahu", "beta", "beti", "दादा", "दादी", "नाना", "नानी",
             "माँ", "पापा", "पत्नी", "पति", "बेटा", "बेटी", "बहू"}


def available() -> bool:
    return azure_ai.llm_configured()


def understand(utterance: str, profile: Dict[str, Any], current_question: str, pending_field: str,
               language: str) -> Optional[Dict[str, Any]]:
    """Ask the AI model to turn one utterance into a profile update. None on failure."""
    visible_profile = {
        "location": profile.get("location", {}),
        "members": [
            {"id": f"m{i}", **{k: v for k, v in m.items() if not k.startswith("_") and v not in (None, "")}}
            for i, m in enumerate(profile.get("family_members", []))
        ],
        "household": {k: v for k, v in (profile.get("household") or {}).items() if k in HOUSEHOLD_FIELDS},
    }
    prompt = (
        f"CURRENT FORM: {json.dumps(visible_profile, ensure_ascii=False)}\n"
        f"CURRENT QUESTION (field: {pending_field}): {current_question}\n"
        f"USER SAID: {utterance}"
    )
    system = SYSTEM_PROMPT.replace("{language_name}", LANGUAGE_NAMES.get(language, "English"))
    try:
        raw = azure_ai.chat(prompt, system_prompt=system, max_tokens=700, temperature=0.0, json_mode=True)
        return json.loads(raw)
    except Exception as e:
        logger.warning("Understanding failed, using rule parser: %s", e)
        return None


def _clean(value: Any) -> Any:
    return None if value in ("", "null", "unknown") else value


def _find_member(members: List[Dict[str, Any]], ref: str, incoming: Dict[str, Any],
                 added_now: List[int]) -> Optional[Dict[str, Any]]:
    """
    Which existing member an update refers to: by id, as the speaker, by name, or by relationship.
    People added earlier in the same utterance are never matched (two children aged 14 are two people).
    """
    if re.fullmatch(r"m\d+", ref) and int(ref[1:]) < len(members):
        target = members[int(ref[1:])]
        new_rel = incoming.get("relationship")
        if not new_rel or new_rel == target.get("relationship") or target.get("relationship") in (None, "other"):
            return target
        # Wrong id (e.g. "wife 38" pointed at the speaker): treat as someone else
        ref = "new"
    if ref == "self" or incoming.get("relationship") == "self":
        incoming["relationship"] = "self"
        return next((m for m in members if m.get("relationship") == "self"), None)
    name = (incoming.get("name") or (ref if ref not in ("new", *RELATION_WORDS) else "") or "").lower()
    if name:
        found = next((m for m in members if (m.get("name") or "").lower() == name), None)
        if found or incoming.get("name"):
            return found
    if incoming.get("relationship"):
        # Unnamed person ("wife 38"): match an existing member with the same relationship
        # (and age, when both are known) instead of adding a duplicate
        same = [m for i, m in enumerate(members)
                if m.get("relationship") == incoming["relationship"] and i not in added_now
                and not (incoming.get("gender") and m.get("gender") and incoming["gender"] != m["gender"])]
        if incoming.get("age") and incoming["relationship"] != "spouse":
            same = [m for m in same if not m.get("age") or m.get("age") == incoming["age"]]
        if len(same) == 1 or (same and incoming["relationship"] == "spouse"):
            return same[0]
    return None


def _unnamed_member(members: List[Dict[str, Any]], incoming: Dict[str, Any],
                    added_now: List[int]) -> Optional[Dict[str, Any]]:
    """The first family member (not the speaker) still without a name; gender must not contradict."""
    for i, m in enumerate(members):
        if m.get("name") or m.get("relationship") == "self" or i in added_now:
            continue
        if incoming.get("gender") and m.get("gender") and incoming["gender"] != m["gender"]:
            continue
        return m
    return None


RELATION_LABELS = {
    "hi": {"self": "आप", "spouse": {"male": "पति", "female": "पत्नी", None: "पति/पत्नी"},
           "child": {"male": "बेटा", "female": "बेटी", None: "संतान"},
           "parent": {"male": "पिता", "female": "माँ", None: "माता/पिता"},
           "sibling": {"male": "भाई", "female": "बहन", None: "भाई/बहन"},
           "grandparent": {"male": "दादा/नाना", "female": "दादी/नानी", None: "दादा-दादी"},
           "grandchild": {"male": "पोता", "female": "पोती", None: "पोता/पोती"},
           "in_law": {"male": "दामाद", "female": "बहू", None: "बहू/दामाद"}, "other": "सदस्य"},
    "en": {"self": "you", "spouse": {"male": "husband", "female": "wife", None: "spouse"},
           "child": {"male": "son", "female": "daughter", None: "child"},
           "parent": {"male": "father", "female": "mother", None: "parent"},
           "sibling": {"male": "brother", "female": "sister", None: "sibling"},
           "grandparent": {"male": "grandfather", "female": "grandmother", None: "grandparent"},
           "grandchild": {"male": "grandson", "female": "granddaughter", None: "grandchild"},
           "in_law": {"male": "son-in-law", "female": "daughter-in-law", None: "in-law"}, "other": "member"},
}


def relation_label(member: Dict[str, Any], language: str) -> str:
    """'बेटा (14 साल)' / 'son (14)': how to point at a person who has no name yet."""
    labels = RELATION_LABELS.get(language, RELATION_LABELS["en"])
    entry = labels.get(member.get("relationship") or "other", labels["other"])
    word = entry.get(member.get("gender"), entry[None]) if isinstance(entry, dict) else entry
    if member.get("age"):
        word += f" ({member['age']} साल)" if language == "hi" else f" ({member['age']})"
    return word


def merge(profile: Dict[str, Any], update: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Apply an understanding update to the profile. Returns (profile, list of changed field names)."""
    changed: List[str] = []

    location = profile.setdefault("location", {})
    for key in ("state", "district", "village", "is_rural", "state_hi", "district_hi", "village_hi"):
        value = _clean((update.get("location") or {}).get(key))
        if value is not None and location.get(key) != value:
            location[key] = value.strip().title() if isinstance(value, str) and not key.endswith("_hi") else value
            changed.append(f"location.{key}")

    members = profile.setdefault("family_members", [])
    added_now: List[int] = []
    for incoming in update.get("members") or []:
        incoming = {k: _clean(v) for k, v in incoming.items()}
        if isinstance(incoming.get("name"), str) and incoming["name"].strip().lower() in NOT_NAMES:
            incoming["name"] = None  # "dadi", "wife" are relations, not names
        ref = str(incoming.pop("ref", None) or "new").strip().lower()
        incoming.pop("id", None)
        if ref in RELATION_WORDS and not incoming.get("relationship"):
            incoming["relationship"] = RELATION_WORDS[ref]
        target = _find_member(members, ref, incoming, added_now)
        bare_name = incoming.get("name") and not incoming.get("age") and incoming.get("relationship") in (None, "other")
        if target is None and bare_name:
            target = _unnamed_member(members, incoming, added_now)
            if target is not None:
                incoming.pop("relationship", None)
        if target is not None and incoming.get("name") and not target.get("name"):
            profile.setdefault("_named_now", []).append(members.index(target))
        if target is None:
            if not (incoming.get("name") or incoming.get("age") or incoming.get("relationship")):
                continue  # nothing real to add
            if not members:
                incoming["relationship"] = "self"
            target = {"relationship": incoming.get("relationship") or "other"}
            members.append(target)
            added_now.append(len(members) - 1)
            changed.append("member.added")
        for key, value in incoming.items():
            if value is not None and target.get(key) != value:
                target[key] = value
                changed.append(f"member.{key}")
        if target.get("occupation") == "student":
            target["is_student"] = True
        if (target.get("is_widow") or target.get("is_pregnant")) and target.get("gender") != "female":
            target["gender"] = "female"
            changed.append("member.gender")
        if target.get("disability"):
            target["is_disabled"] = True

    household = profile.setdefault("household", {})
    for key in HOUSEHOLD_FIELDS:
        value = (update.get("household") or {}).get(key)
        if value is not None and household.get(key) != value:
            household[key] = value
            changed.append(f"household.{key}")
    if household.get("land_acres") is not None:
        household.setdefault("assets", {})["land_acres"] = household["land_acres"]
    if household.get("housing_type"):
        household.setdefault("assets", {})["housing_type"] = household["housing_type"]

    if update.get("no_more_members"):
        profile["_members_done"] = True
        changed.append("members.done")
    if update.get("no_special_situations"):
        household["special_situations"] = household.get("special_situations") or []
        changed.append("household.special_situations")

    profile["family_members"] = members
    return profile, changed
