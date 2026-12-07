"""
"Why you qualify", in plain words (English / Hindi).

Built from the scheme's own hard rules and the family's actual answers, so
every reason is a fact the family told us ("Your house is kutcha", "शालिनी
गर्भवती हैं") next to the scheme's condition. No LLM: instant and exact.
"""
from typing import Any, Dict, List, Optional

OCCUPATION = {
    "en": {"farmer": "a farmer", "agricultural_laborer": "a farm labourer", "laborer": "a labourer",
           "street_vendor": "a street vendor", "artisan": "an artisan", "domestic_worker": "a domestic worker",
           "ex_serviceman": "an ex-serviceman", "safai_karamchari": "a safai karamchari (sanitation worker)",
           "health_worker": "a frontline health worker", "artist": "an artist", "sportsperson": "a sportsperson",
           "journalist": "a journalist", "fisherman": "a fisherman", "tea_garden_worker": "a tea-garden tribe/worker",
           "teacher": "a teacher", "faculty": "academic faculty",
           "self_employed": "self-employed", "employed": "employed", "student": "a student",
           "homemaker": "a homemaker", "unemployed": "unemployed", "retired": "retired",
           "tenant_farmer": "a tenant farmer", "sharecropper": "a sharecropper"},
    "hi": {"farmer": "किसान", "agricultural_laborer": "खेत मज़दूर", "laborer": "मज़दूर", "street_vendor": "रेहड़ी-पटरी वाले",
           "artisan": "कारीगर", "domestic_worker": "घरेलू कामगार",
           "ex_serviceman": "भूतपूर्व सैनिक", "safai_karamchari": "सफाई कर्मचारी",
           "health_worker": "स्वास्थ्य कर्मी", "artist": "कलाकार", "sportsperson": "खिलाड़ी",
           "journalist": "पत्रकार", "fisherman": "मछुआरा", "tea_garden_worker": "चाय बागान जनजाति/श्रमिक",
           "teacher": "शिक्षक", "faculty": "प्रोफेसर / संकाय सदस्य",
           "self_employed": "अपना काम करते", "employed": "नौकरी करते", "student": "विद्यार्थी",
           "homemaker": "गृहिणी", "unemployed": "बेरोज़गार", "retired": "सेवानिवृत्त",
           "tenant_farmer": "बटाईदार किसान", "sharecropper": "बटाईदार किसान"},
}
CASTE = {"en": {"SC": "Scheduled Caste (SC)", "ST": "Scheduled Tribe (ST)", "OBC": "Other Backward Class (OBC)",
                "EBC": "EBC", "DNT": "DNT", "GENERAL": "General"},
         "hi": {"SC": "अनुसूचित जाति", "ST": "अनुसूचित जनजाति", "OBC": "अन्य पिछड़ा वर्ग", "EBC": "अति पिछड़ा वर्ग",
                "DNT": "विमुक्त जनजाति", "GENERAL": "सामान्य वर्ग"}}
RATION = {"en": {"BPL": "a BPL ration card", "Antyodaya": "an Antyodaya ration card", "APL": "an APL ration card"},
          "hi": {"BPL": "बीपीएल (गरीबी रेखा से नीचे) राशन कार्ड", "Antyodaya": "अंत्योदय राशन कार्ड", "APL": "एपीएल राशन कार्ड"}}
HOUSE = {"en": {"kutcha": "kutcha", "homeless": "not a house of your own", "semi_pucca": "semi-pucca", "pucca": "pucca"},
         "hi": {"kutcha": "कच्चा", "homeless": "अपना नहीं", "semi_pucca": "अर्ध-पक्का", "pucca": "पक्का"}}
EDUCATION = {"en": {"elementary": "class 1–8", "secondary": "class 9–10", "higher_secondary": "class 11–12",
                    "graduate": "college", "postgraduate": "post-graduation"},
             "hi": {"elementary": "कक्षा 1–8", "secondary": "कक्षा 9–10", "higher_secondary": "कक्षा 11–12",
                    "graduate": "कॉलेज", "postgraduate": "स्नातकोत्तर"}}


