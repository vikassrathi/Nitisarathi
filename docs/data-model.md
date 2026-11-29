# Data Model

## Scheme catalogue

### v1 — `data/schemes/*.json` (31 files; this is what the rule engine reads)

Files are named `<category>_<nnn>_<slug>.json` and use ids like `AGRI-001`.

| Category | Schemes |
|----------|---------|
| agri | PM-KISAN, KCC, PMFBY, Soil Health Card, PM-Kisan Maandhan |
| health | PM-JAY (Ayushman Bharat, BPL **or** 70+), JSY, PMMVY |
| housing | PMAY-G, PMAY-U |
| pension | IGNOAPS (old age), IGNWPS (widow), IGNDPS (disability) |
| edu | SC post-matric, ST scholarship, PM YASASVI |
| women | Ujjwala, Lakhpati Didi, Sukanya Samriddhi |
| social | PMSBY, PMJJBY, **APY**, **PM-SYM**, **e-Shram** |
| employ | PMKVY, **VB-G RAM G** (rural employment, replaces MGNREGA), **PM Vishwakarma**, **PM SVANidhi**, **Stand-Up India** |
| fin | **PM Jan Dhan** |
| food | **NFSA free ration** |

Schemes in **bold** were added on 2026-11-28. Each new file has a `verification` block (`status`, `checked_on`, `source_url`, `note`) recording the official page its facts were checked against. Facts that could not be confirmed (for example Mudra limits, PM Surya Ghar subsidy, and the state schemes Ladki Bahin and Ladli Behna) were left out on purpose. `"suggest_as_near_miss": false` stops non-actionable near-miss advice (such as "open no bank account").

Shape (abridged):

```json
{
  "scheme_id": "PENSION-002", "name": "IGNWPS", "full_name": "...", "name_hi": "...",
  "category": "pension", "ministry": "...", "level": "central",
  "benefit": {"type": "pension", "amount": 300, "frequency": "monthly", "description": "..."},
  "eligibility": {"hard_rules": [...], "soft_rules": [...], "exclusions": [...]},
  "eligibility_code": "def check(member, household): ...",   // documentation only
  "documents_required": [{"doc_type": "aadhaar", "mandatory": true, "description": "..."}],
  "application": {"portal": "https://nsap.dord.gov.in/", "offline_office": "...", "process": "...", "deadline": null},
  "stacks_with": ["HEALTH-001"], "conflicts_with": ["PENSION-001"], "prerequisites": [],
  "source_url": "https://www.myscheme.gov.in/...", "last_updated": "2026-02-26"
}
```

### Hindi fields

Every scheme file carries Hindi text next to the English, used whenever Hindi is selected (report, summary, Browse page, forms):

| Field | Example |
|-------|---------|
| `name_hi` | `प्रधानमंत्री मातृ वंदना योजना` (the full Hindi name; the UI shows it with the acronym in brackets) |
| `ministry_hi` | `महिला एवं बाल विकास मंत्रालय` |
| `benefit.description_hi` | `पहले बच्चे के लिए 5,000 रुपये…` |
| `application.offline_office_hi`, `application.process_hi` | `आंगनवाड़ी केंद्र / स्वास्थ्य सुविधा` |
| `documents_required[].description_hi` | `मातृ एवं शिशु सुरक्षा (MCP) कार्ड` |

The Hindi text was drafted with the AI chat model on 2026-11-29 and corrected by hand (e.g. जॉब कार्ड, दिव्यांग, उचित मूल्य की दुकान). Document names and offices are also in `agents/document.py` (`DOCUMENT_NAMES_HI`, `DOCUMENT_OFFICES_HI`). Rule conditions, exclusions and "why you qualify" sentences are generated in both languages by `agents/reasons.py`, so they need no stored translation.

## `data/stacking_map.json`

- `stacks[]`: named bundles, each with `stack_id`, `name`/`name_hi`, `schemes[]`, `prerequisite_docs[]`, `combined_benefit` and `target_profile`. Examples: `STACK-AGRI`, `STACK-BPL-FAMILY`, `STACK-SC-STUDENT`, `STACK-ST-STUDENT`, `STACK-SENIOR-70`.
- `policies[]`: entries such as `{type: "category_max_count", category: "pension", max_count: 1}`. Housing has the same cap.
- `conflicts[]`: pairs written as `{scheme_a, scheme_b, reason}`.

