# Agent Pipeline

```
INTAKE ──► SCHEME_RETRIEVAL ──► ELIGIBILITY ──► STACKING ──► DOCUMENT ──► EXPLANATION ──► COMPLETE
 (LLM understanding  (no LLM)     (rules +        (no LLM)     (rules)       (rules +
  + rule follow-ups,               rule-based                                LLM summary,
  multi-turn)                      reasons)                                  optional)
```

## Shared contracts — `agents/contracts.py`

- `Stage`: `INTAKE, SCHEME_RETRIEVAL, ELIGIBILITY, STACKING, DOCUMENT, EXPLANATION, COMPLETE`
- `IntakeStage`: `LANGUAGE, LOCATION, PRIMARY_MEMBER, OTHER_MEMBERS, HOUSEHOLD, COMPLETE`
- `AgentResponse(status, data, required_fields, message, next_question)` with the factory methods `success()`, `missing_info()` and `error()`. `AgentStatus` is `SUCCESS | MISSING_INFO | ERROR`.
- `ProfileData`: `location{state, district, is_rural}`, `family_members[]`, `household{total_annual_income, land_acres, ration_card_type, …}`, `preferred_language`. The required fields are state, district, at least one member, and income.

Every agent returns an `AgentResponse`, and the supervisor copies `data` into state.

## Supervisor — `agents/supervisor.py`

The `Supervisor` builds a LangGraph `StateGraph(SupervisorState)` with these nodes:

```
START → route ──(_decide_next_node)──► intake | scheme_retrieval | eligibility | stacking
                                       | document | explanation | respond | END
each agent node → route        respond → END
```

`_decide_next_node` routing rules:

| Condition | Next node |
|-----------|-----------|
| `error_message` is set | `respond` |
| stage INTAKE, intake_stage COMPLETE | `scheme_retrieval` |
| stage INTAKE, `next_question` is set | `respond` (wait for the user) |
| stage INTAKE otherwise | `intake` |
| SCHEME_RETRIEVAL with candidates | `eligibility` |
| ELIGIBILITY with eligible schemes | `stacking` |
| STACKING with final schemes | `document` |
| DOCUMENT with `documents_required` not None | `explanation` |
| EXPLANATION with explanation text | `respond` |
| COMPLETE | `respond` |

Each node advances `state["stage"]` when it finishes. As a result, once intake completes, the other five stages all run inside the same HTTP request (the Lambda timeout is 300 s for this reason).

Other parts of the supervisor:

- **Progress map:** INTAKE 20, SCHEME_RETRIEVAL 40, ELIGIBILITY 60, STACKING 75, DOCUMENT 90, EXPLANATION 95, COMPLETE 100.
- **"edit" / "edit last answer" / "change answer":** re-asks the last question without moving to another stage.
- **Follow-up after COMPLETE:** `_handle_followup_question` keyword-matches English and Hinglish phrases such as "which scheme" or "yojana batao" (lists the schemes) and "more" or "how to qualify" (near-miss guidance). This lets the user keep chatting after the results appear.
- **Retries:** `retry_count` is tracked per stage key (for example `intake_LOCATION`).
- `start_session()` returns the initial language question without running the graph.

## 1. Intake — `agents/intake.py`

### Voice path (with the Azure AI key): `_process_with_understanding`

1. The answer is read against the **last question asked** (`profile._last_q`). `agents/understanding.py` sends the utterance, the current form and that question to the AI chat model (JSON mode) and gets back a profile update: location (with Devanagari `*_hi` spellings), members (new or `ref` to an existing `m<i>`), household fields, "no more members", and a one-line spoken `ack`.
2. `understanding.merge()` applies it:
   - It matches people by id, name or relationship (and age), so "wife 38" said twice is one person.
   - A **bare name** (no age or relationship) fills the first unnamed member instead of adding a new person, and is recorded in `_named_now`.
3. Safety nets in the intake:
   - "No more members" is accepted only if the user actually said so (`_says_done`) when they also described someone.
   - For the ration card and caste questions, the word lists (`RATION_CARD_MAPPING`, `CASTE_CATEGORY_MAPPING`, which include Hindi such as अन्य पिछड़ा वर्ग, बीपीएल) catch what the model missed.
4. `_next_step()` deterministically picks the next question: the first missing piece of the form. Before moving on from family members it asks **follow-ups**, each once (tracked in `_asked`):