def _rupees(value: Any) -> str:
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return str(value)
    s = str(n)
    if len(s) > 3:  # Indian grouping: 1,68,400
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return f"₹{s}"


def _num(value: Any) -> str:
    try:
        f = float(value)
        return str(int(f)) if f == int(f) else str(f)
    except (TypeError, ValueError):
        return str(value)


def _get(data: Dict[str, Any], path: str) -> Any:
    for part in path.split("."):
        if not isinstance(data, dict):
            return None
        data = data.get(part)
    return data


def _household_reason(rule: Dict[str, Any], profile: Dict[str, Any], lang: str) -> Optional[str]:
    field, op, value = rule.get("field", ""), rule.get("operator"), rule.get("value")
    hh = profile.get("household") or {}
    loc = profile.get("location") or {}
    hi = lang == "hi"
    if field == "household.total_annual_income":
        income = hh.get("total_annual_income")
        if hi:
            return f"परिवार की सालाना आय {_rupees(income)} है, जो योजना की सीमा {_rupees(value)} से कम है"
        return f"Your family's yearly income ({_rupees(income)}) is within the limit of {_rupees(value)}"
    if field.endswith("land_acres"):
        acres = _get(hh, "assets.land_acres") if _get(hh, "assets.land_acres") is not None else hh.get("land_acres")
        if op == ">" and not value:
            return f"आपके पास खेती की ज़मीन है ({_num(acres)} एकड़)" if hi else f"You own farm land ({_num(acres)} acres)"
        return (f"आपकी ज़मीन ({_num(acres)} एकड़) {_num(value)} एकड़ या उससे कम है" if hi
                else f"Your land ({_num(acres)} acres) is within {_num(value)} acres")
    if field.endswith("housing_type"):
        house = _get(hh, "assets.housing_type") or hh.get("housing_type")
        if house == "homeless":
            return "आपके पास अपना घर नहीं है" if hi else "You don't have a house of your own"
        return f"आपका घर {HOUSE['hi'].get(house, house)} है" if hi else f"Your house is {HOUSE['en'].get(house, house)}"
    if field.endswith("owns_house"):
        return "आपके पास पक्का मकान नहीं है" if hi else "You don't own a pucca house"
    if field == "household.caste_category":
        caste = hh.get("caste_category")
        return f"आप {CASTE['hi'].get(caste, caste)} से हैं" if hi else f"You belong to {CASTE['en'].get(caste, caste)}"
    if field == "household.ration_card_type":
        card = hh.get("ration_card_type")
        return f"आपके पास {RATION['hi'].get(card, card)} है" if hi else f"You have {RATION['en'].get(card, card)}"
    if field == "household.has_bank_account":
        return ("आपका अभी बैंक खाता नहीं है, यह योजना खाता खुलवाती है" if hi
                else "You don't have a bank account yet; this scheme opens one")
    if field == "household.lpg_connection":
        return "घर में अभी गैस कनेक्शन नहीं है" if hi else "Your home has no LPG connection yet"
    if field == "location.rural_urban":
        rural = loc.get("is_rural")
        if rural is None:
            rural = loc.get("rural_urban") == "rural"
        if hi:
            return "आप गाँव में रहते हैं" if rural else "आप शहर में रहते हैं"
        return "You live in a village" if rural else "You live in a town or city"
    if field.startswith("startup."):
        st = profile.get("startup") or {}
        if field == "startup.sector":
            sec = str(st.get("sector") or "").replace("_", " ").title()
            return f"आपका स्टार्टअप क्षेत्र ({sec}) इस योजना के अंतर्गत आता है" if hi else f"Your startup sector ({sec}) is covered by this scheme"
        if field == "startup.entity_type":
            ent = str(st.get("entity_type") or "").replace("_", " ").upper()
            return f"आपकी कंपनी का प्रकार ({ent}) पात्र है" if hi else f"Your entity type ({ent}) is eligible"
        if field == "startup.dpiit_registered":
            return "आपका स्टार्टअप DPIIT मान्यता प्राप्त है" if hi else "Your startup is DPIIT-recognized"
        if field == "startup.udyam_registered":
            return "आपका उद्यम (Udyam MSME) पंजीकृत है" if hi else "Your enterprise has Udyam MSME registration"
        if field == "startup.annual_turnover":
            turn = st.get("annual_turnover")
            return f"आपका वार्षिक टर्नओवर ({_rupees(turn)}) योजना की सीमा में है" if hi else f"Your annual turnover ({_rupees(turn)}) meets the limit"
        if field == "startup.years_in_operation":
            yrs = st.get("years_in_operation")
            return f"कंपनी की आयु ({_num(yrs)} वर्ष) शर्तों के अनुरूप है" if hi else f"Company age ({_num(yrs)} yrs) meets the requirement"
        if field == "startup.is_exporter":
            return "आप निर्यात व्यवसाय से जुड़े हैं" if hi else "Your startup is engaged in exports"
    return None


