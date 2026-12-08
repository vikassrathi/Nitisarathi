"""
Intake Agent

Collects family profile information through structured conversation
with chain-of-thought prompting and multilingual support.
"""

import json
import logging
import re
from difflib import get_close_matches
from typing import Any, Dict, List, Optional, Tuple

from agents.contracts import AgentResponse, IntakeStage
from agents.prompts.intake import (
    CASTE_CATEGORY_MAPPING,
    CITY_TO_STATE,
    DEVANAGARI_DIGITS,
    DEVANAGARI_KEYWORDS,
    HINDI_NUMBER_WORDS,
    HOUSING_TYPE_MAPPING,
    INTAKE_EXTRACTION_PROMPT,
    INTAKE_QUESTIONS,
    NUMBER_WORDS,
    OCCUPATION_MAPPING,
    RATION_CARD_MAPPING,
    STATE_MAPPING,
)
from agents import understanding
from utils.llm import invoke_with_json_output

logger = logging.getLogger(__name__)

# Words of known Hindi keywords (states, jobs...) that must never be read as a misheard number
KEYWORD_TOKENS = {word for devanagari, _ in DEVANAGARI_KEYWORDS for word in devanagari.split()
                  if word not in HINDI_NUMBER_WORDS}

# Category keywords for intent detection (housing, education, health, agriculture, pension)
CATEGORY_KEYWORDS = {
    "housing": [
        "housing", "house", "home", "ghar", "makaan", "awas", "rent",
        "किराया", "घर", "मकान", "आवास", "रहने"
    ],
    "education": [
        "education", "school", "college", "padhai", "scholarship",
        "पढ़ाई", "स्कूल", "कॉलेज", "शिक्षा", "छात्रवृत्ति"
    ],
    "health": [
        "health", "medical", "hospital", "swasthya", "bimar", "ilaj",
        "स्वास्थ्य", "अस्पताल", "इलाज", "बीमार", "दवाई"
    ],
    "agriculture": [
        "farm", "farmer", "kisan", "krishi", "kheti", "fasal",
        "खेती", "किसान", "फसल", "कृषि", "जमीन"
    ],
    "pension": [
        "pension", "old age", "vridha", "budhapa", "retirement",
        "वृद्धा", "बुढ़ापा", "पेंशन", "वृद्धावस्था"
    ],
}

# Mapping of relationship keywords to (relationship, gender) tuples
RELATIONSHIP_MAP = {
    'wife': ('wife', 'female'),
    'husband': ('husband', 'male'),
    'son': ('son', 'male'),
    'daughter': ('daughter', 'female'),
    'mother': ('mother', 'female'),
    'father': ('father', 'male'),
    'sister': ('sister', 'female'),
    'brother': ('brother', 'male'),
    'patni': ('wife', 'female'),
    'pati': ('husband', 'male'),
    'beta': ('son', 'male'),
    'beti': ('daughter', 'female'),
    'maa': ('mother', 'female'),
    'mata': ('mother', 'female'),
    'papa': ('father', 'male'),
    'pita': ('father', 'male'),
    'bhai': ('brother', 'male'),
    'behen': ('sister', 'female'),
    'grandmother': ('grandmother', 'female'),
    'grandfather': ('grandfather', 'male'),
    'dadi': ('grandmother', 'female'),
    'nani': ('grandmother', 'female'),
    'dada': ('grandfather', 'male'),
    'nana': ('grandfather', 'male'),
}


FOLLOW_UPS = {
    "NAMES": {"en": "What are the names of your {people}? (Say 'skip' if you'd rather not.)",
              "hi": "{people} के नाम क्या हैं? (न बताना चाहें तो 'आगे' बोलिए)"},
    "NAME": {"en": "What is your {people}'s name? (Say 'skip' if you'd rather not.)",
             "hi": "{people} का नाम क्या है? (न बताना चाहें तो 'आगे' बोलिए)"},
    "MEMBER_DETAILS": {"en": "How is {name} related to you, and how old are they?",
                       "hi": "{name} आपके क्या लगते हैं, और उनकी उम्र कितनी है?"},
    "MEMBER_AGE": {"en": "How old is {name}?", "hi": "{name} की उम्र कितनी है?"},
    "NAMED": {"en": "Noted: {pairs}. Tell me if that's wrong.",
              "hi": "लिख लिया: {pairs}। ग़लत हो तो बता दीजिए।"},
}
for _texts in FOLLOW_UPS.values():
    _texts.setdefault("mr", _texts["hi"])

REVIEW_TEXT = {
    "en": "I have: {who}, {n} family members, {place}. Has anything changed? If not, say 'no, check now'.",
    "hi": "मेरे पास यह जानकारी है: {who}, परिवार में {n} सदस्य, {place}। क्या कुछ बदला है? नहीं तो 'नहीं, जाँच करो' बोलिए।",
}

DONE_WORDS = ("no more", "that's all", "thats all", "nobody else", "no one else", "no other", "only", "done",
              "बस", "और कोई नहीं", "कोई और नहीं", "इतने ही", "इतना ही", "बस इतने", "बाकी कोई नहीं")
SKIP_WORDS = ("skip", "next", "don't want", "dont want", "आगे", "नहीं बताना", "रहने दीजिए", "छोड़", "पता नहीं",
              "नहीं पता")


YES_WORDS = ("हाँ", "हां", "हा ", "हाँजी", "जी हाँ", "जी हां", "है", "हो", "होय", "सबका", "सबके", "yes", "haan", "han ", "ha ", "ho", "sabka")
NO_WORDS = ("नहीं", "नही", "ना ", "no", "nahi", "nahin", "किसी का", "kisi ka")
NONE_WORDS = ("कोई नहीं", "कोई नही", "कुछ नहीं", "कुछ नही", "ऐसा कुछ नहीं", "ऐसा कोई नहीं", "नहीं", "none", "nothing",
              "no one", "nobody", "koi nahi", "kuch nahi", "nahi")
HOUSE_WORDS = (("अर्ध-पक्का", "semi_pucca"), ("अर्ध पक्का", "semi_pucca"), ("आधा पक्का", "semi_pucca"),
               ("semi", "semi_pucca"), ("कच्चा", "kutcha"), ("कच्चे", "kutcha"), ("kutcha", "kutcha"),
               ("kachcha", "kutcha"), ("पक्का", "pucca"), ("पक्के", "pucca"), ("pucca", "pucca"), ("pakka", "pucca"),
               ("घर नहीं", "homeless"), ("बेघर", "homeless"), ("homeless", "homeless"))


def _fixed_answer(field: Optional[str], text: str) -> Any:
    """
    Deterministic reading of short answers to fixed-answer questions (bank account, house, "anything else").
    Returns the value, or None when the answer isn't a clear short one.
    """
    low = " " + re.sub(r"[।.,!?]", " ", text.lower()).strip() + " "
    if len(low.split()) > 8:
        return None  # a long sentence: leave it to the model
    if field == "has_bank_account":
        if any(w in low for w in NO_WORDS):
            return False
        if any(w in low for w in YES_WORDS):
            return True
    if field == "housing_type":
        for word, value in HOUSE_WORDS:
            if word in low:
                return value
    if field == "special_situations":
        situation = ("गर्भ", "प्रेग्नेंट", "pregnant", "विधवा", "widow", "दिव्यांग", "विकलांग", "disab", "पढ़", "class", "कक्षा")
        if any(w in low for w in NONE_WORDS) and not any(w in low for w in situation):
            return []
    return None


def _says_done(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in DONE_WORDS)


def _says_skip(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in SKIP_WORDS)