| Situation | Question (hi) | `pending_field` |
|-----------|---------------|-----------------|
| Members without a name | "बेटा (14 साल) और बेटी (12 साल) के नाम क्या हैं? (न बताना चाहें तो 'आगे' बोलिए)" | `names:2,3` |
| A name with unknown relation/age | "रमेश आपके क्या लगते हैं, और उनकी उम्र कितनी है?" | `details:4` |
| A named member without age | "शालिनी की उम्र कितनी है?" | `details:i` |
| Returning user, form complete | "मेरे पास यह जानकारी है: … क्या कुछ बदला है?" | `review` |

   When names were filled in, the reply reads them back: "लिख लिया: बेटा (14 साल): अभिषेक, बेटी (12 साल): पृथ्वी। ग़लत हो तो बता दीजिए।" Saying "आगे" / "skip" skips a follow-up.
5. If nothing was understood, the reply is the clarification line plus the same question.

Follow-up texts are in `FOLLOW_UPS` at the top of `intake.py`; relation words ("बेटा (14 साल)") come from `understanding.relation_label()`.

### Rule path (no key)

The section below describes it; it is also the fallback whenever the understanding call fails.

A deterministic state machine over `IntakeStage`. At each step the agent first tries regex, dictionary and fuzzy matching (`difflib.get_close_matches`, Hindi/Marathi mapping tables), and falls back to the LLM (`invoke_with_json_output` with `INTAKE_EXTRACTION_PROMPT`) for extraction.

| Sub-stage | Collects | Notes |
|-----------|----------|-------|
| LANGUAGE | `preferred_language` | Also runs `_detect_intent()` on the first message to set `profile.requested_category` (housing / education / health / agriculture / pension) from English, Hindi or Hinglish keywords |
| LOCATION | state, district, rural/urban | State names are normalised through `STATE_MAPPING` |
| PRIMARY_MEMBER | name, age, gender, occupation (+ flags such as widow or disability) | |
| OTHER_MEMBERS | additional members, one at a time | Ends on "no more" phrases (`_indicates_no_more`). Members with relationship `other` or gender `unknown` trigger a follow-up question asking who they are |
| HOUSEHOLD | asked one field at a time, in `HOUSEHOLD_FIELD_ORDER`: `total_annual_income`, `land_acres`, `ration_card_type`, `housing_type`, `caste_category`, `has_bank_account`, `special_situations` | Amounts are parsed by `_extract_amount` ("2 lakh", Hindi number words, whole-word units). Only the field being asked can overwrite an existing value. `special_situations` is parsed by `_apply_special_situations()`: answers such as "wife is pregnant, son is in class 11, mother is a widow" set `is_pregnant`, `is_widow`, `disability`/`disability_percentage` and `occupation=student` + `education` on the right family member (matched by name or relation word, with sensible defaults) |
| COMPLETE | — | The supervisor moves on to SCHEME_RETRIEVAL |

The question text for every stage and language is in `agents/prompts/intake.py::INTAKE_QUESTIONS`.

Devanagari answers (typed, or from Hindi/Marathi voice recognition) go through `_romanize_keywords()` first. It maps Devanagari digits and common words (states, गाँव, मजदूर, लाख, बीपीएल, कच्चा, नहीं/हाँ, relations) to the romanized keywords the parsers know, so Hindi and Marathi work without the LLM.

## 2. Scheme Retrieval — `agents/scheme_retrieval.py` (no LLM)

1. Loads all schemes from the `SchemeStore`, a DynamoDB `nitisarathi-schemes` scan with a 5-minute in-memory cache.
2. `filter_schemes_by_state`: keeps schemes whose state is ALL/CENTRAL, plus schemes for the user's state.
3. `basic_eligibility_prefilter`: drops schemes by keywords in the id or name. Widow schemes are dropped if no member is a widow, disability schemes if no member is disabled, and old-age pension if no member is 60 or older.
4. `get_relevant_categories`: computed only for logging. All schemes that pass the filters go to eligibility.

## 3. Eligibility — `agents/eligibility.py` + `agents/eligibility_engine.py`

