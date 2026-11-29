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
    last family profile                               └─ in-memory sessions; schemes from data/schemes
```

| Piece | Service | Without keys (Docker demo) |
|-------|---------|----------------------------|
| Understanding answers, summary | Azure AI Foundry chat model (South India) | Rule parser and templated summary |
| Speech-to-text | Azure AI Speech in the browser (Central India) | Browser `SpeechRecognition`, or a local speech model for uploaded audio |
| Voice replies | Azure neural TTS (`hi-IN-SwaraNeural`, `en-IN-NeerjaNeural`) | Browser `speechSynthesis` |
| Data | In-memory sessions (`utils/stores.py`); scheme catalogue from `data/schemes` | Same |
| News | PIB + Google News RSS | Same (needs internet; otherwise links to official sites) |

Eligibility is never decided by an LLM. There is no database: a check lives in memory for 24 hours, and nothing personal is written to disk.

## Tech stack

| Layer | Technology |
|-------|------------|
| Frontend | React 18, Vite 5, TailwindCSS 3, react-router-dom 6, axios, lucide-react, Azure Speech SDK, html2pdf.js |
| API | FastAPI on uvicorn (one container serves the API and the built React app on Azure) |
| Orchestration | LangGraph `StateGraph` (`agents/supervisor.py`) |
| AI | Azure AI Foundry chat model through `utils/llm.py` (`invoke_llm`, `invoke_with_json_output`) |
| Speech | Azure AI Speech (browser streaming + neural voices); keyless: browser speech and a local speech model |
| Storage | In memory (`utils/stores.py`), scheme catalogue in `data/schemes/*.json` |
| Messaging | WhatsApp Cloud API (`utils/whatsapp_client.py`, keys not set yet) |
| Infra | Docker Compose; Azure Container Apps (`deploy/azure/`) |

## Request lifecycle (voice turn)

1. The browser starts a check: `POST /api/assistant/turn {start: true, language, profile?, focus_scheme?}`. The server creates the session and returns the first question. A returning user's profile skips what is known.
2. Each answer: `{session_key, language, text}` (or `audio_base64`). The router runs `Supervisor.orchestrate()`. Intake merges the answer and asks the next question, or, if the form is complete, the five remaining stages run in the same request.
3. The reply is shaped for speech (`_speakable`: no symbols, rupees read out) and voiced with Azure TTS when available. Hints are the example answers for fixed-answer questions.
4. On completion the browser fetches the full results and builds the report and forms.

## Request lifecycle (text API)

`POST /api/chat/session` creates a session and `POST /api/chat/message {session_id, message, language}` runs one text turn through the same `Supervisor` (useful for testing and other channels). `GET /api/chat/session/{id}` returns the stored state and, once complete, the full results; the website uses it to load the report and forms.

## Design principles visible in the code

- **Deterministic where it matters.** Scheme retrieval, eligibility and stacking contain no LLM calls, so results are reproducible and explainable. The LLM is only used for natural-language parts (field extraction, reasoning text, guidance, summary).
- **Graceful degradation.** Every LLM call is wrapped in `try/except` with templated fallbacks, so the pipeline still produces output without the AI key or if the AI call fails.
- **Single state object.** `SupervisorState` (a `TypedDict`) carries everything between turns and is stored whole in the session store.
- **Multilingual by table.** Questions live in `agents/prompts/intake.py` as `INTAKE_QUESTIONS[stage][lang]`, plus mapping tables for Hindi/Marathi words (states, occupations, ration cards, caste, housing, number words).

## Original design vs. current implementation

The original design spec (not in this repository) described six agents: Intake, Logic, Strategist, Doc Optimizer, Output (PDF Benefit Card) and Supervisor, each as its own cloud function, plus a knowledge base. The implementation runs everything in one service and renamed and split the stages:

| Spec agent | Current code |
|-----------|--------------|
| Intake_Agent | `agents/intake.py` |
| Logic_Agent | `agents/scheme_retrieval.py` + `agents/eligibility.py` + `agents/eligibility_engine.py` |
| Strategist_Agent | `agents/stacking.py` |
| Doc_Optimizer_Agent | `agents/document.py` |
| Output_Agent | `agents/explanation.py` (text/roadmap; PDF generation not wired up) |
| Supervisor_Agent | `agents/supervisor.py` (LangGraph) |

