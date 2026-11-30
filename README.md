# project_evals

RAG chat about Kayky's experience, plus an LLM-as-judge evals panel. Uses the Gemini API (free tier).

> Work in progress — no feature code yet.

## Layout

```
backend/   FastAPI api (python, uv)
frontend/  Vite + React + TS
evals/     dataset, validator, runner, results/
docs/      decisions log, notes
```

## Setup

```bash
cp .env.example .env   # add GEMINI_API_KEY, ANSWER_MODEL, JUDGE_MODEL

cd backend && uv sync && uv run pytest && cd ..

uv run --project backend python -m evals.validate_dataset
uv run --project backend python -m evals.run --name baseline

cd frontend && npm install && npm run dev
```