- Runs `evaluate_scheme_eligibility(scheme, profile)` on each candidate. This is fully deterministic; see [eligibility-engine.md](eligibility-engine.md).
- Missing fields are counted and prioritised across schemes.
- Eligible schemes are sorted by `eligibility_score`. Each gets `reasons`: plain sentences built by `agents/reasons.py::scheme_reasons()` from the scheme's hard rules and the family's actual answers, in the session language. Examples: "आपके पास अंत्योदय राशन कार्ड है", "शालिनी महिला हैं, गर्भवती हैं, और उनकी उम्र 38 साल है (योजना में 19 साल या ज़्यादा)". `reasoning` is the same list joined. The LLM batch version (`_generate_reasoning_batch`) is opt-in with `LLM_SCHEME_REASONING=true`.
- Each eligible scheme also carries `name_hi`, `ministry` / `ministry_hi` and its `application` (with `*_hi` fields) for the report and forms.
- **Near-miss:** for an ineligible scheme, the score is passed hard rules ÷ all hard rules. The scheme is reported as a near miss if the score is ≥ 0.5 and the scheme matches the user's requested category, or ≥ 0.7 for other categories (these become "alternates"). Each near miss comes with `how_to_qualify` steps from `_practical_step()` (Hindi: `_practical_step_hi()`). Only honest, actionable steps are suggested: income reaching a minimum, land recorded in your name, opening a bank account. Never "lower your income". The `visit_office` is in Hindi when the session is Hindi.
- A lifecycle note is added for age-bound schemes.

## 4. Stacking — `agents/stacking.py` (no LLM)

1. **Conflict graph** built from the `conflicts` list in `data/stacking_map.json` plus each scheme's `conflicts_with`.
2. **Conflict resolution:** finds the connected components of conflicting schemes. Within each component, it brute-forces the maximum-weight *independent set*, where the weight is `_scheme_weight` (based on annualised benefit and score). Dropped schemes are recorded in `conflicts_resolved` along with the scheme that was kept and the reason.
3. **Policy caps** from `stacking_map.policies` (for example at most one pension and at most one housing scheme), plus the `exclusive_category` on scheme metadata. `category_max_annual_benefit` is also supported.
4. **Direct cash benefit:** cash-type benefits are annualised with `FREQUENCY_MULTIPLIERS` (monthly ×12, quarterly ×4, yearly/one-time ×1). Insurance cover and loans (`NON_CASH_TYPES`) are not counted as cash; `benefit_breakdown` reports them separately as `insurance_cover` and `loan_access`.
5. **Stack detection:** matches the final schemes against the named bundles in `stacking_map.stacks` (Agriculture Suite, BPL Family Bundle, SC/ST Student, Senior 70+, …), with progress tracking and "unlock" hints.
6. **Application plan:** an ordered list of applications.

## 5. Document — `agents/document.py`

- Collects every `documents_required` entry across the final schemes and normalises names through `DOCUMENT_ALIASES` (for example "aadhar", "uid" → `aadhaar`; "7/12 extract", "khasra" → `land_records`).
- Deduplicates the list, sorts documents into held and missing, and scores the "unlock potential" of each document (how many schemes it unlocks).
- Builds a checklist enriched from `data/document_registry.json` (issuing authority, where to get it, processing time, cost) and state portals.
- Uses the LLM (`invoke_llm`, 600 tokens) to write personalised guidance on getting the missing documents, with a templated fallback.
- In Hindi, document names come from `DOCUMENT_NAMES_HI` (falling back to the scheme's `description_hi`) and `where_to_get` from `DOCUMENT_OFFICES_HI`.

## 6. Explanation — `agents/explanation.py`

- Writes the summary text with the LLM (the Azure AI chat model through `invoke_llm`, temperature 0.4), falling back to a template. In Hindi:
  - Everything is Hindi, including the section headings (मुख्य योजनाएँ / आगे क्या करें / और योजनाओं के लिए पात्र कैसे बनें).
  - Scheme names are written as "प्रधानमंत्री जन आरोग्य योजना (PM-JAY)".
  - Insurance and loans are labelled as cover, not cash.
  - Internal ids and partial-bundle hints are never shown.
- Roadmap steps carry `title_hi`, `description_hi` and `visit_office_hi`.
- Builds `roadmap_steps` using default time estimates: 7 days to collect documents, 14 days to submit applications, 30 days of processing.
- Builds the benefit card data used by the UI and filters out weak near misses.
- Sets the stage to COMPLETE.

## Prompts

- `agents/prompts/intake.py`: the system and extraction prompts, `INTAKE_QUESTIONS`, and the mapping tables.
- `agents/understanding.py`: the system prompt that turns a spoken answer into form fields (Hindi words for category/ration, bare-name rules, place names in Devanagari).
- `agents/prompts/eligibility.py`: the (opt-in) LLM reasoning prompt and `build_eligibility_reasoning_prompt()`.
- `agents/prompts/supervisor.py`: a description of the routing rules (the actual routing is coded in `_decide_next_node`).
