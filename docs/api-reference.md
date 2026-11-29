# API Reference

Base path: `/api`. The FastAPI app is in `backend/main.py`. Interactive docs are served at `/api/docs` (Swagger) and `/api/redoc`.

## Health

| Method | Path | Notes |
|--------|------|-------|
| GET | `/api/health` | `{status, service, version, mode: local|aws, llm_enabled, speech_provider, voice_replies, server_voice_enabled, whatsapp_enabled, whatsapp_number}`. The UI uses this for the "Offline demo" and "WhatsApp key not set" labels |
| GET | `/` | Banner + docs link |

## Voice assistant — `backend/routers/assistant.py` (the website's main flow)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/assistant/turn` | One spoken turn: transcript (or audio) in → reply text, hints, live profile, voice reply out |
| GET | `/api/speech/token` | 10-minute Azure Speech token so the browser can stream recognition without the key. `{available: false}` without keys |

### `POST /api/assistant/turn`

Request:
```json
{
  "session_key": "web-…",          // random per check, from the browser
  "language": "hi",                 // "hi" | "en"
  "text": "पत्नी शालिनी 38 साल",       // transcript from in-browser recognition, or
  "audio_base64": null,             // raw audio, transcribed on the server
  "start": false,                   // true: begin a new check
  "voice_reply": true,              // include Azure neural TTS audio
  "profile": null,                  // with start: the family details from the last check (browser-saved)
  "focus_scheme": null              // with start: a scheme id from "Check my eligibility"
}
```

Response:
```json
{
  "session_id": "web-…", "heard": "…", "reply": "ack line\nnext question",
  "hints": ["अनुसूचित जाति", "अनुसूचित जनजाति", "…"], "pending_field": "caste_category",
  "profile": {"location": {}, "family_members": [], "household": {}},
  "complete": false, "result": null, "audio_base64": "…"
}
```

- `pending_field` can also be `names:2,3` (asking names of members 2 and 3), `details:4` (relation and age of an unknown name) or `review` (returning user: "has anything changed?").
- With `start` + `profile`, only the missing questions are asked. If nothing is missing, the `review` question is asked, then the check runs.
- With `focus_scheme`, the welcome names the scheme, and the final reply starts with "you qualify" or "not yet; it needs: …" (only the conditions the closest family member misses).
- On completion, `result` = `{schemes, cash, insurance_cover, loan_access}`; the browser then loads the full results with `GET /api/chat/session/{session_id}`.

## News — `backend/routers/news.py`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/news?language=hi\|en` | Up to 40 recent scheme news items, newest first, cached 30 minutes |

Sources (public RSS, no key):
- Press Information Bureau releases, filtered to welfare topics and marked `official`
- Google News search for scheme news from the last week (`सरकारी योजना` / `government scheme yojana`)

Item: `{title, link, source, official, published (unix seconds), schemes: [{scheme_id, name, name_hi}]}`; `schemes` lists catalogue schemes the headline names. If no source is reachable: `{available: false, items: []}`.

## Chat — `backend/routers/chat.py` (sessions; also used by the website to load results)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/chat/session` | Create a session. Body `{language, user_id?}`. Writes the initial row with a 24 h TTL |
| GET | `/api/chat/session/{session_id}` | Get session state |
| DELETE | `/api/chat/session/{session_id}` | Delete a session |
| GET | `/api/chat/sessions?limit=` | List recent sessions (`SessionSummary[]`) |
| POST | `/api/chat/message` | **Main endpoint.** Runs the supervisor graph for one user turn |

### `POST /api/chat/message`

Request:
```json
{ "session_id": "uuid", "message": "ghar ke liye madad chahiye", "language": "hi" }
```

Response (`MessageResponse`):
```json
{
  "session_id": "...", "status": "PENDING | COMPLETE | ERROR",
  "response": "next question or final summary", "stage": "INTAKE", "progress": 20,
  "is_complete": false, "pending_fields": ["state","district"], "intake_progress": {...},
  "final_schemes": null, "total_benefit": null, "documents_required": null,
  "roadmap_steps": null, "near_miss_schemes": null, "alternate_schemes": null,
  "benefit_breakdown": null, "application_plan": null, "optimization_summary": null,
  "metadata": { "reason": null, "intake_progress": {...}, "profile": null, "familyMembers": null }
}
```

The result fields are filled in only when `status == COMPLETE`.

## Schemes — `backend/routers/schemes.py`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/schemes?category=&level=&search=&page=&page_size=` | Paginated list (`SchemesListResponse`) |
| GET | `/api/schemes/categories` | Category list |
| GET | `/api/schemes/{scheme_id}` | Scheme detail |

`GET /api/schemes/{id}` also returns `full_name`, `ministry_hi`, `benefit.description_hi`, and the conditions as plain sentences from `agents/reasons.py`: `conditions` / `conditions_hi` (e.g. "उम्र 18 से 40 साल") and `exclusions` / `exclusions_hi`.

This router loads schemes from S3 `schemes/` and falls back to the bundled `data/schemes/`. That is a different source from the chat pipeline, which reads the DynamoDB `SchemeStore`.

## Voice — `backend/routers/voice.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/voice/transcribe` | Body `{audio (base64), language, format}` → `{text, ...}` |
| POST | `/api/voice/transcribe-file` | Multipart audio upload |
| POST | `/api/voice/synthesize` | `{text, language, voice}` → audio (MP3, base64) |
| GET | `/api/voice/languages` | Supported languages |

In local mode `/transcribe` uses a local speech model (`utils/speech_to_text.py`) and `/synthesize` returns 503. With AWS keys, the implementation is `utils/transcribe_client.py`: browser WebM is converted to WAV with pydub (requires ffmpeg), uploaded to `s3://<data>/temp-audio/`, then an Amazon Transcribe job is started and polled. TTS uses Polly with the voices `hi`→Aditi, `en`→Kajal and `mr`→Aditi (Marathi uses the Hindi voice), and text is truncated to 3,000 characters.

## Documents — `backend/routers/documents.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/documents/upload` | Multipart `session_id`, `document_type`, `files[]`. Validates type and size, stores the files in S3 and records them on the session |
| GET | `/api/documents/status/{session_id}` | Uploaded docs for a session |
| DELETE | `/api/documents/{session_id}/{document_type}` | Remove uploaded docs of a type |

## WhatsApp — `backend/routers/whatsapp.py`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/whatsapp/webhook` | Meta verification handshake (`hub.mode`, `hub.verify_token`, `hub.challenge`) |
| POST | `/api/whatsapp/webhook` | Incoming WhatsApp messages (HMAC-checked with `WHATSAPP_APP_SECRET`). Returns 200 at once and processes in the background |
| POST | `/api/whatsapp/simulate` | `{phone, text?, reply_id?, audio_base64?}` → `{replies: [...]}`. The same bot without WhatsApp keys |
| GET | `/api/whatsapp/status` | `{configured, display_number, voice_notes, signature_check}` |

See [whatsapp.md](whatsapp.md).

## Auth — `backend/routers/auth.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/auth/request-otp` | `{aadhaar}` (12 digits). **Mock**: always reports success |
| POST | `/api/auth/verify-otp` | `{aadhaar, otp}`. **Mock**: any 6-digit OTP is accepted. Gets or creates the user by hashed Aadhaar and returns a token |
| POST | `/api/auth/signup` | Legacy email/password registration |
| POST | `/api/auth/login` | Legacy email/password login |
| GET | `/api/auth/me` | Current user (`Authorization: Bearer <token>`) |
| POST | `/api/auth/logout` | Invalidate token |

Tokens are random strings stored in the users table (`UserStore`), not JWTs.