## `data/document_registry.json`

`documents[]`, each with `doc_type`, `name`/`name_hi`, `issuing_authority`, `validity_period`, `where_to_obtain`, `typical_processing_time`, `cost`, `schemes_count`, `priority` (critical/high/…) and `notes`.

## Session state (`SupervisorState` in `agents/supervisor.py`)

| Group | Fields |
|-------|--------|
| Identity / stage | `session_id`, `stage`, `intake_stage` |
| Profile | `profile{location, family_members[], household, preferred_language, requested_category?}` |
| Results | `candidate_schemes`, `eligible_schemes`, `final_schemes`, `total_benefit`, `near_miss_schemes`, `alternate_schemes` |
| Stacking | `conflicts_resolved`, `stacks_detected`, `benefit_breakdown`, `application_plan`, `optimization_summary` |
| Output | `documents_required`, `explanation`, `roadmap_steps` |
| Conversation | `user_message`, `language`, `response`, `next_question`, `last_asked_question`, `pending_fields`, `intake_progress`, `conversation_history` |
| Errors | `retry_count{}`, `error_message` |

The whole state is stored in DynamoDB through `DynamoDBSessionStore` (`utils/dynamodb_client.py`), which converts floats to `Decimal` on write and back on read. `_map_legacy_stage()` translates older stage names.

### Internal profile keys (voice intake)

Keys starting with `_` are bookkeeping for the conversation and are stripped before the profile is shown:

| Key | Meaning |
|-----|---------|
| `_members_done` | The user said nobody else lives in the house |
| `_asked` | Follow-ups already asked (`names:2,3`, `details:4`), so each is asked once |
| `_last_q` | `{field, question}` last asked; the next answer is interpreted against it |
| `_named_now` | Members who just got a name (for the "लिख लिया: बेटा (14 साल): अभिषेक" read-back) |
| `_review` | Returning user with a complete profile: ask "क्या कुछ बदला है?" before checking |
| `_focus_scheme` | Scheme id from "Check my eligibility"; the final reply starts with yes / not yet and what is missing |

Location may also hold `state_hi`, `district_hi`, `village_hi` (Devanagari spellings from the understanding model) for Hindi display.

Profiles read back from the session store have numbers as strings (`"38"`); `assistant._numbers()` converts them back when a saved profile is reused.

### Family member (typical keys)

`name, age, gender, relationship (self/spouse/child/parent/sibling/other), occupation (farmer, laborer, agricultural_laborer, street_vendor, artisan, domestic_worker, self_employed, student, …), is_pregnant, is_widow, disability, disability_percentage, is_student, education (elementary/secondary/higher_secondary/graduate/postgraduate), receiving_pension, is_remarried, is_govt_employee, documents_held[]`

### Household (typical keys)

`total_annual_income, land_acres, ration_card_type (BPL/APL/Antyodaya/None), housing_type (kutcha/semi_pucca/pucca/homeless), caste_category (SC/ST/OBC/GENERAL), has_bank_account, special_situations[], is_income_tax_payer, pension_amount`

## DynamoDB tables

| Table | Key | Notes |
|-------|-----|-------|
| `nitisarathi-sessions-<stage>` | `session_id` (S) | TTL attribute `ttl`, set to 24 h |
| `nitisarathi-users-<stage>` | `user_id` (S), GSI `email-index` | Salted password hashes, session tokens, hashed Aadhaar for OTP login |
| `nitisarathi-schemes` | (scanned) | Read by `utils/scheme_store.SchemeStore`. **Not created by `template.yaml`**; it must already exist |

## S3 layout (data bucket)

```
schemes/*.json                       # v1 scheme files (scripts/deploy-data.sh)
stacking/stacking_map.json
documents/document_registry.json
temp-audio/<job>.wav                 # Transcribe input
<session>/<doc_type>/...             # user uploads (utils/s3_client.upload_document)
```

The output bucket stores generated outputs, which expire after 7 days.
