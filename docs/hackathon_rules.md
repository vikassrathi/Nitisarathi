# Hackathon Submission Rules

## The hackathon

**India Runs on Voice**, a three-round hackathon by Scaler × Wispr (Wispr Flow): https://hackos.scaler.com/wispr/

- **Theme:** "Build voice-first tools for India": tools where voice is the main way in, made for how India lives and works, and built hands-free with Wispr Flow.
- **Tracks:** Civic services · Healthcare · Education · Small business · Everyday access. **NitiSarathi fits Track 01: Civic services** (voice access to government schemes).
- **Languages:** any Indian language the users speak.
- **Team:** solo or up to 3 people. The team is locked after the first submission.
- **Timeline (2026):**
  | Round | Dates |
  |-------|-------|
  | Round 1, Warm-up (online) | 5 Nov – 26 Nov (closed) |
  | Round 2, The build (online) | problem statement 27 Nov → **submit build 29 Nov** → shortlist 2 Dec |
  | Round 3, Finale (on campus) | 13 Dec: build and demo live for Wispr leadership, AI founders and investors |
- **Prizes:** ₹30 L across 15 teams (₹7 L / ₹5 L / ₹3 L for the top three, ₹1.25 L each for 4th–15th), Wispr Flow Pro, a finale pitch, a Singapore trip, and a Wispr interview.
- **Judging criteria and per-round rules** are published only with each round's details. The rules below are the Round 2 build-submission rules.

> **Round 2 problem statement:** do a main task by voice. NitiSarathi's main task is **filling government scheme application forms by speaking**. The live form fills in while you talk, and the result is a set of pre-filled forms.

### Voice-first implication

Voice is the core of the theme. The website is voice-only: a hands-free loop of speaking the question, then listening. With keys it uses Azure AI Speech (in the browser, through a server-issued token) and neural voice replies. With no keys (rule 4 below) it falls back to the browser's built-in **Web Speech API** (`SpeechRecognition` with `hi-IN` / `en-IN`, plus `speechSynthesis`), so voice keeps working in the Docker demo.

## Submission rules

The judges start the app from the code. **If it does not start, the build cannot move ahead.** Every point below must pass.

## Rules

1. **Public GitHub project.** Keep the repository public so the judges can open it.
2. **Docker setup.** Add a `docker-compose.yml` that starts the app with one command (`docker compose up`).
3. **Exposed port.** Publish the app on a port in `docker-compose.yml` (for example `ports: - 3000:3000`). Opening that port must show **your app**, not a default server page.
4. **No secret keys required.** The app must start and show its main screen without any secret keys (AI providers, Google, AWS, etc.). The judges will not add keys. If a feature needs a key, it can show a "key not set" message instead.
5. **Environment variables.** If the app uses environment variables, add a `.env.example` with placeholder values. The app must start **without** a `.env` file.
6. **Original work.** Write your own code during the hackathon, about **300 lines or more**. A starter template with only small changes will not pass.

## Checklist against this repo (current state)

Updated 2026-11-29. `docker compose up --build` was verified on 2026-11-28 with no credentials. On 2026-11-29 the voice + Hindi build was re-checked with the backend image running without any `.env`: full Hindi checks ran from start to results, including the returning-user flow. Re-run the no-`.env` compose check once more before submitting.

| # | Rule | Status | How it's met |
|---|------|--------|--------------|
| 1 | Public GitHub repo | ❓ To do | Push to a public GitHub repository (the `.gitignore` now keeps `docs/`) |
| 2 | `docker-compose.yml` | ✅ | Root `docker-compose.yml` with a `backend` (FastAPI) service and a `frontend` (nginx serving the Vite build, proxying `/api`) service |
| 3 | App on an exposed port | ✅ | `3000:3000` serves the NitiSarathi UI. The API is also on `8000` (`/api/docs`) |
| 4 | Starts without secret keys | ✅ | `config/local_mode.py` turns on automatically when no AWS credentials are found. It runs in-memory DynamoDB/S3 (moto) seeded from `data/schemes/`, LLM calls fail fast so templated text is used, and server voice returns "Voice key not set". Voice runs in the browser through the Web Speech API |
| 5 | `.env.example`, starts without `.env` | ✅ | Root `.env.example`. Compose marks `.env` as optional (`required: false`) |
| 6 | ~300+ lines of original code | ✅ | About 19k lines |

Also done for judges:
- The root `README.md` has a one-command start and a 60-second voice demo script.
- Demo families play a full check in seconds.
- A gitleaks scan of the tree found no secrets, and no AWS account ID appears in the code.

### Run it

```bash
docker compose up --build      # then open http://localhost:3000
```

Without keys, voice needs Chrome or Edge (speech recognition), which works on `localhost` or HTTPS. Choose the language (हिन्दी / English) in the navbar before speaking.