def _who(member: Dict[str, Any], lang: str) -> str:
    from agents.understanding import relation_label

    if member.get("relationship") == "self":
        return "आप" if lang == "hi" else "You"
    return member.get("name") or relation_label({**member, "age": None}, lang)


def _member_reasons(rules: List[Dict[str, Any]], member: Dict[str, Any], lang: str) -> List[str]:
    """One line per person: 'शालिनी महिला हैं, गर्भवती हैं, उम्र 38 साल (योजना: 19 साल से ज़्यादा)'."""
    hi = lang == "hi"
    you = member.get("relationship") == "self"
    parts: List[str] = []
    lo = hi_ = None
    for rule in rules:
        field, op, value = rule.get("field", ""), rule.get("operator"), rule.get("value")
        if field == "member.age":
            if op in (">=", ">"):
                lo = value
            elif op in ("<=", "<"):
                hi_ = value
        elif field == "member.gender" and value == "female":
            parts.append("महिला हैं" if hi else ("are a woman" if you else "is a woman"))
        elif field == "member.is_pregnant":
            parts.append("गर्भवती हैं" if hi else ("are pregnant" if you else "is pregnant"))
        elif field == "member.is_widow":
            parts.append("विधवा हैं" if hi else ("are a widow" if you else "is a widow"))
        elif field == "member.disability":
            parts.append("दिव्यांग हैं" if hi else ("have a disability" if you else "has a disability"))
        elif field == "member.disability_percentage":
            pct = member.get("disability_percentage")
            parts.append(f"दिव्यांगता {pct}% है" if hi else f"disability is {pct}%")
        elif field == "member.education":
            edu = member.get("education")
            parts.append(f"{EDUCATION['hi'].get(edu, edu)} में पढ़ते हैं" if hi
                         else f"{'study' if you else 'studies'} in {EDUCATION['en'].get(edu, edu)}")
        elif field == "member.occupation":
            occ = member.get("occupation")
            if occ == "student" and any(r.get("field") == "member.education" for r in rules):
                continue
            parts.append(f"{OCCUPATION['hi'].get(occ, occ)} हैं" if hi
                         else f"{'are' if you else 'is'} {OCCUPATION['en'].get(occ, occ)}")
    age_text = None
    if member.get("age") is not None and (lo is not None or hi_ is not None):
        if hi:
            limit = (f"{_num(lo)} से {_num(hi_)} साल" if lo is not None and hi_ is not None
                     else f"{_num(lo)} साल या ज़्यादा" if lo is not None else f"{_num(hi_)} साल तक")
            age_text = f"उम्र {member['age']} साल है (योजना में {limit})"
        else:
            limit = (f"{_num(lo)}–{_num(hi_)} years" if lo is not None and hi_ is not None
                     else f"{_num(lo)}+ years" if lo is not None else f"up to {_num(hi_)} years")
            age_text = f"{'are' if you else 'is'} {member['age']} years old (scheme: {limit})"
    if not parts and not age_text:
        return []
    who = _who(member, lang)
    if hi:
        if parts and age_text:
            poss = "आपकी" if you else "उनकी"
            return [f"{who} {', '.join(parts)}, और {poss} {age_text}"]
        if parts:
            return [f"{who} {', '.join(parts)}"]
        poss = "आपकी" if you else f"{who} की"
        return [f"{poss} {age_text}"]
    items = parts + ([age_text] if age_text else [])
    text = items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
    return [f"{who} {text}"]


