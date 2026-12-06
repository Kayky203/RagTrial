# project-evals — dev targets
# usage: make <target>   |   make help

.PHONY: help install backend frontend demo sync test eval compare

PORT   ?= 8000
CORPUS ?= kayky

help: ## list all targets with descriptions
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
	  | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

install: ## uv sync (backend) + npm install (frontend)
	uv sync --project backend
	npm install --prefix frontend

backend: ## run backend dev server  PORT=8000  (override: make backend PORT=9000)
	PYTHONPATH=backend uv run --project backend uvicorn app.main:app --reload --port $(PORT)

frontend: ## run frontend in live mode (connects to backend at localhost:PORT)
	cd frontend && npm run dev:live

demo: ## install + sync data + run frontend in demo mode (no API key needed)
	cd frontend && npm install && npm run sync-data && npm run dev

sync: ## copy evals/results/ → frontend/public/data/
	npm run sync-data --prefix frontend

test: ## pytest + ruff check (backend)  |  tsc + vitest + lint (frontend)
	cd backend && uv run pytest
	uv run --project backend ruff check .
	uv run --project backend ruff format --check .
	cd frontend && npm test && npm run lint && npm run build

eval: ## run eval  CORPUS=kayky NAME=run-010  (NAME is required)
	uv run --project backend python -m evals.run --corpus $(CORPUS) --name $(NAME)

compare: ## compare two runs  CORPUS=kayky A=run-008 B=run-009
	uv run --project backend python -m evals.compare $(A) $(B) --corpus $(CORPUS)
