# Known Issues & Inconsistencies

## Fixed on 2026-11-28

| Bug | Effect | Fix |
|-----|--------|-----|
| OR rule groups were ignored by the engine | **PM-JAY matched every family**, even urban families earning Rs 15 lakh | `evaluate_composite_rule()` in `eligibility_engine.py` |
| Rule-style exclusions (dicts) crashed the engine | PMAY-U evaluation raised `TypeError` | `check_exclusion()` accepts inline rules |
| Document stage never ran | `documents_required` starts as `[]`, so routing skipped it and the checklist was always empty | `_decide_next_node` always runs the document node |
| "2 acres" read as "2 crore" | "cr" inside "a**cr**es" matched crore, overwriting income with Rs 2 crore | Whole-word units in `_extract_amount`; only the field being asked may overwrite a value |
| "no land" skipped the ration card question | "no" matched the ration-card mapping | Bare negatives only apply to the field being asked; word-boundary matching |
| Benefit total mixed cash with insurance and loans | Totals such as "Rs 9 lakh/year" were mostly insurance cover | Cash, insurance cover and loan access are reported separately |
| Variant amounts were ignored (`amount_plain`, `amount_60_79`, …) | PMAY-G's Rs 1.2 lakh counted as 0 | `_resolve_benefit_amount()` picks the variant that fits the family |
| Pregnancy, widow, disability and student status were never asked | JSY, PMMVY, IGNWPS, IGNDPS and the scholarships could never match from chat | A new "special situations" intake question |
| Results screen dropped `benefit_breakdown` | The breakdown never showed | `ChatPage` keeps all result fields |
| Scheme details crashed on OR rules (Stand-Up India, PM-JAY) and blanked the whole app | `formatRule` called `field.replace` on a rule group | OR groups formatted; an `ErrorBoundary` around pages; clicking "Browse Schemes" again resets to the list |
| Voice notes sometimes took minutes | The local speech model's temperature fallback re-decoded noisy clips up to 6× and the thread count oversubscribed the CPU | Single greedy pass, no conditioning, at most 4 threads: about 2–4 s per note |

| Language asked up to 3 times (sidebar, welcome screen, bot) | Confusing first-run experience | One switcher in the top bar; web sessions start at the location question |
| "New chat" did nothing from other pages | The chat page wasn't reset or navigated to | "New check" navigates home and remounts the chat |
| "…benefi**ts**" read as the state Telangana | State abbreviations matched inside words | Latin state keys must match whole words |
| "Wife is pregnant" with no wife listed marked the head of family as pregnant | Fallback member was index 0 | Pregnancy/widowhood only apply to a woman in the family |
| Household answers each took 1.5–2 s with an LLM | The LLM ran whenever income wasn't in the answer | The LLM runs only when the current question's answer wasn't understood |
| Final step took 12–15 s with an LLM | Three sequential LLM calls; document guidance was never even shown | Only the summary uses the LLM (about 5 s); reasoning is opt-in |

## Fixed on 2026-11-29 (voice + Hindi pass, from user testing)

