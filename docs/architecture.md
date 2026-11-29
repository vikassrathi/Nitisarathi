# Architecture

## Problem being solved

From the original requirements spec: India runs 700+ welfare schemes, but utilisation is under 40%. Rural families miss out on Rs 1.5–3 lakh a year because they don't know what they qualify for. NitiSarathi gathers a family profile conversationally, runs deterministic eligibility checks, and produces an actionable roadmap.

## Current architecture (voice-first, on Azure)

```
Browser (React)                                   Azure Container App (one container)
 ├─ mic loop: Azure Speech SDK (token) ─────────►  FastAPI
 │   or browser SpeechRecognition                   ├─ /api/speech/token  (Speech key stays on server)
 ├─ POST /api/assistant/turn  ──────────────────►   ├─ /api/assistant/turn ─► Supervisor (LangGraph)
 │   ◄── reply text + hints + live profile            │     INTAKE: understanding.py (AI chat model) + rule follow-ups
 │       + neural voice (Azure TTS, base64)           │     RETRIEVAL → ELIGIBILITY (rules, reasons.py) → STACKING
 ├─ GET /api/chat/session/{id} (results)              │     → DOCUMENT → EXPLANATION (summary, AI chat model)
 ├─ forms + PDF built in the browser                  ├─ /api/schemes, /api/news (PIB + Google News RSS)
 └─ localStorage: language, recent checks,            ├─ /api/whatsapp/* (same supervisor as a WhatsApp bot)
    last family profile                               └─ local mode: moto in-memory DynamoDB/S3 seeded from data/
```

| Piece | Service | Without keys (Docker demo) |
|-------|---------|----------------------------|
| Understanding answers, summary | Azure AI Foundry chat model (South India) | Rule parser and templated summary |
| Speech-to-text | Azure AI Speech in the browser (Central India) | Browser `SpeechRecognition`, or a local speech model for uploaded audio |
| Voice replies | Azure neural TTS (`hi-IN-SwaraNeural`, `en-IN-NeerjaNeural`) | Browser `speechSynthesis` |
| Data | In-memory (local mode), seeded from `data/schemes` | Same |
| News | PIB + Google News RSS | Same (needs internet; otherwise links to official sites) |

Eligibility is never decided by an LLM. The AWS design below (Lambda, Bedrock, DynamoDB, Transcribe/Polly) is still in the code as an optional path, but the live deployment and the Docker demo don't use it.

## Tech stack (original AWS design)

| Layer | Technology |
|-------|------------|
| Frontend | React 18, Vite 5, TailwindCSS 3, react-router-dom 6, axios, lucide-react |
| API | FastAPI, wrapped by Mangum for AWS Lambda (`backend.main.handler`) |
| Orchestration | LangGraph `StateGraph` (`agents/supervisor.py`) |
| LLM | Amazon Bedrock **Converse API**, model set by `BEDROCK_MODEL_ID` (`utils/bedrock_client.py`) |
| Speech | Amazon Transcribe (ASR, via S3 batch jobs) and Amazon Polly (TTS) |
| Storage | DynamoDB (sessions, users, schemes), S3 (scheme data, uploaded documents, outputs) |
| Infra | AWS SAM / CloudFormation (`template.yaml`), CloudFront in front of S3 + API Gateway |

> `config/settings.py` still has model settings and Bhashini from the original design. In the running code, every LLM call goes through `invoke_llm()` (Azure AI when configured, else the Bedrock model in `BEDROCK_MODEL_ID`), and Bhashini is configured but never called.

## AWS topology