def _sub_rule_holds(rule: Dict[str, Any], profile: Dict[str, Any]) -> bool:
    from agents.eligibility_engine import evaluate_rule

    field = rule.get("field", "")
    if field.startswith("member."):
        return any(evaluate_rule(rule, m, "member.").passed for m in profile.get("family_members", []))
    if field.startswith("location."):
        return evaluate_rule(rule, profile.get("location", {}), "location.").passed
    if field.startswith("startup."):
        return evaluate_rule(rule, profile.get("startup", {}), "startup.").passed
    return evaluate_rule(rule, profile.get("household", {}), "household.").passed


def scheme_reasons(scheme: Dict[str, Any], profile: Dict[str, Any], qualifying: List[Any],
                   lang: str = "en") -> List[str]:
    """Plain reasons this family qualifies for a scheme, most specific first."""
    lang = "hi" if lang == "hi" else "en"
    rules = ((scheme.get("eligibility") or {}).get("hard_rules")) or []
    reasons: List[str] = []
    member_rules = []
    for rule in rules:
        if isinstance(rule, dict) and isinstance(rule.get("rules"), list):  # OR group: the part that holds
            for sub in rule["rules"]:
                if isinstance(sub, dict) and _sub_rule_holds(sub, profile):
                    if sub.get("field", "").startswith("member."):
                        member_rules.append(sub)
                    else:
                        text = _household_reason(sub, profile, lang)
                        if text:
                            reasons.append(text)
                    break
            continue
        if not isinstance(rule, dict):
            continue
        if rule.get("field", "").startswith("member."):
            member_rules.append(rule)
        else:
            text = _household_reason(rule, profile, lang)
            if text:
                reasons.append(text)

    members = profile.get("family_members", [])
    people = []
    for q in qualifying or []:
        try:
            people.append(members[int(q)])
        except (ValueError, IndexError, TypeError):
            continue
    if member_rules and people:
        # Show up to two people; the rest are summarised
        for m in people[:2]:
            reasons = _member_reasons(member_rules, m, lang) + reasons
        if len(people) > 2:
            more = len(people) - 2
            reasons.insert(2, f"और {more} सदस्य भी शर्तें पूरी करते हैं" if lang == "hi"
                           else f"{more} more family member(s) also meet the conditions")
    if not reasons:
        reasons.append("आपका परिवार योजना की सभी शर्तें पूरी करता है" if lang == "hi"
                       else "Your family meets all the scheme's conditions")
    return reasons


# ---------- A scheme's conditions in plain words (browse page, "why not") ----------

OCC_PLURAL = {"en": {**OCCUPATION["en"], "self_employed": "self-employed"},
              "hi": {**OCCUPATION["hi"], "self_employed": "स्व-रोज़गार", "street_vendor": "रेहड़ी-पटरी विक्रेता",
                     "employed": "नौकरी"}}


def _join_or(items: List[str], lang: str) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + (" या " if lang == "hi" else " or ") + items[-1]