class IntakeAgent:
    """
    Intake Agent for collecting family profile through structured conversation.

    Processes user messages through stages:
    LANGUAGE -> LOCATION -> PRIMARY_MEMBER -> OTHER_MEMBERS -> HOUSEHOLD -> COMPLETE
    """

    STAGES = list(IntakeStage)
    MAX_RETRIES = 2
    HOUSEHOLD_FIELD_ORDER = [
        "total_annual_income",
        "land_acres",
        "ration_card_type",
        "housing_type",
        "caste_category",
        "has_bank_account",
        "special_situations",
    ]

    # Short negative answers ("no", "nahi") only apply to the field being asked
    NEGATIVE_ANSWERS = {"no", "none", "nahi", "nahin", "nahiye", "nahi hai", "zero", "nil", "koi nahi", "kahi nahi"}

    _WIDOW_PHRASES = (
        "विधवा", "widow", "vidhwa", "vidhva",
        "pati ki death", "pati ki mrityu", "pati ka dehant", "pati guzar", "pati nahi rahe",
        "pati nahi rahi", "pati chal base", "husband died", "husband passed away",
        "husband expired", "husband dead", "husband death",
        "पति की मृत्यु", "पति का देहांत", "पति नहीं रहे", "पति गुजर",
    )
    _ZERO_INCOME_PATTERN = re.compile(
        r"(?:\b(?:no\s+(?:regular\s+)?income|zero\s+income|nil\s+income"
        r"|koi\s+(?:regular\s+|pakki\s+|nischit\s+)?(?:income|aamdani|amdani|kamai|rozgar)\s+nahi"
        r"|kuch\s+(?:income|aamdani|kamai)\s+nahi"
        r"|(?:income|aamdani|amdani|kamai)\s+nahi(?:\s+hai)?)\b"
        r"|कोई\s+(?:नियमित\s+|पक्की\s+)?(?:आय|आमदनी|कमाई)\s+नहीं"
        r"|(?:आय|आमदनी|कमाई)\s+नहीं)",
        re.IGNORECASE,
    )

    @classmethod
    def _has_widow_phrase(cls, text: str) -> bool:
        low = (text or "").lower()
        return any(p in low for p in cls._WIDOW_PHRASES)

    @classmethod
    def _has_zero_income(cls, text: str) -> bool:
        return bool(text and cls._ZERO_INCOME_PATTERN.search(text))

    @staticmethod
    def _detect_is_rural(text: str) -> Optional[bool]:
        low = (text or "").lower()
        rural_words = ("rural", "village", "gaon", "gramin", "gaav", "dehat", "गाँव", "गांव", "ग्राम", "ग्रामीण", "देहात")
        urban_words = ("urban", "city", "shehar", "shahari", "shahri", "शहर", "शहरी", "नगर")
        if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low) if w.isascii() else w in low for w in rural_words):
            return True
        if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low) if w.isascii() else w in low for w in urban_words):
            return False
        return None

    def __init__(self):
        """Initialize the Intake Agent."""
        self._retry_counts: Dict[str, int] = {}

    def _detect_intent(self, message: str) -> Optional[str]:
        """
        Detect scheme category intent from user message.

        Args:
            message: User's input message

        Returns:
            Category string (housing, education, health, agriculture, pension) or None
        """
        message_lower = message.lower()
        for category, keywords in CATEGORY_KEYWORDS.items():
            if any(kw in message_lower for kw in keywords):
                return category
        return None

    def process(
        self,
        user_message: str,
        profile: Dict[str, Any],
        intake_stage: str,
        language: str = "en",
        retry_count: int = 0,
    ) -> AgentResponse:
        """
        Process user message and update profile.

        Args:
            user_message: User's input message
            profile: Current profile state
            intake_stage: Current intake sub-stage
            language: User's preferred language
            retry_count: Number of retries for current field

        Returns:
            AgentResponse with updated profile and next question
        """
        logger.info(f"Processing intake: stage={intake_stage}, lang={language}")

        try:
            # Convert string stage to enum
            current_stage = IntakeStage(intake_stage) if isinstance(intake_stage, str) else intake_stage

            if user_message and user_message.lower().strip() in {"edit last answer", "edit", "change answer"}:
                return AgentResponse.missing_info(
                    required_fields=self._required_fields_for_stage(current_stage),
                    next_question=self._question_for_stage(current_stage, language),
                    data={"profile": profile, "intake_stage": current_stage.value}
                )

            # Startup / Sector track: completely separate conversation & scheme pool
            from agents import startup_intake
            in_startup_track = profile.get("track") == "startup" or (
                current_stage in (IntakeStage.LOCATION, IntakeStage.PRIMARY_MEMBER)
                and not profile.get("family_members")
                and startup_intake.is_startup_intent(user_message)
            )
            if current_stage != IntakeStage.COMPLETE and in_startup_track:
                return self._handle_startup_turn(user_message, profile, language)

            # Foundry understanding of whole spoken sentences (rule parser is the fallback)
            if current_stage not in (IntakeStage.LANGUAGE, IntakeStage.COMPLETE) and understanding.available():
                response = self._process_with_understanding(user_message, profile, current_stage, language)
                if response is not None:
                    return response

            # Devanagari voice/typed answers -> keywords the parsers understand
            if current_stage != IntakeStage.LANGUAGE:
                user_message = self._romanize_keywords(user_message)
                user_message = self._number_words_to_digits(user_message)

            # Handle each stage
            if current_stage == IntakeStage.LANGUAGE:
                return self._handle_language_stage(user_message, profile)

            elif current_stage == IntakeStage.LOCATION:
                return self._handle_location_stage(user_message, profile, language, retry_count)

            elif current_stage == IntakeStage.PRIMARY_MEMBER:
                return self._handle_primary_member_stage(user_message, profile, language, retry_count)

            elif current_stage == IntakeStage.OTHER_MEMBERS:
                return self._handle_other_members_stage(user_message, profile, language, retry_count)

            elif current_stage == IntakeStage.HOUSEHOLD:
                return self._handle_household_stage(user_message, profile, language, retry_count)

            elif current_stage == IntakeStage.COMPLETE:
                return AgentResponse.success(
                    data={"profile": profile, "intake_stage": IntakeStage.COMPLETE.value},
                    message="Profile collection complete"
                )

            else:
                # Unknown stage, start from beginning
                return self._get_language_question()

        except Exception as e:
            logger.error(f"Intake processing error: {str(e)}")
            return AgentResponse.error(f"Error processing input: {str(e)}")

    # ---------- Startup track path ----------

    def _handle_startup_turn(
        self, user_message: str, profile: Dict[str, Any], language: str
    ) -> AgentResponse:
        """Process one conversational turn in the Startup & Sector track."""
        from agents import startup_intake

        normalized_msg = self._romanize_keywords(user_message or "")
        normalized_msg = self._number_words_to_digits(normalized_msg)
        last_q = profile.get("_last_q") or {}
        last_field = last_q.get("field")
        last_question = last_q.get("question")
        had_sector = bool((profile.get("startup") or {}).get("sector"))

        updated = startup_intake.extract_startup_fields(
            normalized_msg or user_message,
            profile,
            self,
            last_field=last_field,
            last_question=last_question,
            raw_message=user_message,
        )
        if last_field == "founder_profile":
            updated["_startup_founder_asked"] = True

        stage, next_field, question = startup_intake.next_startup_step(updated, language)
        if stage == IntakeStage.COMPLETE:
            updated.pop("_last_q", None)
            return AgentResponse.success(
                data={"profile": updated, "intake_stage": IntakeStage.COMPLETE.value},
                message="Startup profile collection complete",
            )

        # On first sector detection, add a reassuring preview so the founder knows we understood
        sector = (updated.get("startup") or {}).get("sector")
        if not had_sector and sector and next_field != "sector":
            sec_label = startup_intake.SECTOR_LABELS.get(language if language in ("en", "hi") else "en", {}).get(sector, sector)
            prefix = (
                f"बढ़िया! {sec_label} स्टार्टअप के लिए सरकारी व अनुदान योजनाएँ तैयार करने हेतु बस कुछ जानकारी और चाहिए:\n"
                if language == "hi"
                else f"Got it — {sec_label} startup! Let me quickly clarify a few details to match all sector & startup benefits:\n"
            )
            question = prefix + question

        updated["_last_q"] = {"field": next_field, "question": question}
        return AgentResponse.missing_info(
            required_fields=[next_field] if next_field else [],
            next_question=question,
            data={"profile": updated, "intake_stage": stage.value},
        )

    # ---------- Foundry path ----------

    def _next_step(self, profile: Dict[str, Any], language: str) -> Tuple[IntakeStage, Optional[str], Optional[str]]:
        """
        Deterministic: the first missing piece of the form decides the next question.
        Returns (stage, pending_field, question); stage COMPLETE when the form is done.
        """
        location = profile.get("location", {})
        if profile.get("_review"):
            # Returning user with a complete form: confirm before checking again
            members = profile.get("family_members", [])
            head = next((m for m in members if m.get("relationship") == "self"), members[0] if members else {})
            place = (location.get("district_hi") if language == "hi" else None) or location.get("district") or ""
            state_name = (location.get("state_hi") if language == "hi" else None) or location.get("state") or ""
            text = REVIEW_TEXT.get(language, REVIEW_TEXT["en"]).format(
                who=head.get("name") or "-", n=len(members), place=", ".join(x for x in (place, state_name) if x))
            return IntakeStage.HOUSEHOLD, "review", text
        if not location.get("state"):
            place = location.get("district") or location.get("village")
            if place:  # ask only for what's missing
                return IntakeStage.LOCATION, "state", INTAKE_QUESTIONS["LOCATION_DISTRICT_ONLY"][language].format(district=place)
            return IntakeStage.LOCATION, "state", INTAKE_QUESTIONS["LOCATION"][language]
        if not location.get("district"):
            return IntakeStage.LOCATION, "district", INTAKE_QUESTIONS["LOCATION_STATE_ONLY"][language].format(state=location["state"])

        members = profile.get("family_members", [])
        head = next((m for m in members if m.get("relationship") == "self"), None)
        if not head or not (head.get("name") or head.get("age")):
            return IntakeStage.PRIMARY_MEMBER, "name", INTAKE_QUESTIONS["PRIMARY_MEMBER"][language]
        if not head.get("age"):
            return IntakeStage.PRIMARY_MEMBER, "age", INTAKE_QUESTIONS["PRIMARY_MEMBER_AGE"][language]
        if not head.get("occupation"):
            return IntakeStage.PRIMARY_MEMBER, "occupation", INTAKE_QUESTIONS["PRIMARY_MEMBER_OCCUPATION"][language]

        # Smart follow-ups about people already mentioned (each asked at most once)
        asked = profile.get("_asked") or []
        for i, m in enumerate(members):
            if m.get("relationship") == "self":
                continue
            unclear = m.get("name") and (m.get("relationship") in (None, "other") or not m.get("age"))
            if unclear and f"details:{i}" not in asked:
                key = "MEMBER_DETAILS" if m.get("relationship") in (None, "other") else "MEMBER_AGE"
                return IntakeStage.OTHER_MEMBERS, f"details:{i}", FOLLOW_UPS[key][language].format(name=m["name"])
        asked_names = {int(i) for k in asked if k.startswith("names:") for i in k[6:].split(",") if i}
        unnamed_idx = [i for i, m in enumerate(members)
                       if m.get("relationship") != "self" and not m.get("name") and i not in asked_names]
        unnamed = [members[i] for i in unnamed_idx]
        names_key = "names:" + ",".join(map(str, unnamed_idx))
        if unnamed:
            people = understanding.relation_label  # 'बेटा (14 साल)'
            joiner = " और " if language == "hi" else " and "
            labels = [people(m, language) for m in unnamed]
            listed = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + joiner + labels[-1]
            key = "NAMES" if len(unnamed) > 1 else "NAME"
            return IntakeStage.OTHER_MEMBERS, names_key, FOLLOW_UPS[key][language].format(people=listed)

        if not profile.get("_members_done"):
            key = "OTHER_MEMBERS_CONTINUE" if len(members) > 1 else "OTHER_MEMBERS"
            return IntakeStage.OTHER_MEMBERS, "other_members", INTAKE_QUESTIONS[key][language]

        household = profile.get("household", {})
        for field in self.HOUSEHOLD_FIELD_ORDER:
            value = household.get(field)
            if value is None or value == "":
                return IntakeStage.HOUSEHOLD, field, self._household_question_for_field(field, language, profile)
        return IntakeStage.COMPLETE, None, None

    def _process_with_understanding(
        self, user_message: str, profile: Dict[str, Any], stage: IntakeStage, language: str
    ) -> Optional[AgentResponse]:
        last = profile.get("_last_q") or {}
        if last.get("field"):
            pending, question = last["field"], last.get("question")
        else:
            _, pending, question = self._next_step(profile, language)
        update = understanding.understand(user_message, profile, question or "", pending or "", language)
        if update is None:
            return None

        # "Nobody else" only when the user said so (not because they described someone)
        if update.get("no_more_members") and update.get("members") and not _says_done(user_message):
            update["no_more_members"] = False
        if (pending or "").startswith("details:") and len(update.get("members") or []) == 1:
            # The question was about one person ("रमेश आपके क्या लगते हैं?"): the answer is about them
            index = int(pending.split(":")[1])
            members = profile.get("family_members", [])
            person = update["members"][0]
            if index < len(members) and (not person.get("name") or person.get("name") == members[index].get("name")):
                person["ref"] = f"m{index}"
        profile.pop("_named_now", None)
        profile, changed = understanding.merge(profile, update)
        named_now = profile.pop("_named_now", [])
        if pending == "review":
            profile.pop("_review", None)  # anything said here was merged above; now check
        quick = _fixed_answer(pending, user_message)
        if quick is not None and f"household.{pending}" not in changed:
            # Short fixed answers ("हां", "नहीं है", "कोई नहीं", "कच्चा") never need the model to be right
            household = profile.setdefault("household", {})
            household[pending] = quick
            if pending == "housing_type":
                household.setdefault("assets", {})["housing_type"] = quick
            changed.append(f"household.{pending}")
            if not (update.get("ack") or "").strip() or update.get("household", {}).get(pending) is None:
                update["ack"] = ""
        if pending in ("caste_category", "ration_card_type") and f"household.{pending}" not in changed:
            # Fixed-answer questions: the word lists catch what the model missed
            mapping = CASTE_CATEGORY_MAPPING if pending == "caste_category" else RATION_CARD_MAPPING
            low = user_message.lower()
            for key, value in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
                if re.search(rf"(?<!\w){re.escape(key)}(?!\w)", low):
                    profile.setdefault("household", {})[pending] = value
                    changed.append(f"household.{pending}")
                    break
            else:
                if pending == "caste_category" and _says_skip(user_message):
                    profile.setdefault("household", {})[pending] = "UNKNOWN"
                    changed.append(f"household.{pending}")
        if (pending or "").startswith("names:") and not changed and _says_skip(user_message):
            changed = ["names.skipped"]
        if pending and pending.startswith("details:") and not changed and _says_skip(user_message):
            changed = ["details.skipped"]
        # Deterministic fallbacks for rural/urban, zero income, and widow phrases if Foundry omitted them
        rural_flag = self._detect_is_rural(user_message)
        if rural_flag is not None and profile.get("location", {}).get("is_rural") is None:
            profile.setdefault("location", {})["is_rural"] = rural_flag
            changed.append("location.is_rural")
        if self._has_zero_income(user_message) and profile.get("household", {}).get("total_annual_income") is None:
            profile.setdefault("household", {})["total_annual_income"] = 0
            changed.append("household.total_annual_income")
        if self._has_widow_phrase(user_message):
            widow_idx = self._default_member_for_situation("widow", profile.get("family_members", []))
            if widow_idx is not None and not profile["family_members"][widow_idx].get("is_widow"):
                profile["family_members"][widow_idx]["is_widow"] = True
                profile["family_members"][widow_idx]["gender"] = "female"
                changed.append("member.is_widow")

        # Any answer to the last question (a situation, or "none") completes it
        if pending == "special_situations" and changed:
            household = profile.setdefault("household", {})
            if household.get("special_situations") in (None, ""):
                household["special_situations"] = sorted({
                    c.split(".", 1)[1] for c in changed
                    if c in ("member.is_pregnant", "member.is_widow", "member.disability", "member.education")
                })
        if not profile.get("requested_category"):
            intent = self._detect_intent(user_message)
            if intent:
                profile["requested_category"] = intent

        next_stage, next_field, next_question = self._next_step(profile, language)
        if next_stage == IntakeStage.COMPLETE:
            profile.pop("_last_q", None)
            return AgentResponse.success(
                data={"profile": profile, "intake_stage": IntakeStage.COMPLETE.value, "ack": update.get("ack", "")},
                message="Profile collection complete",
            )

        ack = (update.get("ack") or "").strip()
        members = profile.get("family_members", [])
        if named_now:
            # Names given for people already in the form: say who is who, so a mix-up can be corrected
            pairs = [f"{understanding.relation_label({**members[i], 'name': None}, language)}: {members[i]['name']}"
                     for i in named_now if i < len(members)]
            ack = FOLLOW_UPS["NAMED"][language].format(pairs=", ".join(pairs))
        if not changed:
            # Nothing understood: say so, then repeat the question
            ack = INTAKE_QUESTIONS["CLARIFICATION_GENERIC"][language]
        # Remember what we asked: follow-ups are asked once, and the next answer is read against this question
        asked = profile.setdefault("_asked", [])
        if (next_field or "").startswith(("names:", "details:")):
            if next_field not in asked:
                asked.append(next_field)
        profile["_last_q"] = {"field": next_field, "question": next_question}
        return AgentResponse.missing_info(
            required_fields=[next_field],
            next_question=f"{ack}\n{next_question}" if ack else next_question,
            data={"profile": profile, "intake_stage": next_stage.value},
        )

    def _required_fields_for_stage(self, stage: IntakeStage) -> List[str]:
        if stage == IntakeStage.LOCATION:
            return ["state", "district"]
        if stage == IntakeStage.PRIMARY_MEMBER:
            return ["name", "age", "gender", "occupation"]
        if stage == IntakeStage.OTHER_MEMBERS:
            return ["other_members"]
        if stage == IntakeStage.HOUSEHOLD:
            return ["total_annual_income"]
        return ["preferred_language"]

    def _question_for_stage(self, stage: IntakeStage, language: str) -> str:
        if stage == IntakeStage.LOCATION:
            return INTAKE_QUESTIONS["LOCATION"][language]
        if stage == IntakeStage.PRIMARY_MEMBER:
            return INTAKE_QUESTIONS["PRIMARY_MEMBER"][language]
        if stage == IntakeStage.OTHER_MEMBERS:
            return INTAKE_QUESTIONS["OTHER_MEMBERS_CONTINUE"][language]
        if stage == IntakeStage.HOUSEHOLD:
            return INTAKE_QUESTIONS["HOUSEHOLD_INCOME_ONLY"][language]
        return INTAKE_QUESTIONS["LANGUAGE"]["en"]

    def get_initial_question(self, language: str = "en") -> AgentResponse:
        """Get the initial question to start intake."""
        return self._get_language_question()

    def _get_language_question(self) -> AgentResponse:
        """Return the language selection question."""
        return AgentResponse.missing_info(
            required_fields=["preferred_language"],
            next_question=INTAKE_QUESTIONS["LANGUAGE"]["en"],
            data={"intake_stage": IntakeStage.LANGUAGE.value}
        )

    def _handle_language_stage(
        self,
        user_message: str,
        profile: Dict[str, Any]
    ) -> AgentResponse:
        """Handle language preference selection."""
        detected = self._detect_language(user_message)
        language = detected.get("detected_language", "en")

        # Update profile
        profile["preferred_language"] = language

        # Detect intent from first message (scheme category user is interested in)
        if not profile.get("requested_category"):
            intent = self._detect_intent(user_message)
            if intent:
                profile["requested_category"] = intent
                logger.info(f"Detected intent: {intent}")

        # Move to location stage
        return AgentResponse.missing_info(
            required_fields=["state", "district"],
            next_question=INTAKE_QUESTIONS["LOCATION"][language],
            data={
                "profile": profile,
                "intake_stage": IntakeStage.LOCATION.value,
                "extracted_data": {"preferred_language": language}
            }
        )

    def _handle_location_stage(
        self,
        user_message: str,
        profile: Dict[str, Any],
        language: str,
        retry_count: int
    ) -> AgentResponse:
        """Handle location information collection."""
        # A topic-only opener ("I am a farmer looking for…") sets the interest;
        # then we simply ask for the location (no "didn't understand")
        intent = None if profile.get("requested_category") else self._detect_intent(user_message)
        if intent:
            profile["requested_category"] = intent

        extracted = self._extract_location(user_message, profile, language)

        location = profile.get("location", {})

        # Update location from extracted data
        if extracted.get("state"):
            location["state"] = self._normalize_state(extracted["state"])
        if extracted.get("district"):
            location["district"] = extracted["district"].strip().title()
        if extracted.get("is_rural") is not None:
            location["is_rural"] = extracted["is_rural"]

        profile["location"] = location

        # Preserve personal/household details volunteered upfront during the location turn
        if not profile.get("family_members"):
            early_member = self._extract_member(user_message, profile, language, is_primary=True)
            partial = profile.get("_partial_member") or {}
            for key in ("age", "gender", "occupation", "is_widow", "is_pregnant"):
                if early_member.get(key) is not None and not partial.get(key):
                    partial[key] = early_member[key]
            if partial:
                profile["_partial_member"] = partial
        if self._has_zero_income(user_message):
            household = profile.setdefault("household", {})
            if household.get("total_annual_income") is None:
                household["total_annual_income"] = 0

        # Check if we have required location fields
        if location.get("state") and location.get("district"):
            # Move to primary member stage
            return AgentResponse.missing_info(
                required_fields=["name", "age", "gender", "occupation"],
                next_question=INTAKE_QUESTIONS["PRIMARY_MEMBER"][language],
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.PRIMARY_MEMBER.value,
                    "extracted_data": extracted
                }
            )
        elif location.get("state") and not location.get("district"):
            # Have state, need district
            question = INTAKE_QUESTIONS["LOCATION_STATE_ONLY"][language].format(
                state=location["state"]
            )
            return AgentResponse.missing_info(
                required_fields=["district"],
                next_question=question,
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.LOCATION.value,
                    "extracted_data": extracted
                }
            )
        else:
            # Need to retry or mark as unknown
            if retry_count >= self.MAX_RETRIES:
                # Mark as unknown and proceed
                location["state"] = location.get("state", "UNKNOWN")
                location["district"] = location.get("district", "UNKNOWN")
                profile["location"] = location
                return AgentResponse.missing_info(
                    required_fields=["name", "age", "gender", "occupation"],
                    next_question=INTAKE_QUESTIONS["PRIMARY_MEMBER"][language],
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.PRIMARY_MEMBER.value,
                    }
                )
            elif intent:
                return AgentResponse.missing_info(
                    required_fields=["state", "district"],
                    next_question=INTAKE_QUESTIONS["LOCATION"][language],
                    data={"profile": profile, "intake_stage": IntakeStage.LOCATION.value}
                )
            else:
                # Retry with clarification
                return AgentResponse.missing_info(
                    required_fields=["state", "district"],
                    next_question=INTAKE_QUESTIONS["CLARIFICATION_GENERIC"][language] + " " + INTAKE_QUESTIONS["LOCATION"][language],
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.LOCATION.value,
                        "retry_count": retry_count + 1
                    }
                )

    def _handle_primary_member_stage(
        self,
        user_message: str,
        profile: Dict[str, Any],
        language: str,
        retry_count: int
    ) -> AgentResponse:
        """Handle primary family member information collection."""
        extra_clauses: List[str] = []
        primary_text = user_message
        if len(re.findall(r"\b\d{1,3}\b", user_message)) >= 2:
            split_clauses = [c.strip() for c in re.split(r"[,;]+|\b(?:and|then|aur)\b|और|तथा", user_message) if c.strip()]
            if len(split_clauses) > 1 and re.search(r"\b\d{1,3}\b", split_clauses[0]):
                primary_text = split_clauses[0]
                extra_clauses = split_clauses[1:]

        extracted = self._extract_member(primary_text, profile, language, is_primary=True)

        family_members = profile.get("family_members", [])

        # Check for partial_member from previous turn and merge with new extraction
        partial_member = profile.get("_partial_member")
        if partial_member:
            # Merge: new extraction takes priority, fall back to partial_member
            for key in ["name", "age", "gender", "occupation", "is_widow", "is_pregnant"]:
                if not extracted.get(key) and partial_member.get(key):
                    extracted[key] = partial_member[key]
            # Clear the partial member from profile
            del profile["_partial_member"]

        # Create primary member entry
        if extracted.get("name") or extracted.get("age") or extracted.get("occupation"):
            member = {
                "name": extracted.get("name", "Primary Member"),
                "age": extracted.get("age"),
                "gender": extracted.get("gender", "male"),
                "relationship": "self",
                "occupation": self._normalize_occupation(extracted.get("occupation"))
            }
            if extracted.get("is_widow"):
                member["is_widow"] = True
            if extracted.get("is_pregnant"):
                member["is_pregnant"] = True

            # Check what's missing
            missing = []
            if not member.get("age"):
                missing.append("age")
            if not member.get("occupation"):
                missing.append("occupation")

            if missing and retry_count < self.MAX_RETRIES:
                # Ask for missing fields
                if "age" in missing:
                    question = INTAKE_QUESTIONS["PRIMARY_MEMBER_AGE"][language]
                elif "occupation" in missing:
                    question = INTAKE_QUESTIONS["PRIMARY_MEMBER_OCCUPATION"][language]
                else:
                    question = INTAKE_QUESTIONS["PRIMARY_MEMBER"][language]

                # Store partial member in profile for next turn
                profile["_partial_member"] = member

                return AgentResponse.missing_info(
                    required_fields=missing,
                    next_question=question,
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.PRIMARY_MEMBER.value,
                        "retry_count": retry_count + 1
                    }
                )

            # Add member (with defaults for missing fields)
            member["age"] = member.get("age") or 0
            member["occupation"] = member.get("occupation") or "unknown"

            # Update or add primary member (preserving OCR-prefilled documents / disability)
            primary_exists = False
            for i, m in enumerate(family_members):
                if m.get("relationship") == "self":
                    merged_self = dict(member)
                    if m.get("documents_held"):
                        merged_self["documents_held"] = list(m["documents_held"])
                    if m.get("disability_percentage") is not None and merged_self.get("disability_percentage") is None:
                        pct = m["disability_percentage"]
                        is_dis = m.get("is_disabled", pct >= 40)
                        merged_self["disability_percentage"] = pct
                        merged_self["is_disabled"] = is_dis
                        merged_self["disability"] = m.get("disability", is_dis)
                    elif (m.get("is_disabled") or m.get("disability")) and not merged_self.get("is_disabled"):
                        merged_self["is_disabled"] = True
                        merged_self["disability"] = True
                    family_members[i] = merged_self
                    primary_exists = True
                    break

            if not primary_exists:
                family_members.insert(0, member)

            for clause in extra_clauses:
                ext_m = self._extract_member(clause, profile, language, is_primary=False)
                if ext_m.get("name") or ext_m.get("age") or ext_m.get("relationship"):
                    extra_member = {
                        "name": ext_m.get("name", f"Member {len(family_members) + 1}"),
                        "age": ext_m.get("age", 0),
                        "gender": ext_m.get("gender", "unknown"),
                        "relationship": ext_m.get("relationship", "other"),
                        "occupation": self._normalize_occupation(ext_m.get("occupation")),
                    }
                    if ext_m.get("is_widow"):
                        extra_member["is_widow"] = True
                    if ext_m.get("is_pregnant"):
                        extra_member["is_pregnant"] = True
                    family_members.append(extra_member)

            profile["family_members"] = family_members

            # Move to other members stage
            return AgentResponse.missing_info(
                required_fields=["other_members"],
                next_question=INTAKE_QUESTIONS["OTHER_MEMBERS"][language],
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                    "extracted_data": extracted
                }
            )
        else:
            # Could not extract, retry
            if retry_count >= self.MAX_RETRIES:
                # Add default primary member and continue
                family_members.append({
                    "name": "Self",
                    "age": 0,
                    "gender": "unknown",
                    "relationship": "self",
                    "occupation": "unknown"
                })
                profile["family_members"] = family_members
                return AgentResponse.missing_info(
                    required_fields=["other_members"],
                    next_question=INTAKE_QUESTIONS["OTHER_MEMBERS"][language],
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                    }
                )
            else:
                return AgentResponse.missing_info(
                    required_fields=["name", "age", "gender", "occupation"],
                    next_question=INTAKE_QUESTIONS["CLARIFICATION_GENERIC"][language] + " " + INTAKE_QUESTIONS["PRIMARY_MEMBER"][language],
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.PRIMARY_MEMBER.value,
                        "retry_count": retry_count + 1
                    }
                )

    def _handle_other_members_stage(
        self,
        user_message: str,
        profile: Dict[str, Any],
        language: str,
        retry_count: int
    ) -> AgentResponse:
        """Handle other family members collection."""
        pending_correction = profile.get("_pending_correction")

        if pending_correction and pending_correction.get("type") == "relationship":
            suggestion = pending_correction.get("value")
            followup_idx = pending_correction.get("member_index")
            members = profile.get("family_members", [])
            member_name = f"Member {followup_idx + 1}" if followup_idx is not None else "Member"
            if isinstance(followup_idx, int) and 0 <= followup_idx < len(members):
                member_name = members[followup_idx].get("name", member_name)

            if self._is_yes(user_message):
                if isinstance(followup_idx, int) and 0 <= followup_idx < len(members):
                    members[followup_idx]["relationship"] = suggestion
                    members[followup_idx]["gender"] = self._infer_gender_from_relationship(suggestion)
                profile.pop("_pending_correction", None)
                profile.pop("_followup_member_index", None)

                followup_result = self._check_members_need_followup(profile, language)
                if followup_result.get("status") == "need_followup":
                    profile["_followup_member_index"] = followup_result.get("followup_member_index")
                    return AgentResponse.missing_info(
                        required_fields=["member_details"],
                        next_question=followup_result["next_question"],
                        data={"profile": profile, "intake_stage": IntakeStage.OTHER_MEMBERS.value}
                    )
                return AgentResponse.missing_info(
                    required_fields=["other_members"],
                    next_question=INTAKE_QUESTIONS["OTHER_MEMBERS_CONTINUE"][language],
                    data={"profile": profile, "intake_stage": IntakeStage.OTHER_MEMBERS.value}
                )

            if self._is_no(user_message):
                profile.pop("_pending_correction", None)
                return AgentResponse.missing_info(
                    required_fields=["member_details"],
                    next_question=(
                        f"Please reply with one of: wife, husband, son, daughter, mother, father "
                        f"(for {member_name})."
                    ) if language == "en" else INTAKE_QUESTIONS["CLARIFICATION_GENERIC"][language],
                    data={"profile": profile, "intake_stage": IntakeStage.OTHER_MEMBERS.value}
                )

            return AgentResponse.missing_info(
                required_fields=["correction_confirm"],
                next_question=INTAKE_QUESTIONS["CORRECTION_CONFIRM_RELATIONSHIP"][language].format(
                    suggestion=suggestion,
                    name=member_name
                ),
                data={"profile": profile, "intake_stage": IntakeStage.OTHER_MEMBERS.value}
            )

        # Handle followup response for member relationship/gender
        followup_idx = profile.get('_followup_member_index')
        if followup_idx is not None:
            relationship = self._extract_relationship_from_text(user_message)
            if relationship:
                members = profile.get('family_members', [])
                if 0 <= followup_idx < len(members):
                    members[followup_idx]['relationship'] = relationship
                    members[followup_idx]['gender'] = self._infer_gender_from_relationship(relationship)
                # Remove the followup index
                del profile['_followup_member_index']
                # Check for more incomplete members
                followup_result = self._check_members_need_followup(profile, language)
                if followup_result.get("status") == "need_followup":
                    profile['_followup_member_index'] = followup_result.get("followup_member_index")
                    return AgentResponse.missing_info(
                        required_fields=["member_details"],
                        next_question=followup_result["next_question"],
                        data={
                            "profile": profile,
                            "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                        }
                    )
                # All member details complete, ask if there are more members
                return AgentResponse.missing_info(
                    required_fields=["other_members"],
                    next_question=INTAKE_QUESTIONS["OTHER_MEMBERS_CONTINUE"][language],
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                    }
                )
            suggestion = self._suggest_relationship(user_message)
            if suggestion:
                profile["_pending_correction"] = {
                    "type": "relationship",
                    "value": suggestion,
                    "member_index": followup_idx
                }
                members = profile.get("family_members", [])
                member_name = f"Member {followup_idx + 1}"
                if 0 <= followup_idx < len(members):
                    member_name = members[followup_idx].get("name", member_name)
                return AgentResponse.missing_info(
                    required_fields=["correction_confirm"],
                    next_question=INTAKE_QUESTIONS["CORRECTION_CONFIRM_RELATIONSHIP"][language].format(
                        suggestion=suggestion,
                        name=member_name
                    ),
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                    }
                )
            # Invalid relationship reply: re-ask for the same member instead of creating a new member
            members = profile.get('family_members', [])
            member_name = f"Member {followup_idx + 1}"
            if 0 <= followup_idx < len(members):
                member_name = members[followup_idx].get("name", member_name)
            return AgentResponse.missing_info(
                required_fields=["member_details"],
                next_question=(
                    f"Please reply with one of: wife, husband, son, daughter, mother, father "
                    f"(for {member_name})."
                ) if language == "en" else INTAKE_QUESTIONS["CLARIFICATION_GENERIC"][language],
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                }
            )

        # Check if user indicates no more members
        if self._indicates_no_more(user_message):
            # Check if any members need follow-up before moving to household
            followup_result = self._check_members_need_followup(profile, language)
            if followup_result.get("status") == "need_followup":
                profile['_followup_member_index'] = followup_result.get("followup_member_index")
                return AgentResponse.missing_info(
                    required_fields=["member_details"],
                    next_question=followup_result["next_question"],
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                    }
                )
            # Move to household stage
            return AgentResponse.missing_info(
                required_fields=["total_annual_income"],
                next_question=INTAKE_QUESTIONS["HOUSEHOLD_INCOME_ONLY"][language],
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.HOUSEHOLD.value,
                }
            )

        # Check if input has multiple lines or multiple age/member clauses separated by comma/semicolon/'and'/'और'
        lines = user_message.strip().split('\n')
        if len(lines) == 1 and len(re.findall(r'\b\d{1,3}\b', user_message)) >= 2:
            split_clauses = [c.strip() for c in re.split(r"[,;]+|\b(?:and|then|aur)\b|और|तथा", user_message) if c.strip()]
            if len(split_clauses) > 1:
                lines = split_clauses
        if len(lines) > 1:
            # Process each line as a separate family member
            family_members = profile.get("family_members", [])
            members_added = 0

            for line in lines:
                line = line.strip()
                if line:
                    member_data = self._extract_member(line, profile, language, is_primary=False)
                    if member_data.get("name") or member_data.get("age") or member_data.get("relationship"):
                        member = {
                            "name": member_data.get("name", f"Member {len(family_members) + 1}"),
                            "age": member_data.get("age", 0),
                            "gender": member_data.get("gender", "unknown"),
                            "relationship": member_data.get("relationship", "other"),
                            "occupation": self._normalize_occupation(member_data.get("occupation"))
                        }
                        if member_data.get("is_widow"):
                            member["is_widow"] = True
                        if member_data.get("is_pregnant"):
                            member["is_pregnant"] = True
                        family_members.append(member)
                        members_added += 1

            profile["family_members"] = family_members

            if members_added > 0:
                # Check if any members need follow-up for missing info
                followup_result = self._check_members_need_followup(profile, language)
                if followup_result.get("status") == "need_followup":
                    profile['_followup_member_index'] = followup_result.get("followup_member_index")
                    return AgentResponse.missing_info(
                        required_fields=["member_details"],
                        next_question=followup_result["next_question"],
                        data={
                            "profile": profile,
                            "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                        }
                    )

                # Ask for more members or move on
                return AgentResponse.missing_info(
                    required_fields=["other_members"],
                    next_question=INTAKE_QUESTIONS["OTHER_MEMBERS_CONTINUE"][language],
                    data={
                        "profile": profile,
                        "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                        "extracted_data": {"members_added": members_added}
                    }
                )

        # Try to extract member information (single line)
        extracted = self._extract_member(user_message, profile, language, is_primary=False)

        if extracted.get("name") or extracted.get("age") or extracted.get("relationship"):
            family_members = profile.get("family_members", [])

            member = {
                "name": extracted.get("name", f"Member {len(family_members) + 1}"),
                "age": extracted.get("age", 0),
                "gender": extracted.get("gender", "unknown"),
                "relationship": extracted.get("relationship", "other"),
                "occupation": self._normalize_occupation(extracted.get("occupation"))
            }
            if extracted.get("is_widow"):
                member["is_widow"] = True
            if extracted.get("is_pregnant"):
                member["is_pregnant"] = True

            family_members.append(member)
            profile["family_members"] = family_members

            # Ask for more members
            return AgentResponse.missing_info(
                required_fields=["other_members"],
                next_question=INTAKE_QUESTIONS["OTHER_MEMBERS_CONTINUE"][language],
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.OTHER_MEMBERS.value,
                    "extracted_data": extracted
                }
            )
        else:
            # Could not extract, assume no more members
            return AgentResponse.missing_info(
                required_fields=["total_annual_income"],
                next_question=INTAKE_QUESTIONS["HOUSEHOLD_INCOME_ONLY"][language],
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.HOUSEHOLD.value,
                }
            )

    def _handle_household_stage(
        self,
        user_message: str,
        profile: Dict[str, Any],
        language: str,
        retry_count: int
    ) -> AgentResponse:
        """Handle household information collection."""
        household = profile.get("household", {})
        asked_field = next(iter(self._missing_household_fields(household)), None)

        if asked_field == "has_bank_account":
            if self._is_yes(user_message) or re.search(r"\b(yes|haan|han|ho|hai|aahe)\b", user_message.lower()):
                household["has_bank_account"] = True
            elif self._is_no(user_message) or re.search(r"\b(no|nahi|nahin|nahi hai|nahiye)\b", user_message.lower()):
                household["has_bank_account"] = False
            else:
                household["has_bank_account"] = "UNKNOWN"
            extracted = {"has_bank_account": household["has_bank_account"]}
        elif asked_field == "special_situations":
            household["special_situations"] = self._apply_special_situations(user_message, profile)
            extracted = {"special_situations": household["special_situations"]}
        else:
            extracted = self._extract_household(user_message, profile, language, current_field=asked_field)

        # Update household from extracted data. An answer may fill other empty
        # fields too, but only the question being asked can overwrite a value
        # (so "2 acres" can never change the income given earlier).
        def can_set(field: str) -> bool:
            return field == asked_field or household.get(field) in (None, "")

        if extracted.get("total_annual_income") is not None and can_set("total_annual_income"):
            household["total_annual_income"] = extracted["total_annual_income"]
        if extracted.get("land_acres") is not None and can_set("land_acres"):
            household["land_acres"] = extracted["land_acres"]
        if extracted.get("housing_type") and can_set("housing_type"):
            household["housing_type"] = extracted["housing_type"]
        if extracted.get("caste_category") and can_set("caste_category"):
            household["caste_category"] = extracted["caste_category"]
        if extracted.get("ration_card_type") and can_set("ration_card_type"):
            household["ration_card_type"] = self._normalize_ration_card(extracted["ration_card_type"])

        # Keep canonical nested structure expected by some scheme rules
        assets = household.get("assets", {})
        if household.get("land_acres") is not None:
            assets["land_acres"] = household["land_acres"]
        if household.get("housing_type"):
            assets["housing_type"] = household["housing_type"]
            if household["housing_type"] in ("kutcha", "homeless"):
                assets.setdefault("owns_house", False)
        if extracted.get("owns_house") is not None:
            assets["owns_house"] = extracted["owns_house"]
        if assets:
            household["assets"] = assets

        profile["household"] = household

        # One-by-one intake: determine next missing household field.
        missing_fields = self._missing_household_fields(household)

        if not missing_fields:
            return AgentResponse.success(
                data={
                    "profile": profile,
                    "intake_stage": IntakeStage.COMPLETE.value,
                    "extracted_data": extracted
                },
                message="Profile collection complete"
            )

        current_field = missing_fields[0]
        if self._indicates_skip(user_message) and current_field in {"housing_type", "caste_category"}:
            household[current_field] = "UNKNOWN"
            profile["household"] = household
            missing_fields = self._missing_household_fields(household)
            if not missing_fields:
                return AgentResponse.success(
                    data={"profile": profile, "intake_stage": IntakeStage.COMPLETE.value},
                    message="Profile collection complete"
                )
            current_field = missing_fields[0]

        if current_field == "total_annual_income" and retry_count >= self.MAX_RETRIES:
            household["total_annual_income"] = 0
            profile["household"] = household
            missing_fields = self._missing_household_fields(household)
            if not missing_fields:
                return AgentResponse.success(
                    data={"profile": profile, "intake_stage": IntakeStage.COMPLETE.value},
                    message="Profile collection complete (income unknown)"
                )
            current_field = missing_fields[0]

        return AgentResponse.missing_info(
            required_fields=[current_field],
            next_question=self._household_question_for_field(current_field, language, profile),
            data={
                "profile": profile,
                "intake_stage": IntakeStage.HOUSEHOLD.value,
                "retry_count": retry_count + (1 if extracted.get(current_field) is None else 0)
            }
        )

    # -------------------------
    # Extraction Helper Methods
    # -------------------------

    def _detect_language(self, user_message: str) -> Dict[str, Any]:
        """Detect language from user response."""
        message_lower = user_message.lower().strip()

        # Check for explicit mentions
        if any(w in message_lower for w in ["hindi", "हिंदी", "हिन्दी"]):
            return {"detected_language": "hi", "confidence": 1.0, "user_explicit_choice": True}
        if any(w in message_lower for w in ["marathi", "मराठी"]):
            return {"detected_language": "mr", "confidence": 1.0, "user_explicit_choice": True}
        if any(w in message_lower for w in ["english", "अंग्रेजी", "इंग्लिश"]):
            return {"detected_language": "en", "confidence": 1.0, "user_explicit_choice": True}

        # Check script (Devanagari = Hindi/Marathi)
        if re.search(r'[\u0900-\u097F]', user_message):
            # Has Devanagari characters - could be Hindi or Marathi
            # Default to Hindi for Devanagari
            return {"detected_language": "hi", "confidence": 0.7, "user_explicit_choice": False}

        # Default to English
        return {"detected_language": "en", "confidence": 0.5, "user_explicit_choice": False}

    def _extract_location(
        self,
        user_message: str,
        profile: Dict[str, Any],
        language: str
    ) -> Dict[str, Any]:
        """Extract location information from user message."""
        extracted = {}
        message_lower = user_message.lower()
        location = profile.get("location", {})

        # Try to extract state. Latin keys must match as whole words, so
        # abbreviations like "ts"/"up"/"mp" don't fire inside "benefits"/"pickup".
        for key, value in STATE_MAPPING.items():
            if key.isascii():
                found = re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", message_lower)
            else:
                found = key in message_lower
            if found:
                extracted["state"] = value
                break

        loc_area_words = {
            "rural", "urban", "village", "city", "town", "gaon", "gramin", "gaav", "dehat",
            "shehar", "shahari", "shahri", "dpiit", "udyam", "neither", "both",
            "registered", "reg", "startup", "years", "year", "yr", "rs", "inr",
            "only", "company", "llp", "pvt", "private", "limited", "india",
            "mein", "me", "main", "mai", "ke", "ka", "ki", "ko", "se", "pe", "par",
            "rehta", "rehti", "rehte", "hoon", "hu", "hai", "hain",
            "in", "and", "from", "of", "the", "a", "is", "are",
            "state", "zila", "jila", "district", "tehsil", "taluka", "block", "mera", "meri", "mere",
        }

        # Extract district from comma-separated location ("State, District" or "District, State")
        parts = [p.strip() for p in re.split(r"[,\n]", user_message) if p.strip()]
        if len(parts) >= 2 and not extracted.get("district"):
            first_part = parts[0].lower().strip(" .")
            second_part = parts[1].lower().strip(" .")
            if first_part in STATE_MAPPING:
                cand_tokens = [w for w in parts[1].strip(" .").split() if w.lower() not in loc_area_words and w.lower() not in STATE_MAPPING]
                if cand_tokens:
                    extracted["district"] = " ".join(cand_tokens[:2])
            elif second_part in STATE_MAPPING and not any(w in first_part for w in ("startup", "llp", "pvt", "company")):
                extracted["district"] = parts[0].strip(" .")

        # Resolve known cities/districts directly inside the sentence BEFORE weak word-after-state guesses
        if not extracted.get("district") or not extracted.get("state"):
            for city_key, inferred_state in CITY_TO_STATE.items():
                if city_key.isascii():
                    found_city = re.search(rf"(?<![a-z0-9]){re.escape(city_key)}(?![a-z0-9])", message_lower)
                else:
                    found_city = city_key in message_lower
                if found_city:
                    extracted.setdefault("district", city_key.title())
                    extracted.setdefault("state", inferred_state)
                    break

        # Extract district (heuristic: word after state token)
        words = user_message.split()
        for i, word in enumerate(words):
            cleaned_word = word.lower().strip(",. ")
            # Skip if it's a state name
            if cleaned_word in STATE_MAPPING:
                # Next word might be district
                if not extracted.get("district") and i + 1 < len(words):
                    cand = words[i + 1].strip(",. ")
                    if cand.lower() not in loc_area_words and not cand.isdigit() and len(cand) > 1:
                        extracted["district"] = cand
                continue

        # Check for rural/urban (English, Hinglish, Devanagari)
        rural_flag = self._detect_is_rural(user_message)
        if rural_flag is not None:
            extracted["is_rural"] = rural_flag

        # Clean grammatical phrase extraction for ANY city/district (English or Hinglish)
        # e.g., "I live in Jaipur", "from Kekri", "my city is Sikar", "Jaipur mein rehta hoon"
        if not extracted.get("district"):
            phrase_patterns = [
                r"\b(?:live in|living in|stay in|staying in|located in|based in|from|city is|district is|town is)\s+([a-zA-Z][a-zA-Z\s-]{1,35})",
                r"\b([a-zA-Z][a-zA-Z-]{1,25})\s+(?:mein rehta|mein rehti|me rehta|me rehti|se hoon|se hu|city|district)\b",
            ]
            stop_tail = {
                "and", "in", "state", "rural", "urban", "area", "district", "city", "is", "india",
                "village", "gaon", "gaav", "gramin", "shehar", "shahari", "town", "zila", "jila",
                "mein", "me", "main", "mai", "rehta", "rehti", "rehte", "hoon", "hu", "hai", "se", "from", "i", "am", "live",
            }
            for pat in phrase_patterns:
                m = re.search(pat, user_message, re.I)
                if m:
                    words_cand = []
                    for w in m.group(1).strip(" ,.").split():
                        wl = w.lower()
                        if wl in stop_tail or wl in STATE_MAPPING:
                            break
                        words_cand.append(w)
                    cand = " ".join(words_cand[:2]).strip(" ,.")
                    if cand:
                        extracted["district"] = cand.title()
                        break

        # Also check known cities/districts directly inside the sentence to resolve city + state
        if not extracted.get("district") or not extracted.get("state"):
            for city_key, inferred_state in CITY_TO_STATE.items():
                if re.search(rf"(?<![a-z0-9]){re.escape(city_key)}(?![a-z0-9])", message_lower):
                    extracted.setdefault("district", city_key.title())
                    extracted.setdefault("state", inferred_state)
                    break

        # If state was ALREADY known from an earlier turn and user replies with their district (strip conversational fillers)
        district_missing = not location.get("district")
        had_prior_state = bool(location.get("state"))
        if district_missing and had_prior_state and not extracted.get("district"):
            cleaned_msg = re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z\s-]", " ", user_message)).strip()
            filler_tokens = loc_area_words | {
                "i", "am", "im", "live", "living", "stay", "staying", "located", "based", "in", "from", "at",
                "my", "our", "the", "a", "an", "is", "are", "this", "that", "here", "there", "currently", "we",
                "place", "yes", "no", "ok", "n", "y", "ha", "haan", "nahi",
            }
            tokens = [t for t in cleaned_msg.split() if t.lower() not in filler_tokens and t.lower() not in STATE_MAPPING]
            if tokens and len(tokens) <= 4:
                extracted["district"] = " ".join(tokens[:2]).title()

        # Infer state from district if district was found first
        if extracted.get("district") and not extracted.get("state") and not location.get("state"):
            inferred = CITY_TO_STATE.get(extracted["district"].lower())
            if inferred:
                extracted["state"] = inferred

        # Speech recognition can garble state names ("मद्हिएप रदेश"): fuzzy-match leftover Devanagari
        if not extracted.get("state") and not location.get("state"):
            fuzzy = self._fuzzy_state(user_message)
            if fuzzy:
                state_name, segment_index, parts_list = fuzzy
                extracted["state"] = state_name
                if not extracted.get("district") and segment_index + 1 < len(parts_list):
                    extracted["district"] = parts_list[segment_index + 1].strip(" .")

        # If either field is still missing after combining with existing profile, use LLM fallback
        effective_state = extracted.get("state") or location.get("state")
        effective_district = extracted.get("district") or location.get("district")
        if not effective_state or not effective_district:
            try:
                llm_result = invoke_with_json_output(
                    prompt=INTAKE_EXTRACTION_PROMPT.format(
                        field_type="location (state, district, rural/urban)",
                        user_input=user_message,
                        language=language,
                        current_profile=json.dumps(profile),
                        intake_stage="LOCATION"
                    ),
                    temperature=0.2
                )
                if llm_result.get("extracted"):
                    extracted.update(llm_result["extracted"])
            except Exception as e:
                logger.warning(f"LLM extraction failed: {e}")

        return extracted

    def _extract_member(
        self,
        user_message: str,
        profile: Dict[str, Any],
        language: str,
        is_primary: bool = False
    ) -> Dict[str, Any]:
        """Extract family member information from user message."""
        extracted = {}

        # Extract age (numbers in range 0-120)
        age_match = re.search(r'\b(\d{1,3})\b', user_message)
        if age_match:
            age = int(age_match.group(1))
            if 0 <= age <= 120:
                extracted["age"] = age

        # Extract gender (check female before male with word boundaries so 'female'/'woman' never match 'male'/'man')
        message_lower = user_message.lower()
        if re.search(r"\b(female|woman|women|girl|lady|mahila|aurat|ladki|stri|rehti|karti)\b|महिला|औरत|स्त्री|लड़की|विधवा|रहती|करती", message_lower):
            extracted["gender"] = "female"
        elif re.search(r"\b(male|man|men|boy|gentleman|purush|aadmi|ladka|rehta)\b|पुरुष|आदमी|लड़का|रहता", message_lower):
            extracted["gender"] = "male"

        # Check negated work phrases first so "koi kaam nahi" / "kaam nahi karti" never hits positive "kaam" -> employed
        if re.search(
            r"\b(?:koi\s+(?:kaam|rozgar)\s+nahi|kuch\s+kaam\s+nahi|kaam\s+nahi(?:\s+kart[ia])?|berozgar|unemployed|no\s+(?:work|job))\b"
            r"|कोई\s+(?:काम|रोजगार)\s+नहीं|काम\s+नहीं|बेरोजगार",
            message_lower,
        ):
            extracted["occupation"] = "unemployed"
        else:
            # Extract occupation (longest match with word boundaries so 'unemployed' never matches 'employed')
            for key, value in sorted(OCCUPATION_MAPPING.items(), key=lambda kv: -len(kv[0])):
                matched = (
                    re.search(rf"(?<!\w){re.escape(key)}(?!\w)", message_lower)
                    if key.isascii()
                    else key in message_lower
                )
                if matched:
                    extracted["occupation"] = value
                    break

        # Extract relationship (for non-primary members) — support English, Roman Hindi & Devanagari
        if not is_primary:
            if re.search(r"\b(wife|patni|biwi)\b|पत्नी|बायको", message_lower):
                extracted["relationship"] = "spouse"
                extracted["gender"] = "female"
            elif re.search(r"\b(husband|pati)\b|पति|पती|नवरा", message_lower):
                extracted["relationship"] = "spouse"
                extracted["gender"] = "male"
            elif re.search(r"\b(son|beta|ladka)\b|बेटा|मुलगा", message_lower):
                extracted["relationship"] = "child"
                extracted["gender"] = "male"
            elif re.search(r"\b(daughter|beti|ladki)\b|बेटी|मुलगी", message_lower):
                extracted["relationship"] = "child"
                extracted["gender"] = "female"
            elif re.search(r"\b(grandmother|dadi|nani|aaji)\b|दादी|नानी|आजी", message_lower):
                extracted["relationship"] = "grandparent"
                extracted["gender"] = "female"
            elif re.search(r"\b(grandfather|dada|nana|ajoba)\b|दादा|नाना|आजोबा", message_lower):
                extracted["relationship"] = "grandparent"
                extracted["gender"] = "male"
            elif re.search(r"\b(father|papa|pita|baap)\b|पिता|वडील", message_lower):
                extracted["relationship"] = "parent"
                extracted["gender"] = "male"
            elif re.search(r"\b(mother|maa|mata|amma)\b|माँ|माता|आई", message_lower):
                extracted["relationship"] = "parent"
                extracted["gender"] = "female"
            elif re.search(r"\b(brother|bhai)\b|भाई|भाऊ", message_lower):
                extracted["relationship"] = "sibling"
                extracted["gender"] = "male"
            elif re.search(r"\b(sister|behen|didi)\b|बहन|बहीण", message_lower):
                extracted["relationship"] = "sibling"
                extracted["gender"] = "female"
            elif "spouse" in message_lower:
                extracted["relationship"] = "spouse"
                head_g = next((m.get("gender") for m in (profile.get("family_members") or []) if m.get("relationship") == "self"), None)
                if head_g == "female":
                    extracted["gender"] = "male"
                elif head_g == "male":
                    extracted["gender"] = "female"
            elif any(w in message_lower for w in ["child", "baccha", "bachcha"]):
                extracted["relationship"] = "child"

        if self._has_widow_phrase(message_lower):
            extracted["is_widow"] = True
            if is_primary or not extracted.get("relationship"):
                extracted.setdefault("gender", "female")
        if any(w in message_lower for w in ("pregnant", "गरोदर", "गर्भवती", "garbhvati", "garodar")):
            extracted["is_pregnant"] = True

        # Try to extract name (first word that looks like a name)
        # Exclude common words that are often confused with names
        EXCLUDED_NAMES = {
            "no", "yes", "ok", "done", "next", "skip", "none", "nahi", "bas", "haan", "ji",
            "hi", "hello", "main", "mai", "mein", "me", "mera", "meri", "mere", "mujhe", "hum", "ham",
            "naam", "name", "hai", "hain", "hoon", "hu", "umar", "saal", "death", "regular", "income",
            "koi", "kuch", "sab", "sarkar", "madad", "yahan", "wahan", "gaon", "rehti", "rehta",
            "साल", "वर्ष", "उम्र", "पुरुष", "महिला", "विधवा", "दिव्यांग", "छात्र", "छात्रा", "और",
        }
        # Also exclude relationship keywords
        RELATIONSHIP_KEYWORDS = {"wife", "husband", "spouse", "son", "daughter", "mother", "father", "sister", "brother",
                                 "grandmother", "grandfather", "dadi", "nani", "dada", "nana",
                                 "patni", "pati", "beta", "beti", "maa", "mata", "papa", "pita", "bhai", "behen",
                                 "ladka", "ladki", "baccha", "bachcha", "child",
                                 "माँ", "माता", "पिता", "पत्नी", "पति", "पती", "नवरा", "बायको", "बेटा", "बेटी", "भाई", "बहन", "मुलगा", "मुलगी", "वडील", "आई", "भाऊ", "बहीण", "दादी", "नानी", "दादा", "नाना", "आजी", "आजोबा"}

        words = user_message.split()

        # First, try the first word as name (handles lowercase names like "sunita 52")
        if words and not extracted.get("name"):
            first_word = words[0].strip(",.")
            first_word_lower = first_word.lower()
            if (first_word and
                len(first_word) > 1 and
                not first_word.isdigit() and
                first_word_lower not in EXCLUDED_NAMES and
                first_word_lower not in OCCUPATION_MAPPING and
                first_word_lower not in STATE_MAPPING and
                first_word_lower not in RELATIONSHIP_KEYWORDS):
                extracted["name"] = first_word.capitalize()

        # Fallback: check for any capitalized word in the message
        if not extracted.get("name"):
            for word in words:
                clean_word = word.strip(",.")
                if clean_word and clean_word[0].isupper() and len(clean_word) > 1:
                    if (clean_word.lower() not in OCCUPATION_MAPPING and
                        clean_word.lower() not in STATE_MAPPING and
                        clean_word.lower() not in EXCLUDED_NAMES and
                        clean_word.lower() not in RELATIONSHIP_KEYWORDS):
                        extracted["name"] = clean_word
                        break

        # If we couldn't extract much, use LLM
        if not extracted.get("age") and not extracted.get("occupation"):
            try:
                field_type = "primary family member (name, age, gender, occupation)" if is_primary else "family member (name, age, relationship, occupation)"
                llm_result = invoke_with_json_output(
                    prompt=INTAKE_EXTRACTION_PROMPT.format(
                        field_type=field_type,
                        user_input=user_message,
                        language=language,
                        current_profile=json.dumps(profile),
                        intake_stage="PRIMARY_MEMBER" if is_primary else "OTHER_MEMBERS"
                    ),
                    temperature=0.2
                )
                if llm_result.get("extracted"):
                    extracted.update(llm_result["extracted"])
            except Exception as e:
                logger.warning(f"LLM extraction failed: {e}")

        return extracted

    def _extract_household(
        self,
        user_message: str,
        profile: Dict[str, Any],
        language: str,
        current_field: Optional[str] = None
    ) -> Dict[str, Any]:
        """Extract household information from user message."""
        extracted = {}
        message_lower = user_message.lower()
        is_bare_negative = message_lower.strip(" .!") in self.NEGATIVE_ANSWERS

        # Extract income (look for numbers)
        income = self._extract_amount(user_message)
        if income is not None:
            extracted["total_annual_income"] = income

        # Extract land acres
        land_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:acre|acres|एकड़|एकर)', message_lower)
        if land_match:
            extracted["land_acres"] = float(land_match.group(1))

        # Extract land in hectares and convert to acres
        hectare_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:hectare|hectares|ha)\b', message_lower)
        if hectare_match:
            hectares = float(hectare_match.group(1))
            extracted["land_acres"] = round(hectares * 2.47105, 2)

        # Extract land in bigha and convert to acres (~0.625 acre pucka bigha)
        bigha_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:bigha|बीघा)\b', message_lower)
        if bigha_match and extracted.get("land_acres") is None:
            bighas = float(bigha_match.group(1))
            extracted["land_acres"] = round(bighas * 0.625, 2)

        # Check for no land (a bare "no" or "0" only counts when we asked about land)
        if any(w in message_lower for w in ["no land", "zameen nahi", "jamin nahi", "0 acre"]) or (
            (is_bare_negative or message_lower.strip(" .!") == "0") and current_field == "land_acres"
        ):
            extracted["land_acres"] = 0

        # Extract ration card type (word match, so "no" inside "no land" is ignored)
        for key, value in RATION_CARD_MAPPING.items():
            if key in self.NEGATIVE_ANSWERS and current_field != "ration_card_type":
                continue
            if re.search(rf"(?<!\w){re.escape(key)}(?!\w)", message_lower):
                extracted["ration_card_type"] = value
                break

        # Extract housing type & rented ownership hint
        for key, value in HOUSING_TYPE_MAPPING.items():
            if key in message_lower:
                extracted["housing_type"] = value
                break
        if any(w in message_lower for w in ("rented", "rent", "tenant", "kiraye", "किराए", "किराये")):
            extracted["owns_house"] = False
            extracted.setdefault("housing_type", "semi_pucca")

        # Extract caste category
        for key, value in CASTE_CATEGORY_MAPPING.items():
            if re.search(rf"(?<!\w){re.escape(key)}(?!\w)", message_lower):
                extracted["caste_category"] = value
                break

        # Ask the LLM only when the answer to the current question wasn't understood
        target = current_field or "total_annual_income"
        if target in ("total_annual_income", "land_acres", "ration_card_type", "housing_type", "caste_category") \
                and extracted.get(target) is None and not is_bare_negative:
            try:
                llm_result = invoke_with_json_output(
                    prompt=INTAKE_EXTRACTION_PROMPT.format(
                        field_type="household information (annual income, land in acres/hectares, ration card type, housing type, caste category)",
                        user_input=user_message,
                        language=language,
                        current_profile=json.dumps(profile),
                        intake_stage="HOUSEHOLD"
                    ),
                    temperature=0.2
                )
                if llm_result.get("extracted"):
                    extracted.update(llm_result["extracted"])
            except Exception as e:
                logger.warning(f"LLM extraction failed: {e}")

        return extracted

    def _extract_amount(self, text: str) -> Optional[int]:
        """Extract monetary amount from text, handling Indian number words and zero-income phrases."""
        text_lower = text.lower()
        if self._has_zero_income(text):
            return 0

        # Look for patterns like "80000", "80,000", "80k", "80 thousand"
        # Pattern 1: Comma-grouped numbers (Indian 12,00,000 or standard 1,200,000) or full ungrouped numbers
        match = re.search(r'(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)', text)
        if match:
            num_str = match.group(1).replace(",", "")
            try:
                num = float(num_str)

                # Check for multipliers after the number
                rest_of_text = text_lower[match.end():][:15]
                # Whole-word units only ("acres" must not read as "cr")
                if re.match(r"\s*(lakhs?|lacs?|लाख)\b", rest_of_text):
                    return int(num * 100000)
                elif re.match(r"\s*(thousand|hazaa?r|हजार|k)\b", rest_of_text):
                    return int(num * 1000)
                elif re.match(r"\s*(crores?|cr|करोड़)\b", rest_of_text):
                    return int(num * 10000000)
                elif re.match(r"\s*(acres?|ekad|एकड़|hectares?|bigha|years?|yrs?|saal|sal|साल|वर्ष|%|percent)\b", rest_of_text):
                    return None  # a land, age, or percentage value, not income
                else:
                    # If small number without multiplier, might be in lakhs if context suggests
                    if num < 10:
                        return int(num * 100000)  # Assume lakhs
                    elif num < 1000:
                        return int(num * 1000)  # Assume thousands
                    else:
                        return int(num)
            except ValueError:
                pass

        # Check for number words
        for word, value in NUMBER_WORDS.items():
            if word in text_lower:
                # This is a simplified approach - would need more logic for complex expressions
                return value

        return None

    def _indicates_no_more(self, text: str) -> bool:
        """Check if user indicates no more family members."""
        if _says_done(text):
            return True
        text_lower = text.lower()
        no_more_phrases = [
            "no more", "no one", "nobody", "none",
            "that's all", "thats all", "that is all", "all done",
            "bas", "bas itne", "bas itna", "itne hi", "itna hi",
            "nahi", "nahi hai", "aur koi nahi", "koi aur nahi",
            "bas evdhe", "nahiye", "aankhi kon nahi",
            "बस इतना ही", "बस एवढेच", "कोणी नाही", "आणखी कोणी नाही",
        ]
        return any(phrase in text_lower for phrase in no_more_phrases)

    def _check_members_need_followup(self, profile: Dict[str, Any], language: str) -> Dict[str, Any]:
        """Check if any family members need follow-up for missing info."""
        family = profile.get("family_members", [])
        incomplete = []

        for i, m in enumerate(family):
            # Skip primary member (relationship == "self")
            if m.get("relationship") == "self":
                continue
            # Check for incomplete info
            if m.get("relationship") == "other" or m.get("gender") == "unknown":
                incomplete.append((i, m.get("name", f"Member {i+1}")))

        if incomplete:
            idx, name = incomplete[0]
            # Generate question based on language
            if language == "hi":
                question = f"{name} के लिए, कृपया बताएं: यह व्यक्ति आपकी/आपके पत्नी/पति/बेटा/बेटी/माता/पिता में से कौन है?"
            elif language == "mr":
                question = f"{name} साठी, कृपया सांगा: ही व्यक्ती तुमची पत्नी/पती/मुलगा/मुलगी/आई/वडील कोण आहे?"
            else:
                question = f"For {name}, please specify: Is this person your wife/husband/son/daughter/mother/father?"
            return {
                "status": "need_followup",
                "next_question": question,
                "followup_member_index": idx
            }

        return {"status": "complete"}

    def _missing_household_fields(self, household: Dict[str, Any]) -> List[str]:
        """Return household fields still missing in intended capture order."""
        missing: List[str] = []
        for field in self.HOUSEHOLD_FIELD_ORDER:
            value = household.get(field)
            if value is None or value == "":
                missing.append(field)
        return missing

    def _household_question_for_field(self, field: str, language: str, profile: Optional[Dict[str, Any]] = None) -> str:
        """Get one-by-one household question for a specific field."""
        # Don't ask about students again when a student was already named
        if field == "special_situations" and any(
            m.get("occupation") == "student" for m in (profile or {}).get("family_members", [])
        ):
            return INTAKE_QUESTIONS["HOUSEHOLD_SPECIAL_NO_STUDENT"][language]
        mapping = {
            "total_annual_income": "HOUSEHOLD_INCOME_ONLY",
            "land_acres": "HOUSEHOLD_LAND_ONLY",
            "ration_card_type": "HOUSEHOLD_RATION_ONLY",
            "housing_type": "HOUSEHOLD_HOUSING_ONLY",
            "caste_category": "HOUSEHOLD_CASTE_ONLY",
            "has_bank_account": "HOUSEHOLD_BANK_ONLY",
            "special_situations": "HOUSEHOLD_SPECIAL_ONLY",
        }
        key = mapping.get(field, "HOUSEHOLD_INCOME_ONLY")
        return INTAKE_QUESTIONS[key][language]

    # Keywords for the "special situations" question (English, Hinglish, Hindi, Marathi)
    SITUATION_KEYWORDS = {
        "pregnant": ["pregnant", "pregnancy", "expecting", "garbhvati", "garbhavati", "pet se", "गर्भवती", "गरोदर"],
        "widow": list(_WIDOW_PHRASES),
        "disabled": ["disab", "handicap", "viklang", "divyang", "apang", "विकलांग", "दिव्यांग", "अपंग"],
        "student": ["student", "studying", "school", "college", "padh", "vidyarthi", "class", "kaksha",
                    "postgraduate", "post graduate", "post-graduate", "masters", "phd", "mba", "graduate",
                    "विद्यार्थी", "छात्र", "छात्रा", "पढ़", "कक्षा", "शिक्षण"],
    }

    RELATION_KEYWORDS = [
        (["wife", "patni", "biwi", "bayko", "पत्नी", "बायको"], "spouse", "female"),
        (["husband", "pati", "navra", "पति", "पती", "नवरा"], "spouse", "male"),
        (["daughter", "beti", "mulgi", "बेटी", "मुलगी"], "child", "female"),
        (["son", "beta", "mulga", "बेटा", "मुलगा"], "child", "male"),
        (["grandmother", "dadi", "nani", "aaji", "दादी", "नानी", "आजी"], "grandparent", "female"),
        (["grandfather", "dada", "nana", "ajoba", "दादा", "नाना", "आजोबा"], "grandparent", "male"),
        (["mother", "maa", "mata", "aai", "माँ", "माता", "आई"], "parent", "female"),
        (["father", "papa", "pita", "baba", "पिता", "वडील"], "parent", "male"),
        (["sister", "behen", "बहन", "बहीण"], "sibling", "female"),
        (["brother", "bhai", "भाई", "भाऊ"], "sibling", "male"),
        (["myself", "me ", "i am", "main ", "mi ", "मैं", "मी "], "self", None),
    ]

    # Spoken numbers in English / romanized Hindi ("one acre", "two and a half lakh", "dhai lakh")
    _EN_UNITS = {
        "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
        "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    }
    _EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
    _ROMAN_HI = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "saat": 7,
                 "aath": 8, "nau": 9, "das": 10, "bees": 20, "pachaas": 50, "dedh": 1.5, "dhai": 2.5, "aadha": 0.5}
    _NUMBER_UNITS = r"(?:acres?|ekad|bigha|hectares?|lakhs?|lacs?|thousand|hazaa?r|crores?|years?|yrs|saal|sal)\b"

    def _number_words_to_digits(self, text: str) -> str:
        """
        Convert spoken number words to digits when they come with a unit
        (acre, lakh, thousand, years...) or are the whole answer.
        "One acre of land" -> "1 acre of land"; "two and a half lakh" -> "2.5 lakh".
        """
        if not text:
            return text
        words = "|".join(sorted(list(self._EN_UNITS) + list(self._EN_TENS) + ["hundred", "half", "a"], key=len, reverse=True))
        phrase = rf"\b((?:(?:{words}|and)[\s-]+)*(?:{words}))\b"

        def value_of(phrase_text: str) -> Optional[float]:
            tokens = [t for t in re.split(r"[\s-]+", phrase_text.lower()) if t]
            total, current, seen = 0.0, 0.0, False
            for i, tok in enumerate(tokens):
                if tok in self._EN_UNITS:
                    current += self._EN_UNITS[tok]; seen = True
                elif tok in self._EN_TENS:
                    current += self._EN_TENS[tok]; seen = True
                elif tok == "hundred":
                    current = (current or 1) * 100; seen = True
                elif tok == "half":
                    current += 0.5; seen = True
                elif tok in ("and", "a"):
                    continue
            total += current
            return total if seen else None

        def replace(match: "re.Match") -> str:
            value = value_of(match.group(1))
            if value is None:
                return match.group(0)
            digits = str(int(value)) if float(value).is_integer() else str(value)
            return digits

        stripped = text.strip(" .!?").lower()
        whole = re.fullmatch(phrase, stripped)
        if whole and value_of(whole.group(1)) is not None:
            return replace(whole)

        # English number phrase followed by a unit
        text = re.sub(phrase + rf"(?=\s+(?:of\s+)?{self._NUMBER_UNITS})", replace, text, flags=re.IGNORECASE)
        # Romanized Hindi number followed by a unit ("do acre", "dhai lakh")
        roman = "|".join(self._ROMAN_HI)
        text = re.sub(
            rf"\b({roman})(?=\s+{self._NUMBER_UNITS})",
            lambda m: (lambda v: str(int(v)) if float(v).is_integer() else str(v))(self._ROMAN_HI[m.group(1).lower()]),
            text,
            flags=re.IGNORECASE,
        )
        return text

    @staticmethod
    def _fuzzy_state(text: str) -> Optional[Tuple[str, int, List[str]]]:
        """Closest Devanagari state name in a comma-separated answer, if clearly closest."""
        from difflib import SequenceMatcher

        states = {}
        for devanagari, roman in DEVANAGARI_KEYWORDS:
            if roman.lower() in STATE_MAPPING:
                states.setdefault(roman, devanagari.replace(" ", ""))
        parts_list = [p for p in re.split(r"[,\n]", text) if p.strip()]
        best = (0.0, None, -1)
        second = 0.0
        for idx, part in enumerate(parts_list):
            compact = re.sub(r"[^\u0900-\u097F]", "", part)
            if len(compact) < 3:
                continue
            for roman, devanagari in states.items():
                ratio = SequenceMatcher(None, compact, devanagari).ratio()
                if ratio > best[0]:
                    second = best[0]
                    best = (ratio, roman, idx)
                elif ratio > second:
                    second = ratio
        if best[1] and best[0] >= 0.62 and best[0] - second >= 0.04:
            return STATE_MAPPING[best[1].lower()], best[2], parts_list
        return None

    @staticmethod
    def _romanize_keywords(text: str) -> str:
        """Map Devanagari digits and common Hindi/Marathi words to romanized keywords."""
        if not text or not re.search(r"[\u0900-\u097F]", text):
            return text
        text = text.translate(DEVANAGARI_DIGITS)

        # Spoken numbers -> digits ("पैंतालीस" -> 45), tolerating small spelling
        # slips from speech recognition ("पन्तालीस")
        def number_for(token: str) -> Optional[str]:
            if token in HINDI_NUMBER_WORDS:
                value = HINDI_NUMBER_WORDS[token]
            elif len(token) >= 5 and token not in KEYWORD_TOKENS:  # "उत्तर" is a state, not "उनहत्तर"
                close = get_close_matches(token, [w for w in HINDI_NUMBER_WORDS if len(w) >= 4], n=1, cutoff=0.7)
                if not close:
                    return None
                value = HINDI_NUMBER_WORDS[close[0]]
            else:
                return None
            return str(int(value)) if float(value).is_integer() else str(value)

        text = text.replace("साढ़े तीन", "3.5")
        text = re.sub(r"[\u0900-\u0963\u0966-\u097F]+", lambda m: number_for(m.group()) or m.group(), text)

        for devanagari, roman in DEVANAGARI_KEYWORDS:
            text = re.sub(
                rf"(?<![\u0900-\u0963\u0966-\u097F]){re.escape(devanagari)}(?![\u0900-\u0963\u0966-\u097F])",
                f" {roman} ",
                text,
            )
        return re.sub(r"\s+", " ", text).replace(" ,", ",").strip()

    @staticmethod
    def _has_word(text: str, keyword: str) -> bool:
        """Whole-word match for Latin keywords (so 'son' doesn't match 'person')."""
        keyword = keyword.strip()
        if keyword.isascii():
            return re.search(rf"\b{re.escape(keyword)}\b", text) is not None
        return keyword in text

    def _find_member_for_clause(self, clause: str, members: List[Dict[str, Any]]) -> Optional[int]:
        """Find which family member a clause like 'wife is pregnant' refers to."""
        clause_lower = f" {clause.lower()} "
        for idx, m in enumerate(members):
            name = (m.get("name") or "").lower()
            if len(name) > 2 and re.search(rf"\b{re.escape(name)}\b", clause_lower):
                return idx
        for keywords, relationship, gender in self.RELATION_KEYWORDS:
            if any(self._has_word(clause_lower, k) for k in keywords):
                for idx, m in enumerate(members):
                    if m.get("relationship") == relationship and (gender is None or m.get("gender") in (gender, None, "unknown")):
                        return idx
        return None

    def _default_member_for_situation(self, situation: str, members: List[Dict[str, Any]]) -> Optional[int]:
        """Best guess when the user names a situation but not the person."""
        def age(m):
            return m.get("age") or 0

        if situation == "pregnant":
            order = [i for i, m in enumerate(members) if m.get("relationship") == "spouse" and m.get("gender") == "female"]
            order += [i for i, m in enumerate(members) if m.get("gender") == "female" and 15 <= age(m) <= 49]
        elif situation == "widow":
            order = [i for i, m in enumerate(members) if m.get("relationship") == "self" and m.get("gender") == "female"]
            order += [i for i, m in enumerate(members) if m.get("relationship") == "parent" and m.get("gender") == "female"]
            order += [i for i, m in enumerate(members) if m.get("gender") == "female" and age(m) >= 18]
        elif situation == "student":
            kids = sorted(
                [i for i, m in enumerate(members) if m.get("relationship") == "child" and 5 <= age(m) <= 30],
                key=lambda i: age(members[i])
            )
            order = kids + [i for i, m in enumerate(members) if m.get("relationship") == "self" and age(m) <= 30]
        else:  # disabled
            order = [i for i, m in enumerate(members) if m.get("relationship") == "self"]
        if order:
            return order[0]
        # Never mark a man as pregnant or widowed just because no woman was listed
        if situation in ("pregnant", "widow"):
            return None
        return 0 if members else None

    def _education_level(self, clause: str, member: Dict[str, Any]) -> Optional[str]:
        """Map 'class 11', '9th', 'college', 'MA' etc. to scheme education levels."""
        text = clause.lower()
        if re.search(r"\b(post ?grad|masters?|m\.?a\b|m\.?sc|m\.?com|mba|phd)", text):
            return "postgraduate"
        if re.search(r"(college|graduat|degree|b\.?a\b|b\.?sc|b\.?com|b\.?tech|diploma|iti|polytechnic|university)", text):
            return "graduate"
        match = re.search(r"(?:class|kaksha|std|grade|कक्षा|इयत्ता)\s*(\d{1,2})|\b(\d{1,2})\s*(?:th|st|nd|rd|vi|vi\b|वीं)", text)
        if match:
            level = int(match.group(1) or match.group(2))
            if level >= 11:
                return "higher_secondary"
            if level >= 9:
                return "secondary"
            return "elementary"
        member_age = member.get("age") or 0
        if member_age >= 18:
            return "graduate"
        if member_age >= 16:
            return "higher_secondary"
        if member_age >= 14:
            return "secondary"
        return "elementary" if member_age else None

    def _apply_special_situations(self, user_message: str, profile: Dict[str, Any]) -> List[str]:
        """
        Parse answers like 'wife is pregnant, son is in class 11' and set
        member flags (is_pregnant, is_widow, disability, student/education).

        Returns the list of situations applied (empty for 'none').
        """
        members = profile.get("family_members", [])
        text = user_message.strip()
        if not members or text.lower().strip(" .!") in self.NEGATIVE_ANSWERS:
            return []

        applied: List[str] = []
        clauses = [c for c in re.split(r",|;|\n|\band\b|\baur\b|\bani\b|और|आणि", text) if c.strip()]
        for clause in clauses:
            clause_lower = clause.lower()
            for situation, keywords in self.SITUATION_KEYWORDS.items():
                if not any(k in clause_lower for k in keywords):
                    continue
                idx = self._find_member_for_clause(clause, members)
                # Spouse-death clauses ("mere pati ki death") describe the surviving wife, never the male spouse
                if situation == "widow" and any(p in clause_lower for p in ("pati", "husband", "पति")):
                    idx = self._default_member_for_situation("widow", members)
                if idx is None:
                    idx = self._default_member_for_situation(situation, members)
                if idx is None:
                    continue
                if situation in ("pregnant", "widow") and members[idx].get("gender") == "male":
                    continue
                member = members[idx]
                if situation == "pregnant":
                    member["is_pregnant"] = True
                    member["gender"] = "female"
                elif situation == "widow":
                    member["is_widow"] = True
                    member["gender"] = "female"
                elif situation == "disabled":
                    member["disability"] = True
                    member["is_disabled"] = True
                    pct = re.search(r"(\d{2,3})\s*(?:%|percent|pratishat|प्रतिशत|टक्के)", clause_lower)
                    if pct:
                        member["disability_percentage"] = int(pct.group(1))
                elif situation == "student":
                    level = self._education_level(clause, member)
                    if level:
                        member["education"] = level
                    explicit_student = any(
                        w in clause_lower
                        for w in ("student", "studying", "school", "college", "class", "kaksha", "विद्यार्थी", "छात्र", "छात्रा", "पढ़", "कक्षा")
                    )
                    if explicit_student or member.get("occupation") not in ("unemployed", "employed", "self_employed", "farmer", "artisan"):
                        member["occupation"] = "student"
                        member["is_student"] = True
                applied.append(f"{situation}:{member.get('name', idx)}")

        profile["family_members"] = members
        return applied

    def _normalize_state(self, state: str) -> str:
        """Normalize state name to standard format."""
        if not state:
            return state
        state_lower = state.lower().strip()
        return STATE_MAPPING.get(state_lower, state.title())

    def _normalize_occupation(self, occupation: Optional[str]) -> Optional[str]:
        """Normalize occupation to standard format."""
        if not occupation:
            return None
        occ_lower = occupation.lower().strip()
        return OCCUPATION_MAPPING.get(occ_lower, occupation.lower())

    def _normalize_ration_card(self, ration_type: str) -> str:
        """Normalize ration card type."""
        if not ration_type:
            return "None"
        type_lower = ration_type.lower().strip()
        return RATION_CARD_MAPPING.get(type_lower, ration_type.upper())

    def _extract_relationship_from_text(self, text: str) -> Optional[str]:
        """Extract relationship keyword from user response."""
        text_lower = text.lower().strip()
        for rel in RELATIONSHIP_MAP:
            if rel in text_lower:
                return rel
        return None

    def _suggest_relationship(self, text: str) -> Optional[str]:
        """Suggest closest relationship keyword for misspelled user input."""
        tokens = re.findall(r"[a-zA-Z]+", text.lower())
        if not tokens:
            return None
        for token in tokens:
            matches = get_close_matches(token, RELATIONSHIP_MAP.keys(), n=1, cutoff=0.75)
            if matches:
                return matches[0]
        return None

    def _is_yes(self, text: str) -> bool:
        text_lower = text.lower().strip()
        return text_lower in {"y", "yes", "haan", "ha", "ho", "ok", "correct", "right"}

    def _is_no(self, text: str) -> bool:
        text_lower = text.lower().strip()
        return text_lower in {"n", "no", "nahin", "nahi", "nope", "wrong"}

    def _indicates_skip(self, text: str) -> bool:
        text_lower = text.lower().strip()
        return text_lower in {"skip", "na", "n/a", "not sure", "don't know", "dont know", "prefer not to say",
                              "नहीं बताना", "नहीं पता", "पता नहीं", "छोड़ दीजिए", "आगे"}

    def _infer_gender_from_relationship(self, relationship: str) -> str:
        """Infer gender from relationship keyword."""
        return RELATIONSHIP_MAP.get(relationship, (None, 'unknown'))[1]
