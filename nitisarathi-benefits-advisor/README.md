# NitiSarathi application

This folder holds the application: the Python backend (`agents/`, `backend/`, `config/`, `data/`, `utils/`) and the React app (`frontend-react/`).

- Quick start and judge demo: the [root README](../README.md) (`docker compose up --build` from the repo root, no keys needed)
- Full documentation: [`../docs/`](../docs/README.md)

Backend only, without Docker:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000      # API docs: http://localhost:8000/api/docs
cd frontend-react && npm install && npm run dev     # app: http://localhost:3000
```

`example.md` lists manual test scenarios with expected outcomes. `template.yaml` and `scripts/` are the original AWS deployment (legacy); the live app runs on Azure (`../deploy/azure/`).