def condition_text(rule: Dict[str, Any], lang: str = "en") -> Optional[str]:
    """One eligibility rule as a sentence: 'परिवार की सालाना आय ₹2,50,000 से कम होनी चाहिए'."""
    hi = lang == "hi"
    if isinstance(rule, dict) and isinstance(rule.get("rules"), list):
        parts = [condition_text(r, lang) for r in rule["rules"]]
        return _join_or([p for p in parts if p], lang)
    if not isinstance(rule, dict):
        return None
    field, op, value = rule.get("field", ""), rule.get("operator"), rule.get("value")
    values = value if isinstance(value, list) else [value]
    less = op in ("<", "<=")
    if field == "household.total_annual_income":
        return (f"परिवार की सालाना आय {_rupees(value)} {'से कम' if op == '<' else 'तक'} होनी चाहिए" if hi and less
                else f"Family's yearly income {'below' if op == '<' else 'up to'} {_rupees(value)}" if less
                else f"परिवार की सालाना आय कम से कम {_rupees(value)}" if hi else f"Family's yearly income at least {_rupees(value)}")
    if field.endswith("land_acres"):
        if op == ">" and not value:
            return "खेती की ज़मीन होनी चाहिए" if hi else "Must own farm land"
        return f"ज़मीन {_num(value)} एकड़ या उससे कम" if hi else f"Land up to {_num(value)} acres"
    if field.endswith("housing_type"):
        names = [HOUSE[lang].get(v, v) for v in values]
        return (f"घर {_join_or(names, lang)} हो या अपना घर न हो" if hi and "homeless" in values
                else f"घर {_join_or(names, lang)} होना चाहिए" if hi
                else f"House must be {_join_or(names, lang)}")
    if field.endswith("owns_house"):
        return "परिवार के पास पक्का मकान नहीं होना चाहिए" if hi else "Family must not own a pucca house"
    if field == "household.caste_category":
        names = [CASTE[lang].get(v, v) for v in values]
        return f"{_join_or(names, lang)} का परिवार" if hi else f"Family from {_join_or(names, lang)}"
    if field == "household.ration_card_type":
        names = [RATION[lang].get(v, v) for v in values]
        return f"{_join_or(names, lang)} होना चाहिए" if hi else f"Must have {_join_or(names, lang)}"
    if field == "household.has_bank_account":
        return "बैंक खाता न हो (योजना खाता खोलती है)" if hi and value is False else (
            "For people without a bank account" if value is False else ("बैंक खाता होना चाहिए" if hi else "Must have a bank account"))
    if field == "household.lpg_connection":
        return "घर में गैस कनेक्शन न हो" if hi else "No LPG connection at home"
    if field == "location.rural_urban":
        return ("गाँव में रहने वाले परिवार" if value == "rural" else "शहर में रहने वाले परिवार") if hi else (
            "Families living in villages" if value == "rural" else "Families living in towns or cities")
    if field == "member.age":
        return (f"उम्र {_num(value)} साल {'या ज़्यादा' if op == '>=' else 'से ज़्यादा' if op == '>' else 'या कम' if op == '<=' else 'से कम'}"
                if hi else f"Age {'at least' if op == '>=' else 'over' if op == '>' else 'up to' if op == '<=' else 'below'} {_num(value)}")
    if field == "member.gender":
        return ("आवेदक महिला होनी चाहिए" if value == "female" else "आवेदक पुरुष") if hi else (
            "Applicant must be a woman" if value == "female" else "Applicant must be a man")
    if field == "member.is_pregnant":
        return "गर्भवती महिला" if hi else "A pregnant woman"
    if field == "member.is_widow":
        return "विधवा महिला" if hi else "A widow"
    if field == "member.disability":
        return "दिव्यांग व्यक्ति" if hi else "A person with disability"
    if field == "member.disability_percentage":
        return f"दिव्यांगता {_num(value)}% या ज़्यादा" if hi else f"Disability of {_num(value)}% or more"
    if field == "member.education":
        names = [EDUCATION[lang].get(v, v) for v in values]
        return f"{_join_or(names, lang)} में पढ़ाई" if hi else f"Studying in {_join_or(names, lang)}"
    if field == "member.occupation":
        names = list(dict.fromkeys(OCC_PLURAL[lang].get(v, v) for v in values))
        return f"काम: {_join_or(names, lang)}" if hi else f"Work: {_join_or(names, lang)}"
    if field == "startup.sector":
        names = [str(v).replace("_", " ").title() for v in values if v != "all"]
        return f"स्टार्टअप क्षेत्र: {_join_or(names, lang)}" if hi else f"Startup sector: {_join_or(names, lang)}"
    if field == "startup.entity_type":
        names = [str(v).replace("_", " ").upper() for v in values]
        return f"संस्था का प्रकार: {_join_or(names, lang)}" if hi else f"Entity type: {_join_or(names, lang)}"
    if field == "startup.dpiit_registered":
        return "DPIIT स्टार्टअप मान्यता आवश्यक" if hi else "DPIIT Startup recognition required"
    if field == "startup.udyam_registered":
        return "उद्यम (Udyam) MSME पंजीकरण आवश्यक" if hi else "Udyam MSME registration required"
    if field == "startup.annual_turnover":
        return (f"वार्षिक टर्नओवर {_rupees(value)} तक" if hi and less
                else f"Annual turnover up to {_rupees(value)}" if less
                else f"वार्षिक टर्नओवर कम से कम {_rupees(value)}" if hi else f"Annual turnover at least {_rupees(value)}")
    if field == "startup.years_in_operation":
        return (f"कंपनी {_num(value)} वर्ष से कम पुरानी हो" if hi and less
                else f"Entity age up to {_num(value)} years" if less
                else f"कंपनी कम से कम {_num(value)} वर्ष पुरानी हो" if hi else f"Entity age at least {_num(value)} years")
    if field == "startup.is_exporter":
        return "निर्यात (Export) गतिविधि आवश्यक" if hi else "Must be engaged in exports"
    return None


