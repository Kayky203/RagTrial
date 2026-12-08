"""http api. run: uv run uvicorn app.main:app --reload"""

import logging
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta

from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from google.genai import errors
from pydantic import BaseModel, Field, field_validator

from app import chat_log as chat_log_mod
from app import rag
from app.config import (
    Settings,
    get_corpora,
    get_corpus_meta,
    get_cors_origins_at_startup,
    get_settings,
)
from app.llm import BudgetExhausted, CallTimeout, QuotaExhausted

logger = logging.getLogger(__name__)

# configura logging: WARNING no root; INFO para chamadas gemini no terminal do uvicorn
logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
logging.getLogger("app.llm").setLevel(logging.INFO)

# read cors from env / .env via pydantic-settings (never os.getenv); must happen before
# the first request since add_middleware raises after the middleware stack is built.
_origins = get_cors_origins_at_startup()
if _origins:
    logger.info("CORS origins: %s", _origins)
else:
    logger.info("CORS disabled (set CORS_ORIGINS in .env to enable)")

app = FastAPI(title="project_evals")

if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )


# --- rate limiting ---


class _IpLimiter:
    """sliding-window per-IP rate limiter."""

    def __init__(self) -> None:
        self._windows: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, ip: str, rpm: int) -> int | None:
        """returns None if allowed; seconds to wait if limited."""
        if rpm <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            dq = self._windows.setdefault(ip, deque())
            while dq and now - dq[0] >= 60:
                dq.popleft()
            if len(dq) >= rpm:
                return max(1, int(60 - (now - dq[0])) + 1)
            dq.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()


class _DailyCap:
    """global daily request cap, resets at UTC midnight."""

    def __init__(self) -> None:
        self._count = 0
        self._day = ""
        self._lock = threading.Lock()

    def check(self, cap: int) -> bool:
        """returns True if request is allowed; increments counter if so."""
        if cap <= 0:
            return True
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        with self._lock:
            if self._day != today:
                self._day, self._count = today, 0
            if self._count >= cap:
                return False
            self._count += 1
            return True

    def reset(self) -> None:
        with self._lock:
            self._count = 0
            self._day = ""


_ip_limiter = _IpLimiter()
_daily_cap = _DailyCap()


def _until_midnight() -> int:
    now = datetime.now(UTC)
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((midnight - now).total_seconds()))


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


# --- schemas ---


class ChatRequest(BaseModel):
    question: str = Field(max_length=500)
    corpus_id: str | None = None  # validated against discovered corpora; None = use default

    @field_validator("question", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v

    @field_validator("question")
    @classmethod
    def _nonempty(cls, v: str) -> str:
        if not v:
            raise ValueError("pergunta não pode ser vazia")
        return v


class ContextItem(BaseModel):
    text: str
    score: float
    source: str = ""
    page: int | None = None


class ChatResponse(BaseModel):
    answer: str
    contexts: list[ContextItem]
    answer_model: str
    latency_ms: float


class SugestaoInfo(BaseModel):
    title: str
    text: str


class CorpusInfo(BaseModel):
    id: str
    name: str
    description: str
    subject: str
    suggested_questions: list[str]
    sugestoes: list[SugestaoInfo] = []
    rodape: str = ""
    nome_curto: str = ""


# --- endpoints ---


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/corpora", response_model=list[CorpusInfo])
def list_corpora() -> list[CorpusInfo]:
    result = []
    for cid in get_corpora():
        meta = get_corpus_meta(cid)
        if meta:
            result.append(
                CorpusInfo(
                    id=meta.id,
                    name=meta.name,
                    description=meta.description,
                    subject=meta.subject,
                    suggested_questions=meta.suggested_questions,
                    sugestoes=[SugestaoInfo(**s) for s in meta.sugestoes],
                    rodape=meta.rodape,
                    nome_curto=meta.nome_curto,
                )
            )
    return result


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request, s: Settings = Depends(get_settings)):  # noqa: B008
    # sync def: fastapi runs it in a threadpool, llm calls are blocking

    # validate corpus_id if provided
    corpus_id = req.corpus_id or s.default_corpus
    if corpus_id not in get_corpora():
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {
                        "loc": ["body", "corpus_id"],
                        "msg": f"corpus {corpus_id!r} not found",
                        "type": "value_error",
                    }
                ]
            },
        )

    ip = _client_ip(request)
    if (wait := _ip_limiter.check(ip, s.chat_rpm)) is not None:
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(wait)},
            content={"error": "muitas requisições", "retry_after": wait},
        )

    if not _daily_cap.check(s.chat_daily_cap):
        secs = _until_midnight()
        return JSONResponse(
            status_code=503,
            headers={"Retry-After": str(secs)},
            content={"error": "serviço temporariamente indisponível", "retry_after": secs},
        )

    t0 = time.perf_counter()
    try:
        result = rag.answer(
            req.question,
            corpus_id=corpus_id,
            top_k=s.rag_top_k,
            prompt_version=s.rag_prompt_version,
        )
    except (CallTimeout, QuotaExhausted, BudgetExhausted) as e:
        secs = _until_midnight() if isinstance(e, QuotaExhausted) else 60
        return JSONResponse(
            status_code=503,
            headers={"Retry-After": str(secs)},
            content={
                "erro": "alta_demanda",
                "mensagem": "O modelo está com alta demanda. Tente novamente em instantes.",
            },
        )
    except errors.APIError as e:
        if e.code == 429 or e.code >= 500:
            return JSONResponse(
                status_code=503,
                content={
                    "erro": "alta_demanda",
                    "mensagem": "O modelo está com alta demanda. Tente novamente em instantes.",
                },
            )
        # 4xx inesperado: 502, sem expor detalhes
        return JSONResponse(status_code=502, content={"error": "erro no modelo"})

    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    if s.effective_chat_log:
        try:
            entry = chat_log_mod.ChatLogEntry(
                id=chat_log_mod.new_id(),
                ts=datetime.now(UTC),
                corpus=corpus_id,
                question=req.question,
                answer=result.answer,
                contexts=[
                    chat_log_mod.LogContextItem(
                        text=c.text, score=c.score, source=c.source, page=c.page
                    )
                    for c in result.contexts
                ],
                model_used=result.model_used or s.answer_model,
                config={
                    "answer_model": result.model_used or s.answer_model,
                    "top_k": s.rag_top_k,
                    "prompt_version": s.rag_prompt_version,
                },
            )
            chat_log_mod.append(entry)
        except Exception:
            logger.warning("falha ao salvar no chat-log", exc_info=True)

    return ChatResponse(
        answer=result.answer,
        contexts=[
            ContextItem(text=c.text, score=c.score, source=c.source, page=c.page)
            for c in result.contexts
        ],
        answer_model=result.model_used or s.answer_model,
        latency_ms=latency_ms,
    )


