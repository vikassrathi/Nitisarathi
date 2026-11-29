# Development & Deployment

## Prerequisites

- Docker (for the one-command start), or Python 3.11 and Node.js 18+
- Optional: an Azure subscription (live deployment; see [Azure](#azure-live-deployment) below)
- Optional, legacy: AWS CLI + SAM CLI and Bedrock access, only for the original AWS design
- `ffmpeg` on the PATH, needed by pydub for server-side audio

## Requirements files

| File | Use |
|------|-----|
| `requirements.txt` | Local dev: FastAPI, uvicorn, LangGraph, boto3, pytest, moto, … |
| `requirements-lambda.txt` | Lambda build (referenced in `template.yaml`); adds `langchain-aws`, `numpy<2` and `pydantic[email]` |
| `requirements-dev.txt` | Currently identical to the Lambda file |

## Run with Docker (recommended, no keys needed)

```bash
cd nitisarathi           # repo root
docker compose up --build
# app:  http://localhost:3000     API docs: http://localhost:8000/api/docs
```

Without AWS credentials the backend starts in **local mode** (`config/local_mode.py`):
- moto provides in-memory DynamoDB tables (sessions, users, schemes) and S3 buckets, and the schemes table is seeded from `data/schemes/*.json`
- `invoke_llm()` raises straight away, so each agent uses its templated fallback
- Voice: the website uses the browser's speech recognition and `speechSynthesis` (`src/services/voice.js`); server transcription uses a local speech model; `/api/speech/token` returns `{available: false}`
- With a root `.env` holding the Azure keys, compose passes them in, so the local Docker app runs with AI understanding and Azure Speech, like the live site
- `GET /api/health` reports `"mode": "local"`

Force a mode with `NITISARATHI_LOCAL_MODE=true|false` (the default is `auto`). Data is lost when the container restarts.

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
  -v $PWD/agents:/app/agents -v $PWD/backend:/app/backend -v $PWD/config:/app/config \
  -v $PWD/data:/app/data -v $PWD/utils:/app/utils \
  nitisarathi-backend uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
cd frontend-react && API_PROXY_TARGET=http://localhost:8001 npx vite --port 5179
```

Drop `--env-file` to test the keyless path. Scripted conversations can be posted straight to `POST /api/assistant/turn` (see [api-reference.md](api-reference.md)); test both `hi` and `en`. Sessions are in memory, so they disappear when the server reloads. Data files (`data/schemes`) are read at start-up, so restart the container after editing them.

### Local URLs

| What | URL |
|------|-----|
| Web app (Vite) | http://localhost:3000 |
| API (uvicorn) | http://localhost:8000 |
| Swagger docs | http://localhost:8000/api/docs |
| ReDoc | http://localhost:8000/api/redoc |
| Health check | http://localhost:8000/api/health |

The Vite dev server proxies `http://localhost:3000/api/*` to port 8000, so the browser only needs port 3000.

Running locally still calls real AWS services: Bedrock, the DynamoDB sessions/users/schemes tables, S3, Transcribe and Polly. Table and bucket names come from environment variables, with neutral defaults (`nitisarathi-*`).

## Environment variables

| Variable | Read by | Default |
|----------|---------|---------|
| `AWS_REGION` | settings, dependencies | `us-east-1` |
| `DYNAMODB_SESSIONS_TABLE` | settings, dependencies | `nitisarathi-sessions` |
| `DYNAMODB_USERS_TABLE` | settings | `nitisarathi-users` |
| `DYNAMODB_SCHEMES_TABLE` | settings → `SchemeStore` | `nitisarathi-schemes` |
| `S3_DATA_BUCKET` | settings | `nitisarathi-data` |
| `S3_OUTPUT_BUCKET` | settings | `nitisarathi-outputs` |
| `WHATSAPP_ACCESS_TOKEN` / `TWILIO_AUTH_TOKEN` | `/api/health` → `whatsapp_enabled` | unset (the UI shows "WhatsApp key not set") |
| `AWS_BEARER_TOKEN_BEDROCK` | boto3 (Bedrock API key auth) | SAM parameter `BedrockBearerToken` |
| `LOG_LEVEL`, `DEBUG` | settings | `INFO`, `false` |
| `BEDROCK_KB_ID`, `BHASHINI_USER_ID`, `BHASHINI_API_KEY` | settings | unused at runtime |
| `VITE_API_URL` | frontend | `/api` |

SAM also sets `APP_REGION` and `BEDROCK_MODEL_ID`, but the code doesn't read them; the model ID is hard-coded in `utils/bedrock_client.py`.

## AWS deployment (SAM, legacy)

The live app runs on Azure (below). The AWS path is kept for reference and hasn't been re-tested since the voice redesign.

`template.yaml` takes the parameter `Stage` (dev/staging/prod) and creates:

- `ApiGateway`: a REST API with permissive CORS
- `ApiFunction` (`nitisarathi-api-<stage>`): Python 3.11, handler `backend.main.handler`, 1024 MB, 300 s timeout. Its IAM policy covers CRUD on the sessions, users and `nitisarathi-schemes` tables, both buckets, `bedrock:InvokeModel`, Transcribe and Polly
- `SessionsTable` (TTL) and `UsersTable` (GSI `email-index`)
- `DataBucket`, `OutputBucket` (7-day lifecycle) and `FrontendBucket`, all private and encrypted
- CloudFront with an Origin Access Control: S3 is the default origin, `/api/*` goes to API Gateway without caching, and 403/404 return `/index.html`
- Outputs: `ApiUrl`, `CloudFrontUrl`, `CloudFrontDistributionId`, bucket names and table names

### Scripts (`scripts/`)

| Script | Does |
|--------|------|
| `deploy-all.sh` | Backend + data + frontend |
| `deploy-backend.sh` | `sam build && sam deploy` for stack `nitisarathi-<stage>` |
| `deploy-data.sh` | Syncs `data/schemes/` to `s3://<DataBucket>/schemes/`, copies the stacking map and document registry, then tries a DynamoDB sync via `utils.scheme_db` |
| `deploy-frontend.sh` | `npm run build`, S3 sync, CloudFront invalidation |
| `deploy.sh` | Older all-in-one script |
| `dev.sh` | Local backend and frontend |

```bash
cd nitisarathi-benefits-advisor
./scripts/deploy-all.sh            # or: STAGE=prod ./scripts/deploy-all.sh
```

### Populating the schemes table

The chat pipeline reads schemes **only** from the DynamoDB table `nitisarathi-schemes`. SAM does not create that table, and the sync module `deploy-data.sh` calls (`utils/scheme_db.py`) does not exist in the repo. Until that is fixed, create the table and load it yourself. Minimal sketch:

```python
import boto3, json, glob
from decimal import Decimal
t = boto3.resource("dynamodb").Table("nitisarathi-schemes")   # partition key: scheme_id (S)
for f in glob.glob("data/schemes/*.json"):
    t.put_item(Item=json.loads(open(f).read(), parse_float=Decimal))
```

## Testing

There is no `tests/` directory; `pytest` and `moto` appear only in the requirements. `example.md` lists manual chat scenarios with expected outcomes, for example H1 (rural BPL family → PMAY-G Rs 1.2 lakh) and H2 (urban family earning Rs 15 lakh → not eligible).

## Azure (live deployment)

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
- App data is in memory (local mode), so sessions reset when the container restarts or scales to zero.
- With the AI chat model enabled, it understands each spoken answer (about 1–2 s) and writes the final summary (about 5 s). The "why you qualify" reasons are rule-based (`agents/reasons.py`); the old per-scheme LLM reasoning is opt-in (`LLM_SCHEME_REASONING=true`).
- `/api/news` makes outbound calls to pib.gov.in and news.google.com (RSS, no key), cached for 30 minutes per language.
- Every `deploy.sh update` creates an image tagged `v<YYYYMMDDHHMM>` in the registry and a new Container App revision.