def _merge_age(rules: List[Dict[str, Any]], lang: str) -> List[Dict[str, Any]]:
    """Two age rules (>=18, <=40) read better as one ('उम्र 18 से 40 साल')."""
    ages = [r for r in rules if isinstance(r, dict) and r.get("field") == "member.age"]
    lo = next((r["value"] for r in ages if r.get("operator") in (">=", ">")), None)
    up = next((r["value"] for r in ages if r.get("operator") in ("<=", "<")), None)
    if lo is None or up is None:
        return rules
    rest = [r for r in rules if r not in ages]
    return [{"_text": f"उम्र {_num(lo)} से {_num(up)} साल" if lang == "hi" else f"Age {_num(lo)} to {_num(up)}"}] + rest


def scheme_conditions(scheme: Dict[str, Any], lang: str = "en") -> List[str]:
    """All of a scheme's hard rules as plain sentences."""
    lang = "hi" if lang == "hi" else "en"
    rules = ((scheme.get("eligibility") or {}).get("hard_rules")) or []
    out = []
    for rule in _merge_age(rules, lang):
        text = rule.get("_text") if isinstance(rule, dict) and "_text" in rule else condition_text(rule, lang)
        if text:
            out.append(text)
    return out


EXCLUSIONS = {
    "en": {"already_received_maternity_benefit": "Already received a maternity benefit",
           "existing_lpg_connection": "Already has an LPG connection", "existing_pension_scheme": "Already in a pension scheme",
           "former_minister": "Former minister / MP / MLA", "government_employee": "Government employee",
           "income_tax_payer": "Pays income tax", "institutional_land_holder": "Institutional land holder",
           "more_than_2_accounts_per_family": "More than 2 accounts in the family", "owns_pucca_house": "Owns a pucca house",
           "pension_above_10000": "Gets a pension above ₹10,000 a month",
           "received_housing_benefit_earlier": "Got a government housing benefit earlier",
           "receiving_other_pension": "Already gets another pension", "remarried": "Remarried"},
    "hi": {"already_received_maternity_benefit": "पहले मातृत्व लाभ ले चुकी हैं",
           "existing_lpg_connection": "पहले से गैस कनेक्शन है", "existing_pension_scheme": "पहले से किसी पेंशन योजना में हैं",
           "former_minister": "पूर्व मंत्री / सांसद / विधायक", "government_employee": "सरकारी कर्मचारी",
           "income_tax_payer": "आयकर देते हैं", "institutional_land_holder": "संस्थागत ज़मीन मालिक",
           "more_than_2_accounts_per_family": "परिवार में 2 से ज़्यादा खाते", "owns_pucca_house": "पक्के मकान के मालिक",
           "pension_above_10000": "₹10,000 महीने से ज़्यादा पेंशन मिलती है",
           "received_housing_benefit_earlier": "पहले सरकारी आवास का लाभ ले चुके हैं",
           "receiving_other_pension": "पहले से दूसरी पेंशन मिलती है", "remarried": "दोबारा विवाह कर चुकी हैं"},
}