# --- chat-log endpoints ---

_LOG_DISABLED = JSONResponse(status_code=404, content={"erro": "chat_log desabilitado"})


class JudgeBody(BaseModel):
    expected: str | None = None


class SaveCaseBody(BaseModel):
    expected: str = Field(min_length=1)
    category: str


@app.get("/chat-log/status")
def chat_log_status(s: Settings = Depends(get_settings)):  # noqa: B008
    return {"enabled": s.effective_chat_log}


@app.get("/chat-log")
def get_chat_log(
    corpus: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    s: Settings = Depends(get_settings),  # noqa: B008
):
    if not s.effective_chat_log:
        return _LOG_DISABLED
    corpus_id = corpus or s.default_corpus
    if corpus_id not in get_corpora():
        return JSONResponse(
            status_code=404, content={"erro": f"corpus {corpus_id!r} não encontrado"}
        )
    entries = chat_log_mod.list_recent(corpus_id, limit)
    return [e.model_dump(mode="json") for e in entries]


@app.post("/chat-log/{entry_id}/judge")
def judge_chat_entry(
    entry_id: str,
    body: JudgeBody,
    corpus: str | None = Query(default=None),
    s: Settings = Depends(get_settings),  # noqa: B008
):
    if not s.effective_chat_log:
        return _LOG_DISABLED
    corpus_id = corpus or s.default_corpus
    entry = chat_log_mod.get_entry(corpus_id, entry_id)
    if entry is None:
        return JSONResponse(status_code=404, content={"erro": "entrada não encontrada"})

    if not chat_log_mod.acquire_judge_lock(entry_id):
        return JSONResponse(status_code=409, content={"erro": "avaliação em andamento"})
    try:
        verdict = chat_log_mod.judge_entry(entry, expected=body.expected or None)
        updated = chat_log_mod.update_judge(corpus_id, entry_id, verdict)
        return updated.model_dump(mode="json") if updated else verdict.model_dump(mode="json")
    except Exception as e:
        logger.warning("erro ao julgar entrada %s: %s", entry_id, e)
        return JSONResponse(
            status_code=503, content={"erro": "falha ao avaliar", "detalhe": str(e)}
        )
    finally:
        chat_log_mod.release_judge_lock(entry_id)


@app.post("/chat-log/{entry_id}/save-case")
def save_chat_case(
    entry_id: str,
    body: SaveCaseBody,
    corpus: str | None = Query(default=None),
    s: Settings = Depends(get_settings),  # noqa: B008
):
    if not s.effective_chat_log:
        return _LOG_DISABLED
    corpus_id = corpus or s.default_corpus
    entry = chat_log_mod.get_entry(corpus_id, entry_id)
    if entry is None:
        return JSONResponse(status_code=404, content={"erro": "entrada não encontrada"})

    from app.schemas import Category
    from evals.dataset import DatasetCase, corpus_dataset_path, corpus_sources_dir, validate

    try:
        category = Category(body.category)
    except ValueError:
        return JSONResponse(
            status_code=422, content={"erro": f"categoria inválida: {body.category!r}"}
        )

    dataset_path = corpus_dataset_path(corpus_id)
    case_id = chat_log_mod.next_chat_case_id(dataset_path)

    # infer source from top context (required for fact/synthesis)
    source: str | None = None
    if category != Category.no_answer:
        for ctx in entry.contexts:
            if ctx.source:
                source = ctx.source
                break
        if not source:
            return JSONResponse(
                status_code=422,
                content={"erro": "nenhuma fonte nos contextos; forneça source manualmente"},
            )

    new_case = DatasetCase(
        id=case_id,
        category=category,
        question=entry.question,
        expected=body.expected,
        source=source,
    )

    # validate that the dataset + new case has no errors
    with open(dataset_path, "a") as f:
        f.write(new_case.model_dump_json() + "\n")

    _, errors = validate(dataset_path, corpus_sources_dir(corpus_id))
    # errors about other cases: ignore them (pre-existing). check only new case line.
    new_errors = [e for e in errors if case_id in e]
    if new_errors:
        # roll back
        lines = dataset_path.read_text().splitlines()
        dataset_path.write_text("\n".join(lines[:-1]) + "\n" if len(lines) > 1 else "")
        return JSONResponse(status_code=422, content={"erro": "; ".join(new_errors)})

    return {"case_id": case_id, "corpus": corpus_id}
