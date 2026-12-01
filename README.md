# project_evals

RAG chat about Kayky's experience, plus an LLM-as-judge evals panel. Uses the Gemini API (free tier).

> Work in progress — no feature code yet.

## Layout

```
backend/   FastAPI api (python, uv)
frontend/  static evals dashboard (Vite + React + TS + Recharts)
evals/     dataset, validator, runner, results/
docs/      decisions log, notes
```

## Setup

```bash
cp .env.example .env   # add GEMINI_API_KEY, ANSWER_MODEL, JUDGE_MODEL, EMBED_MODEL

cd backend && uv sync && uv run pytest && cd ..

uv run --project backend python -m evals.validate_dataset
uv run --project backend python -m evals.run --name baseline

cd frontend && npm install
npm run sync-data   # copy evals/results/*.json into public/data + generate demo-chat.json
npm run dev         # dashboard: chat, overview, compare, cases
```

## Running the API

```bash
cd backend
uv run uvicorn app.main:app --reload          # dev (auto-reload on code changes)
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000   # bind to all interfaces

# with CORS and rate limiting (set in .env or env):
# CORS_ORIGINS=https://example.com CHAT_RPM=30 CHAT_DAILY_CAP=500 uv run uvicorn app.main:app
```

The chat endpoint is `POST /api` → `POST /chat` with body `{"question": "..."}` (max 500 chars).
`GET /health` returns `{"status": "ok"}`.