| Problem | Effect | Fix |
|---------|--------|-----|
| A name said on its own ("अभिषेक और पृथ्वी") after the children were described | Two extra people were added; the son and daughter stayed nameless | The bare name fills the unnamed member (`understanding._unnamed_member`), the prompt says the same, and the reply reads back who is who |
| Children described without names | Forms had empty name fields | Follow-up "बेटा (14 साल) और बेटी (12 साल) के नाम क्या हैं?" (asked once, skippable) |
| An unknown name ("रमेश") | Ignored, or added as "other" with no age | Added, then "रमेश आपके क्या लगते हैं, और उनकी उम्र कितनी है?"; the answer updates the same person |
| Hindi UI showed BPL / APL / SC / ST / OBC / "skip", "(secondary)", "Rajasthan" | Not readable for Hindi-only users | Hindi options and labels everywhere (बीपीएल (गरीबी रेखा से नीचे), अन्य पिछड़ा वर्ग, …); Devanagari place names |
| "अन्य पिछड़ा वर्ग" spoken in full | Not understood (asked again) | Hindi words in the prompt and the word lists; Devanagari-safe matching (`(?<!\w)…(?!\w)` instead of `\b`) |
| Acronyms only ("PMJ", "PMMVY") in forms and report | Users couldn't tell what a scheme is | Full Hindi name + acronym everywhere |
| Report, Browse pages, documents, roadmap in English | Not usable in Hindi | Translated UI; `*_hi` fields in all 31 scheme files; Hindi document names and offices |
| Summary in Hindi with English headings, "WOMEN-001", insurance called yearly money | Confusing | Prompt rules: Hindi headings, no ids, cover ≠ cash; partial bundles left out |
| "Why you qualify" said only "X meets the scheme's rules" | No real reason | `agents/reasons.py` lists the actual reasons |
| "Check my eligibility" did nothing / started over | Every question repeated | Reuses the last profile, asks only what's missing, answers for that scheme |
| — | No scheme news | `/api/news` + News page |
| Last questions (caste, bank account, special situations) read awkwardly aloud | The voice read "हाँ / नहीं" with the slash, plus brackets, quote marks and a 270-character question | Shorter spoken-style questions; `_speakable` turns "/" into "या"/"or" and drops brackets and quotes |
| Short spoken answers to the last questions not understood ("हां", "जनरल", "मैं पिछड़ी जाति से हूं", "नहीं है") | The same question was asked again | `intake._fixed_answer()` reads short yes/no/none/house answers deterministically; more Hindi caste and ration words |
| Dead portal links (pmjay.gov.in, pmkvyofficial.org, pmayg.nic.in, nsap.nic.in, yet.nta.ac.in) | "Apply online" didn't open | Current portals: beneficiary.nha.gov.in, skillindiadigital.gov.in, pmayg.dord.gov.in, nsap.dord.gov.in, scholarships.gov.in (all checked 2026-11-29) |

### Removed dead code (2026-11-29)

