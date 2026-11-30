# NitiSarathi - Personal Government Benefits Advisor

A WhatsApp-integrated AI agent that helps rural Indian families find the government schemes they qualify for and fill the application forms, just by talking.

> **WhatsApp status:** NitiSarathi is built as a WhatsApp assistant (Meta WhatsApp Cloud API: text, voice notes in and out, tap-to-answer buttons). The WhatsApp keys are **not set yet**, so the WhatsApp channel is currently **not enabled**. The same agent runs in the web app today, and it becomes WhatsApp-enabled as soon as the keys are added (see [WhatsApp setup](#whatsapp-setup)).

## Overview

NitiSarathi ("Policy Friend" in Hindi) is a conversational, voice-first AI assistant. A family member, or a Common Service Centre (CSC) operator helping them, answers simple spoken questions in Hindi or English, for example *"मेरा नाम रोहित है, 38 साल, किसान"*. NitiSarathi:

1. fills the family's profile as they speak (location, family members, income, land, ration card, house, caste, bank account, special situations)
2. checks **31 central government schemes** with deterministic rules (no AI guessing on eligibility)
3. explains **why** the family qualifies for each scheme, and what is missing for the others
4. produces **pre-filled application forms** (bilingual, government-form layout, PDF), a document checklist and a step-by-step plan

With Hindi selected, everything is in Hindi: questions, answers, the report, the summary, the scheme catalogue and the forms.

## Features

- **WhatsApp-first agent**: one conversation engine behind WhatsApp and the web app; voice notes are transcribed, and replies come back as voice notes
- **Voice in, voice out**: hands-free questions and answers, with neural Hindi/English voices; works without keys using the browser's own speech
- **Smart form filling**: understands whole sentences (*"पत्नी 38 की है, बेटा 14 का"*), asks for missing names, matches a name said on its own to the right family member and confirms it, and asks only what is missing
- **31 central schemes**: PM-KISAN, PM-JAY (Ayushman Bharat), PMAY-G, free ration (NFSA), rural employment guarantee, old-age/widow/disability pensions, PMMVY, JSY, scholarships, PM Vishwakarma, PM SVANidhi, APY, e-Shram, Jan Dhan and more
- **Why you qualify / why not**: plain reasons built from each scheme's rules and the family's answers
- **Pre-filled application forms**: one per scheme plus a family sheet, with nominee, land, pregnancy and student sections filled in; Aadhaar, mobile and bank numbers are left blank on purpose
- **Conflict resolution and benefit stacking**: picks the best non-conflicting set of schemes; direct cash is shown separately from insurance cover and loans
- **Check my eligibility**: from any scheme page, reuses what the family already told us and asks only the missing questions
- **Scheme news**: latest government scheme news and updates (Press Information Bureau and news sites)
- **Runs without keys**: `docker compose up` starts the whole app with no API keys

## Architecture

```
┌──────────────────────────────┐        ┌──────────────────────────────┐
│  WhatsApp (Meta Cloud API)   │        │  Web app (React)             │
│  text · voice notes · buttons│        │  hands-free voice · forms    │
│  [keys not set yet]          │        │  report · schemes · news     │
└──────────────┬───────────────┘        └──────────────┬───────────────┘
               │  /api/whatsapp/webhook                │  /api/assistant/turn
               └──────────────────┬────────────────────┘
                                  ▼
                 ┌─────────────────────────────────┐
                 │  FastAPI backend                │
                 │  speech-to-text · text-to-speech│
                 │  LangGraph supervisor           │
                 └────────────────┬────────────────┘
                                  ▼
   INTAKE ─► SCHEME RETRIEVAL ─► ELIGIBILITY ─► STACKING ─► DOCUMENT ─► EXPLANATION
   (AI understanding     (filters)     (rules +       (conflicts,   (checklist)   (summary,
    + rule follow-ups)                  reasons)       bundles)                    roadmap)
```

### Multi-Agent Pipeline

1. **Intake Agent**: turns each spoken answer into form fields (AI understanding with a rule-based fallback) and decides the next question, including follow-ups about family members
2. **Scheme Retrieval Agent**: filters schemes by state and family situation
3. **Eligibility Agent**: evaluates every scheme's rules against the profile and writes the reasons
4. **Stacking Agent**: resolves conflicting schemes and detects benefit bundles
5. **Document Agent**: merges the documents needed across schemes, with where to get each one
6. **Explanation Agent**: writes the summary and the step-by-step roadmap in the user's language

## Tech Stack

| Layer | Technology |
|-------|------------|
| Channels | WhatsApp Cloud API (Meta), React 18 web app (Vite, TailwindCSS) |
| Backend | FastAPI, LangGraph |
| AI | Azure AI Foundry chat model (understanding answers, summaries); eligibility is rule-based |
| Voice | Azure AI Speech (speech-to-text, neural voices); browser speech and a local speech model without keys |
| Data | Scheme catalogue in JSON; in-memory sessions (no database) |
| Infrastructure | Docker Compose; Azure Container Apps |

## Quick Start (Docker Compose)

No keys and no `.env` file are needed.

```bash
git clone https://github.com/vikassrathi/Nitisarathi.git
cd Nitisarathi
docker compose up --build
```

Open **port 3000** of the machine running Docker in your browser: that is the app. The API runs on **port 8000** (interactive API docs at `/api/docs`). To use other ports, change the `ports:` lines in `docker-compose.yml`.

> **Microphone:** browsers allow the mic only on a secure page, so open the app on the same machine (localhost) or behind HTTPS. Use Chrome or Edge when no keys are set.

Without keys the app runs **keyless**: in-memory sessions, rule-based understanding and summary, and the browser's speech recognition (use Chrome or Edge). The WhatsApp panel shows **"WhatsApp key not set"**.

To turn on AI understanding, Azure voices and WhatsApp, copy `.env.example` to `.env`, fill in the keys you have, and run `docker compose up --build` again.

### Try it (60 seconds)

1. Choose **हिन्दी** at the top and tap the mic. Answer the questions; the form on the right fills in as you speak.
2. Or click a **demo family** under the mic to watch a full check.
3. Open **आवेदन फ़ॉर्म** for the pre-filled forms (PDF download) and **रिपोर्ट** for the schemes, reasons, documents and steps.
4. In **योजनाएँ**, open a scheme and tap **मेरी पात्रता जाँचें**: only the missing questions are asked.

### Local development (without Docker)

```bash
cd nitisarathi-benefits-advisor
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000

cd frontend-react
npm install
npm run dev          # app on port 3000, API calls go to port 8000
```

## WhatsApp Setup

The WhatsApp channel is fully built and waits only for Meta keys:

1. Create a Meta app with the WhatsApp product and get a phone number id and a permanent access token.
2. Add `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` and `WHATSAPP_APP_SECRET` to `.env`.
3. Point the Meta webhook to `https://<your-host>/api/whatsapp/webhook` (HTTPS is required).

Details: [docs/whatsapp.md](docs/whatsapp.md). Cloud hosting (Azure Container Apps): [docs/deployment.md](docs/deployment.md).

## Project Structure

```
docker-compose.yml               one-command start (ports 3000 and 8000)
.env.example                     optional keys (placeholders only)
deploy/azure/                    cloud deployment (Dockerfile, deploy.sh)
docs/                            full documentation
nitisarathi-benefits-advisor/
├── agents/                      multi-agent pipeline
│   ├── supervisor.py            LangGraph orchestrator
│   ├── intake.py                profile collection and follow-up questions
│   ├── understanding.py         spoken answer -> form fields (AI)
│   ├── scheme_retrieval.py      scheme filtering
│   ├── eligibility.py           rule evaluation, near-miss advice
│   ├── eligibility_engine.py    deterministic rule engine
│   ├── reasons.py               "why you qualify" / conditions in plain words
│   ├── stacking.py              conflict resolution and bundles
│   ├── document.py              document checklist
│   └── explanation.py           summary and roadmap
├── backend/
│   ├── main.py                  FastAPI application
│   ├── whatsapp_bot.py          WhatsApp conversation logic
│   └── routers/                 assistant, whatsapp, schemes, news, chat, auth
├── data/
│   ├── schemes/                 31 scheme files (English + Hindi)
│   ├── stacking_map.json        bundles and conflicts
│   └── document_registry.json
├── frontend-react/              React app (voice assistant, live form, forms, report, schemes, news)
└── utils/                       speech, Azure AI, WhatsApp client, in-memory stores, scheme catalogue
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET / POST | `/api/whatsapp/webhook` | WhatsApp webhook (Meta verification and incoming messages) |
| POST | `/api/whatsapp/simulate` | The WhatsApp bot without WhatsApp (testing) |
| POST | `/api/assistant/turn` | One spoken turn: answer in, next question + live form + voice out |
| GET | `/api/speech/token` | Short-lived speech token for the browser |
| GET | `/api/chat/session/{id}` | Session and results |
| GET | `/api/schemes` | Browse schemes |
| GET | `/api/schemes/{id}` | Scheme details with conditions in English and Hindi |
| GET | `/api/news` | Latest scheme news |
| GET | `/api/health` | Status, including whether AI, voice and WhatsApp keys are set |

Full reference: [docs/api-reference.md](docs/api-reference.md).

## Environment Variables

All optional; the app starts without any of them.

| Variable | Description |
|----------|-------------|
| `AZURE_AI_ENDPOINT`, `AZURE_AI_KEY` | Azure AI Foundry resource |
| `AZURE_AI_CHAT_DEPLOYMENT` | Chat model deployment (understanding answers, summaries) |
| `AZURE_AI_TRANSCRIBE_DEPLOYMENT` | Transcription model deployment (backup speech-to-text) |
| `AZURE_AI_API_VERSION` | API version for the deployments |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Azure AI Speech (speech-to-text and neural voices) |
| `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` | WhatsApp Cloud API (not set yet) |
| `LOCAL_STT_MODEL` | Size of the keyless local speech model (`small` by default) |

See [`.env.example`](.env.example). Never commit `.env`.

## Documentation

[`docs/`](docs/README.md) covers the architecture, agent pipeline, eligibility engine, data model, API, frontend, deployment, WhatsApp, known issues and the hackathon rules.

Built for **India Runs on Voice** (Scaler × Wispr Flow), Track 01: Civic services.
