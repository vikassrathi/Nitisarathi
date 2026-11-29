# NitiSarathi — Codebase Documentation

NitiSarathi ("policy friend") fills government scheme application forms **by voice**. It is built for the Scaler × Wispr "India Runs on Voice" hackathon (Civic services track). A rural family, or a Common Service Centre operator acting for them, answers spoken questions in Hindi or English; Marathi and other languages are shown as "coming soon". The system builds a family profile as they speak, checks it against 31 central welfare schemes with deterministic rules, and resolves conflicts between schemes. It returns:
- the schemes they qualify for, with plain reasons why
- direct cash, kept separate from insurance cover and loans
- a document checklist and a step-by-step plan
- pre-filled, bilingual application forms

With Hindi selected, the whole interface and every generated text are in Hindi. The same pipeline also runs as a WhatsApp bot.

## Repository layout

```
nitisarathi/
├── README.md                       # quick start + judge demo
├── NitiSarathi.pdf                 # pitch / presentation deck
├── docker-compose.yml              # one-command, keyless start (ports 3000 + 8000)
├── deploy/azure/                   # live deployment: Dockerfile (React + API in one container), deploy.sh
├── docs/                           # ← this folder
└── nitisarathi-benefits-advisor/   # the actual application
    ├── agents/          # LangGraph supervisor, 6 pipeline agents, rule engine,
    │                    # understanding.py (speech → form fields), reasons.py (why / why not)
    ├── backend/         # FastAPI app and routers (assistant, schemes, news, whatsapp, …)
    ├── config/          # settings (pydantic) and legacy prompt templates
    ├── data/            # scheme catalogue, stacking map, document registry
    ├── frontend-react/  # React 18 + Vite + Tailwind SPA
    ├── utils/           # Azure AI / Speech, local speech model, local-mode stores, AWS clients (optional)
    ├── scripts/         # dev + SAM/S3/CloudFront deploy scripts
    ├── template.yaml    # AWS SAM template
    └── example.md       # manual test scenarios with expected outcomes
```

## Docs index

| Doc | What it covers |
|-----|----------------|
| [architecture.md](architecture.md) | System overview, Azure topology, voice request lifecycle, tech stack |
| [agent-pipeline.md](agent-pipeline.md) | The LangGraph supervisor and each of the six agents, stage by stage |
| [eligibility-engine.md](eligibility-engine.md) | Deterministic rule format, evaluation algorithm, near-miss logic, conflict optimisation |
| [data-model.md](data-model.md) | Scheme JSON formats, stacking map, document registry, session state, DynamoDB tables |
| [api-reference.md](api-reference.md) | Every FastAPI endpoint, request/response shapes |
| [frontend.md](frontend.md) | React app: voice assistant, live form, forms, report, browse, news, i18n |
| [deployment.md](deployment.md) | Docker, local development, environment variables, Azure deployment (live), AWS SAM (legacy) |
| [known-issues.md](known-issues.md) | Gaps, broken paths and inconsistencies found while reading the code |
| [whatsapp.md](whatsapp.md) | WhatsApp bot: architecture, local speech model voice notes, simulator, Meta setup |
| [hackathon_rules.md](hackathon_rules.md) | Submission rules and a compliance checklist for this repo |

## One-paragraph mental model

The website is a hands-free voice loop. The browser recognises speech (Azure Speech with a short-lived token from `/api/speech/token`, or the browser's own recognition without keys) and posts each answer to `POST /api/assistant/turn`. That endpoint runs the `Supervisor` (a LangGraph `StateGraph`) for one turn.

**Intake** turns the utterance into a profile update. With the key this is `agents/understanding.py` (an Azure AI chat model); without it, the rule parser. The **rules** then decide the next question (`IntakeAgent._next_step`), including follow-ups about family members: missing names, an unknown name, a missing age.

Once the profile is complete, the remaining five stages run in the same request:

**retrieval → eligibility → stacking → documents → explanation**

Eligibility and stacking are **deterministic** Python rules; `agents/reasons.py` turns the rules into plain "why you qualify" sentences. The LLM is used only to understand answers and, optionally, to write the summary. The reply comes back as text plus neural voice (Azure TTS), along with the live profile. The browser then builds the forms and report from the results.