`models/`, `config/prompts.py`, the broken `/api/pipeline/*` router, `/api/chat/message/legacy`, the broken `/api/schemes/{id}/eligibility` (it imported a class that doesn't exist), the unused v2 `data/schemes.json` and its loaders in `utils/s3_client.py`, nine unused session helpers in `utils/dynamodb_client.py`, and the matching unused frontend API functions. After the WhatsApp-first redesign: the old web chat components (`ChatWindow`, `ChatInput`, `MessageBubble`, `VoiceRecorder`, `Welcome`, `FamilyMembersTable`, `QuickChip`, `ProgressIndicator`, `WhatsAppSimulator`), browser speech recognition, and the VM deployment files. `utils/__init__.py` no longer creates AWS clients when it is imported, and the scheme store is shared across requests, so its cache works.

## Still open

### Product (voice + Hindi)

- **Saved, Profile and the WhatsApp pop-up are still English.**
- **Marathi and other languages are "coming soon":** the voice pipeline and the Hindi data were done for hi/en only.
- **Forms follow each scheme's fields but are not the official PDFs.** Most official forms are scanned PDFs that can't be filled by software. Aadhaar, mobile and bank numbers are left blank on purpose (not collected by voice).
- **Changing language after a check:** the explanation summary and server texts stay in the language the check was done in.
- **Hindi scheme text was machine-drafted and corrected by hand.** It still needs a review by a native speaker.
- **News filtering is keyword-based:** some general news can slip in, and scheme tagging only matches catalogue names.

### Code (found while reading)

Found while reading the code (not by running it). They are ordered roughly by impact.

## Broken or unreachable code paths

1. ~~**`/api/pipeline/*` is broken.**~~ **Removed.** `backend/routers/pipeline.py` calls `Supervisor().orchestrate_pipeline(...)`, but `Supervisor` only defines `orchestrate()` and `start_session()`. These endpoints will raise `AttributeError` (returned as a 500). The router also checks `session["family_graph"]`, a field the current pipeline never writes.
2. **Schemes table isn't provisioned.** `SchemeStore` scans DynamoDB `nitisarathi-schemes`, but `template.yaml` doesn't create that table, and `scripts/deploy-data.sh` imports `utils.scheme_db.sync_local_to_dynamodb`, which doesn't exist (the error is hidden by `2>/dev/null || echo`). On a fresh deployment, chat retrieval returns "No schemes found in database".
3. ~~**Two scheme formats.**~~ **Resolved:** the v2 file was removed; only the v1 `data/schemes/*.json` format remains. `eligibility_engine` reads `eligibility.hard_rules` (v1, `data/schemes/*.json`). `data/schemes.json` (v2) uses `eligibility_conditions` and different ids (`PM_KISAN` vs `AGRI-001`). If v2 records end up in the schemes table, they will have no hard rules and every family will look eligible. `stacking_map.json` uses only v1 ids.
4. **Different scheme sources per feature.** Chat uses DynamoDB (`SchemeStore`), `/api/schemes` uses S3 `schemes/` or the bundled files, and `utils/s3_client.load_all_schemes` prefers v2 `scheme-config/schemes.json`. The browse page and the chat can show different catalogues.

## Documentation vs. code drift

5. ~~**Resolved:** the root README was rewritten for the voice-first app.~~ The old README named a different AI model and "50+ schemes"; the catalogue has 31 schemes.
6. The README endpoint table lists `POST /api/chat` and `POST /api/pipeline/orchestrate`. The real routes are `POST /api/chat/message` and `/api/pipeline/run`.
7. The README project tree mentions `backend/app.py`; the entry point is `backend/main.py`.
8. The Bhashini ASR/TTS described in the spec is configured in `config/settings.py` but never called. Voice uses only Transcribe and Polly.
9. Marathi TTS uses the Hindi Polly voice (Aditi).
10. `config/settings.py` lists per-agent Lambda function names, and `models/` holds pydantic models, both from the original 6-Lambda design. Neither is used, and `models/` is excluded from the Lambda build.
11. SAM env vars `APP_REGION` and `BEDROCK_MODEL_ID` are set but never read.
12. The README mentions a LICENSE file that doesn't exist.

## Security and production readiness

13. **Aadhaar OTP is mocked.** Any 6-digit OTP logs in as any Aadhaar number.
14. CORS: API Gateway allows `*`. The FastAPI list includes `https://*.cloudfront.net`, but Starlette doesn't expand wildcards in `allow_origins`, so that entry never matches.
15. Session endpoints (`GET/DELETE /api/chat/session/{id}`, document upload) don't check auth or ownership. Anyone who has a session id can read or delete it.
16. ~~An AWS account ID was hard-coded in the default bucket names.~~ **Fixed:** the defaults are now neutral (`nitisarathi-data`, `nitisarathi-outputs`).
17. A `Supervisor` (and its agents) is built for every chat request. The scheme cache in `SchemeStore` is per instance, so it doesn't survive between requests, and every message scans the whole table.
18. Once intake completes, all five remaining stages (including up to three LLM calls) run synchronously in one request. Latency can be high, and the CloudFront / API Gateway 29-second integration timeout can cut the request off even though Lambda allows 300 s.

## Code quality

19. There are no automated tests in the repo.
20. Large modules: `agents/intake.py` (~1.2k lines), `agents/supervisor.py` (~1k), `utils/dynamodb_client.py` (~1k, mixing legacy function helpers with the `DynamoDBSessionStore` and `UserStore` classes), and `ResultsDashboard.jsx` (~720).
21. `get_relevant_categories()` is computed in retrieval but only logged; category intent affects only the near-miss thresholds.
22. The scheme pre-filter matches substrings of names (for example "widow", "pension"), so a renamed scheme can silently skip the filter.
