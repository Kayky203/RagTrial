FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /srv

# dependências antes do código: o cache de camadas só refaz se o lock mudar
COPY backend/pyproject.toml backend/uv.lock backend/
RUN uv sync --project backend --frozen --no-dev

COPY . .
ENV PYTHONPATH=/srv/backend \
    PATH="/srv/backend/.venv/bin:$PATH" \
    PUBLIC_MODE=true

# usuário sem privilégios e pasta do cache gravável
RUN useradd -r -u 10001 app \
 && mkdir -p /srv/.cache/llm && chown -R app /srv/.cache
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
