# NitiSarathi: fill government scheme applications by speaking

A rural family **speaks** in Hindi or English, and NitiSarathi fills their government scheme application forms while they talk. It also tells them which schemes they qualify for and why, how much they get, which documents to collect and where to apply. With Hindi selected, everything is in Hindi: questions, the live form, the report, the summary, the scheme catalogue and the forms.

Built for **India Runs on Voice** (Scaler × Wispr), Track 01: Civic services.

**Live demo:** https://nitisarathi.gentlecoast-272a5587.centralindia.azurecontainerapps.io (Azure: AI understanding, Azure Speech in the browser and neural voice replies)

## Run it (one command, no keys)

```bash
docker compose up --build
```

Open **http://localhost:3000**.

- No `.env` and no API keys are needed. Without keys the app runs in **local mode**: in-memory data, rule-based answers, and the browser's own speech recognition (Chrome/Edge) for voice.
- API docs: http://localhost:8000/api/docs

## 60-second demo for judges

1. Pick **हिन्दी** at the top and tap the mic. The assistant asks one question at a time, listens hands-free, and the **live form** on the right fills in as you speak.
   Try: *"राजस्थान, अलवर, गाँव में रहते हैं"* → *"मेरा नाम रोहित है, 38 साल, किसान"* → *"पत्नी शालिनी 38 साल, एक बेटा 14 साल और एक बेटी 12 साल"*.
   It then asks the children's names. If you say just *"अभिषेक और पृथ्वी"*, it fills in the right people and reads back who is who.
2. Or click a **demo family** under the mic to play a scripted family through the real pipeline.
3. At the end, open **आवेदन फ़ॉर्म** (application forms). There is one pre-filled form per scheme, laid out like a government form with the nominee, land, pregnancy and student sections filled in. Download it as a PDF. Aadhaar, mobile and bank numbers are left blank on purpose.
4. Open **रिपोर्ट** (report): direct cash vs insurance cover, and **"आप पात्र क्यों हैं"** (why you qualify) for each scheme, plus documents and the step-by-step plan.
5. Open **योजनाएँ** (Browse schemes), pick a scheme, then **मेरी पात्रता जाँचें** (check my eligibility). The family details are reused, so only missing questions are asked, and you get a direct "पात्र हैं / अभी पात्र नहीं, इसके लिए ज़रूरी है…" answer.
6. Open **समाचार** (News) for this week's scheme news from PIB and news sites.

## What it does

- **Voice-first intake:** about 12 short questions (location, family, income, land, ration card, house, caste, bank account, and special situations such as pregnancy, widowhood, disability or a student). Whole sentences work: *"पत्नी 38 की है, बेटा 14 का"*. With the AI key, the AI chat model turns each answer into form fields; without it, a rule parser does.
- **Smart follow-ups:** it asks the names of people mentioned without one, matches a name said on its own to the right person and confirms it, and asks the relation and age of an unknown name. Corrections like *"नहीं, उम्र 47 है"* update the right person.
- **31 central schemes** checked with **deterministic rules** (no LLM guessing): PM-KISAN, PM-JAY, PMAY-G, NFSA free ration, rural employment guarantee (VB-G RAM G), pensions, JSY, PMMVY, scholarships, PM Vishwakarma, PM SVANidhi, APY, PM-SYM, e-Shram, Jan Dhan and more.
- **Why you qualify / why not:** plain reasons built from the scheme's rules and the family's answers (*"आपके पास अंत्योदय राशन कार्ड है · आपका घर कच्चा है"*). For a scheme the family doesn't get, it says what's missing.
- **Pre-filled application forms:** bilingual, one per scheme plus a family sheet, with PDF download.
- **Conflict resolution and honest money:** the best non-conflicting set of schemes; cash is shown separately from insurance cover and loans.
- **Scheme news:** a News page fed by PIB and Google News RSS (no key).
- **WhatsApp:** the same pipeline also runs as a WhatsApp bot (Meta Cloud API) with voice notes in and out. See [docs/whatsapp.md](docs/whatsapp.md).

## How it's built

```
Browser (React): hands-free mic loop ── Azure Speech / browser speech ──► POST /api/assistant/turn
FastAPI ──► LangGraph supervisor
  INTAKE (AI chat model understanding + rule follow-ups)
  → RETRIEVAL → ELIGIBILITY (rules + reasons) → STACKING → DOCUMENT → EXPLANATION (summary, optional LLM)
Forms: built in the browser from the profile and results (html2pdf)
```

Full documentation is in [`docs/`](docs/README.md): architecture, agent pipeline, eligibility engine, data model, API, frontend, deployment, known issues and hackathon rules.

## Optional: real services

Copy `.env.example` to `.env` and uncomment what you have:
- **Azure AI** (`AZURE_AI_*`, `AZURE_SPEECH_*`): understanding, summaries, Azure Speech voice notes and voice replies
- **WhatsApp** (Meta Cloud API): the live WhatsApp bot. Azure hosting: `deploy/azure/` and [docs/deployment.md](docs/deployment.md)

Secrets never belong in git: `.env` is ignored, and `.env.example` contains placeholders only.

## Repository layout

```
docker-compose.yml               one-command start
.env.example                     optional settings (placeholders only)
docs/                            documentation
nitisarathi-benefits-advisor/
  agents/  backend/  config/  data/  utils/   Python backend
  frontend-react/                React app
  template.yaml, scripts/                     AWS SAM deployment
```
