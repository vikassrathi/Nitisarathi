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

### Code

1. **Aadhaar OTP is mocked.** Any 6-digit OTP logs in as any Aadhaar number; accounts are demo-only and in memory.
2. Session endpoints (`GET/DELETE /api/chat/session/{id}`) don't check auth or ownership: anyone who has a session id can read or delete it. Session ids are random, and sessions expire after 24 hours.
3. `/api/speech/token` gives any visitor a 10-minute Azure Speech token (the key itself is never exposed), so heavy use could exhaust the free speech quota.
4. Once intake completes, the five remaining stages (including the AI summary) run synchronously in one request: a few seconds.
5. There are no automated tests; testing is scripted conversations against `/api/assistant/turn` (see [deployment.md](deployment.md#testing)).
6. Large modules: `agents/intake.py` (~1.7k lines) and `agents/supervisor.py` (~1k).
7. `get_relevant_categories()` is computed in retrieval but only logged; category intent affects only the near-miss thresholds.
8. The scheme pre-filter matches substrings of names (for example "widow", "pension"), so a renamed scheme can silently skip the filter.

### Removed: the original AWS code (2026-11-29)

The app no longer has an AWS path. Removed:
- Bedrock, DynamoDB, S3, Transcribe and Polly clients
- the moto-based local mode and the AWS settings
- the Lambda handler (Mangum), the SAM template and the AWS deploy scripts
- the S3 document-upload and Transcribe/Polly voice routers (the website no longer used them)

In their place:
- sessions and demo accounts are kept in memory (`utils/stores.py`)
- the scheme catalogue is read from `data/schemes/` by one shared store, so the chat and the Browse page always match
- AI calls go to Azure only (`utils/llm.py`)

This also resolved several older items: the unprovisioned schemes table, different scheme sources per feature, the per-request scheme scans, the CloudFront wildcard in CORS, the Polly voices, and the unused Lambda names and Bhashini settings.