```
                 ┌──────────────────── CloudFront ────────────────────┐
                 │  default  → S3 FrontendBucket (OAC, SPA fallback)   │
                 │  /api/*   → API Gateway (stage = dev|staging|prod)  │
                 └───────────────┬───────────────────────┬─────────────┘
                                 │                       │
                       React build (dist/)      API Gateway  /{proxy+}
                                                         │
                                         Lambda nitisarathi-api-<stage>
                                         (FastAPI + Mangum, 1024 MB, 300 s)
                                                         │
     ┌──────────────┬──────────────┬─────────────┬───────┴──────┬───────────────┐
     ▼              ▼              ▼             ▼              ▼               ▼
  Bedrock      DynamoDB        DynamoDB      DynamoDB        S3 Data        S3 Output
 (AI model)   sessions-<stg>   users-<stg>  nitisarathi-   (schemes, docs,  (7-day expiry)
             (TTL on `ttl`)  (email-index)   schemes      temp audio)
                                           (not in SAM)
     + Transcribe (ASR)  + Polly (TTS)
```

All API routes are served by a single Lambda function; API Gateway forwards everything with a proxy route.

## Request lifecycle (voice turn)

1. The browser starts a check: `POST /api/assistant/turn {start: true, language, profile?, focus_scheme?}`. The server creates the session and returns the first question. A returning user's profile skips what is known.
2. Each answer: `{session_key, language, text}` (or `audio_base64`). The router runs `Supervisor.orchestrate()`. Intake merges the answer and asks the next question, or, if the form is complete, the five remaining stages run in the same request.
3. The reply is shaped for speech (`_speakable`: no symbols, rupees read out) and voiced with Azure TTS when available. Hints are the example answers for fixed-answer questions.
4. On completion the browser fetches the full results and builds the report and forms.

## Request lifecycle (legacy text chat)

1. The SPA calls `POST /api/chat/session` once to create a DynamoDB session row (24 h TTL).
2. Each user turn calls `POST /api/chat/message` with `{session_id, message, language}`. Voice input is first sent to `/api/voice/transcribe`, and the transcript is posted as the message.
3. `backend/routers/chat.py` creates `Supervisor(session_store=DynamoDBSessionStore(), scheme_store=SchemeStore())`.
4. `Supervisor.orchestrate()` loads the stored state, merges it over a fresh `create_initial_state()`, clears the previous response fields and invokes the LangGraph graph.
5. The graph loops through agents (see [agent-pipeline.md](agent-pipeline.md)) and stops at `respond`.
6. The result gets `status` (`PENDING` / `COMPLETE` / `ERROR`), a `progress` percentage and intake progress. The full state is saved back to DynamoDB.
7. The router returns the reply text. Full results (schemes, documents, roadmap, etc.) are included only when `status == COMPLETE`.

## Design principles visible in the code

- **Deterministic where it matters.** Scheme retrieval, eligibility and stacking contain no LLM calls, so results are reproducible and explainable. The LLM is only used for natural-language parts (field extraction, reasoning text, guidance, summary).
- **Graceful degradation.** Every LLM call is wrapped in `try/except` with templated fallbacks, so the pipeline still produces output if Bedrock fails.
- **Single state object.** `SupervisorState` (a `TypedDict`) carries everything between turns and is persisted whole in DynamoDB.
- **Multilingual by table.** Questions live in `agents/prompts/intake.py` as `INTAKE_QUESTIONS[stage][lang]`, plus mapping tables for Hindi/Marathi words (states, occupations, ration cards, caste, housing, number words).

## Original design vs. current implementation

The original design spec (not in this repository) described six agents: Intake, Logic, Strategist, Doc Optimizer, Output (PDF Benefit Card) and Supervisor, each as its own Lambda, plus a Bedrock Knowledge Base. The implementation folded everything into one Lambda and renamed and split the stages:

| Spec agent | Current code |
|-----------|--------------|
| Intake_Agent | `agents/intake.py` |
| Logic_Agent | `agents/scheme_retrieval.py` + `agents/eligibility.py` + `agents/eligibility_engine.py` |
| Strategist_Agent | `agents/stacking.py` |
| Doc_Optimizer_Agent | `agents/document.py` |
| Output_Agent | `agents/explanation.py` (text/roadmap; PDF generation not wired up) |
| Supervisor_Agent | `agents/supervisor.py` (LangGraph) |

The per-agent Lambda names in `config/settings.py` (`intake_function`, `logic_function`, …) are left over from that original design. (The unused `models/` package and `config/prompts.py` were removed on 2026-11-29.)