def exclusion_text(exclusion: Any, lang: str = "en") -> Optional[str]:
    lang = "hi" if lang == "hi" else "en"
    if isinstance(exclusion, str):
        return EXCLUSIONS[lang].get(exclusion) or exclusion.replace("_", " ").capitalize()
    if isinstance(exclusion, dict):
        return condition_text(exclusion, lang)
    return None


TYPE_APPROVAL_NOTES = {
    "en": {
        "grant": "Competitive selection & milestone verification by the scheme/incubator committee required (not automatic cash)",
        "subsidy": "Project/expense verification & sanction approval required before subsidy release",
        "loan": "Subject to bank credit appraisal, KYC, DPR/project viability, and repayment schedule",
        "insurance": "Coverage applies only after policy enrollment and applicable premium payment",
        "future_pension": "Requires regular monthly contributions until age 60; pension starts at age 60",
        "in_kind": "Provided as services, credits, training, or equipment (not direct cash transfer)",
        "registration": "Portal registration/certification required to unlock linked benefits",
    },
    "hi": {
        "grant": "योजना/इनक्यूबेटर समिति द्वारा चयन और चरणबद्ध सत्यापन ज़रूरी (स्वतः नकद नहीं मिलता)",
        "subsidy": "सब्सिडी जारी होने से पहले परियोजना/खर्च का सत्यापन और मंज़ूरी आवश्यक",
        "loan": "बैंक की क्रेडिट जाँच, KYC, प्रोजेक्ट रिपोर्ट (DPR) और पुनर्भुगतान शर्तों के अधीन",
        "insurance": "बीमा कवच पॉलिसी नामांकन और लागू प्रीमियम भुगतान के बाद ही सक्रिय होता है",
        "future_pension": "60 वर्ष की आयु तक नियमित मासिक योगदान ज़रूरी; पेंशन 60 की उम्र के बाद शुरू होगी",
        "in_kind": "सेवा, क्रेडिट, प्रशिक्षण या उपकरण के रूप में सहायता (सीधा नकद ट्रांसफर नहीं)",
        "registration": "जुड़े हुए लाभ पाने के लिए ऑनलाइन पोर्टल पर पंजीकरण और सत्यापन आवश्यक",
    },
}


def approval_conditions(scheme: Dict[str, Any], lang: str = "en") -> List[str]:
    """Return practical approval requirements & exclusions so users never mistake grants/loans for automatic cash."""
    lang = "hi" if lang == "hi" else "en"
    out: List[str] = []
    explicit = scheme.get("conditions_hi") if lang == "hi" and scheme.get("conditions_hi") else scheme.get("conditions")
    if isinstance(explicit, list):
        out.extend(str(c).strip() for c in explicit if str(c).strip())

    btype = ((scheme.get("benefit") or {}).get("type") or "").lower()
    note = TYPE_APPROVAL_NOTES[lang].get(btype)
    if note and not out:
        out.append(note)

    exclusions = ((scheme.get("eligibility") or {}).get("exclusions")) or []
    for ex in exclusions[:3]:
        txt = exclusion_text(ex, lang)
        if txt:
            prefix = "अपवाद / लागू नहीं यदि: " if lang == "hi" else "Not applicable if: "
            out.append(f"{prefix}{txt}")
    return out
