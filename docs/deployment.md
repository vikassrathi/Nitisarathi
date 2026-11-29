# Development & Deployment

## Prerequisites

- Docker (for the one-command start), or Python 3.11 and Node.js 18+
- `ffmpeg` on the PATH (audio conversion for voice notes)
- Optional: an Azure subscription for the cloud deployment (see [Azure](#azure-deployment) below)

## Requirements

`nitisarathi-benefits-advisor/requirements.txt` lists everything the backend needs: FastAPI, uvicorn, pydantic, httpx, LangGraph and pydub. The backend Docker image also installs `faster-whisper`, the optional keyless speech-to-text model for uploaded voice notes; the Azure image leaves it out because Azure AI Speech does that job.

## Run with Docker (recommended, no keys needed)

```bash
cd Nitisarathi           # repo root
docker compose up --build
# app:  http://localhost:3000     API docs: http://localhost:8000/api/docs
```

Without keys the backend runs keyless:
- sessions and demo accounts live in memory (`utils/stores.py`) and disappear when the container restarts
- the scheme catalogue is read from `data/schemes/*.json` (`utils/scheme_store.py`)
- `invoke_llm()` raises straight away, so each agent uses its rule-based or templated path
- voice: the website uses the browser's speech recognition and `speechSynthesis` (`src/services/voice.js`); uploaded audio uses the local speech model; `/api/speech/token` returns `{available: false}`

With a root `.env` holding the Azure keys, compose passes them in, so the local Docker app runs with AI understanding and Azure Speech, like the cloud deployment.

## Run locally without Docker

```bash
cd nitisarathi-benefits-advisor
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./scripts/dev.sh           # uvicorn :8000 (reload) + Vite :3000
```

Or start each part by hand:

```bash
uvicorn backend.main:app --reload --port 8000
cd frontend-react && npm install && npm run dev
```

### Dev backend with live reload (handy for testing the voice flow)

Mount the code into the backend image and run uvicorn with `--reload` on another port, then point Vite at it:

```bash
cd nitisarathi-benefits-advisor
docker run -d --name nsdev -p 8001:8000 --env-file ../.env \
  -v $PWD/agents:/app/agents -v $PWD/backend:/app/backend \
  -v $PWD/data:/app/data -v $PWD/utils:/app/utils \
  nitisarathi-backend uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
cd frontend-react && API_PROXY_TARGET=http://localhost:8001 npx vite --port 5179
```

Drop `--env-file` to test the keyless path. Scripted conversations can be posted straight to `POST /api/assistant/turn` (see [api-reference.md](api-reference.md)); test both `hi` and `en`. Sessions are in memory, so they disappear when the server reloads. The scheme catalogue is read once, so restart the container after editing `data/schemes`.

### Local URLs

| What | URL |
|------|-----|
| Web app (Vite) | http://localhost:3000 |
| API (uvicorn) | http://localhost:8000 |
| Swagger docs | http://localhost:8000/api/docs |
| ReDoc | http://localhost:8000/api/redoc |
| Health check | http://localhost:8000/api/health |

The Vite dev server proxies `http://localhost:3000/api/*` to port 8000, so the browser only needs port 3000.

## Environment variables

All optional (see `.env.example`):

| Variable | Used for |
|----------|----------|
| `AZURE_AI_ENDPOINT`, `AZURE_AI_KEY` | Azure AI Foundry resource |
| `AZURE_AI_CHAT_DEPLOYMENT` | Chat model deployment: understanding answers, summaries |
| `AZURE_AI_TRANSCRIBE_DEPLOYMENT` | Transcription model deployment: backup speech-to-text |
| `AZURE_AI_API_VERSION` | API version for the deployments (default `2025-04-01-preview`) |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Azure AI Speech: speech-to-text and neural voices |
| `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_API_VERSION`, `WHATSAPP_DISPLAY_NUMBER` | WhatsApp Cloud API (not set yet, so WhatsApp is off) |
| `LOCAL_STT_MODEL`, `LOCAL_STT_PRELOAD`, `LOCAL_STT_CACHE_DIR`, `LOCAL_STT_THREADS` | Keyless local speech model |
| `LLM_SCHEME_REASONING` | `true` to let the AI write per-scheme reasoning (off: rule-based reasons) |
| `LOG_LEVEL` | Default `INFO` |
| `STATIC_DIR` | Serve the built React app from the API container (set in the Azure image) |
| `VITE_API_URL` | Frontend API base (default `/api`) |

## Testing

There is no automated test suite yet. `nitisarathi-benefits-advisor/example.md` lists manual scenarios with expected outcomes, and the voice flow is tested by posting scripted conversations to `/api/assistant/turn` in Hindi and English, with and without keys.

## Azure deployment

The app's public URL is printed by `./deploy/azure/deploy.sh status` (not listed here).

| Resource | Where | What it does | Cost control |
|----------|-------|--------------|--------------|
| Container App `nitisarathi` (0.5 vCPU / 1 GiB, 1 replica) | Central India | One container: React app + FastAPI (`deploy/azure/Dockerfile`), managed HTTPS (needed by Meta's webhook) | `deploy.sh idle` scales to zero; logs disabled (no Log Analytics charges) |
| Container Registry (Basic) | Central India | Image built in Azure with `az acr build` | Basic tier |
| Azure AI Foundry `nitisarathi-ai-*` (AIServices S0) | South India | a chat model deployment (understanding answers, summaries) and a transcription model deployment (backup STT) | Pay per use, no idle cost |
| Azure AI Speech `nitisarathi-speech` (F0, free) | Central India | hi-IN / mr-IN / en-IN speech-to-text (~1–2 s) and neural voices (`hi-IN-SwaraNeural`, `mr-IN-AarohiNeural`, `en-IN-NeerjaNeural`) | Free tier: 5 audio-hours STT and 0.5 M characters TTS per month |

Why two regions: South India has the Foundry models, while neural text-to-speech isn't offered there (the voice list returns 503). Central India has the voices.

```bash
./deploy/azure/deploy.sh update        # build in Azure + roll out
./deploy/azure/deploy.sh set-keys      # Azure AI / Speech keys from .env -> Container App secrets
./deploy/azure/deploy.sh set-whatsapp  # WHATSAPP_* from .env, prints the webhook URL for Meta
./deploy/azure/deploy.sh idle|always-on|status|destroy
```

- Secrets live only in the git-ignored `.env` locally and as **Container App secrets** in Azure. The root `.dockerignore` keeps `.env` out of the cloud build upload, which was verified by scanning the built image.
- App data is in memory, so sessions reset when the container restarts or scales to zero.
- With the AI chat model enabled, it understands each spoken answer (about 1–2 s) and writes the final summary (about 5 s). The "why you qualify" reasons are rule-based (`agents/reasons.py`); the old per-scheme LLM reasoning is opt-in (`LLM_SCHEME_REASONING=true`).
- `/api/news` makes outbound calls to pib.gov.in and news.google.com (RSS, no key), cached for 30 minutes per language.
- Every `deploy.sh update` creates an image tagged `v<YYYYMMDDHHMM>` in the registry and a new Container App revision.
