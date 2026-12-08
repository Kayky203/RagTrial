"""http api. run: uv run uvicorn app.main:app --reload"""

import json
import logging
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from google.genai import errors
from pydantic import BaseModel, Field, field_validator

from app import rag
from app.config import (
    Settings,
    get_corpora,
    get_corpus_meta,
    get_cors_origins_at_startup,
    get_settings,
)
from app.llm import BudgetExhausted, CallTimeout, QuotaExhausted

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")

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

    return ChatResponse(
        answer=result.answer,
        contexts=[
            ContextItem(text=c.text, score=c.score, source=c.source, page=c.page)
            for c in result.contexts
        ],
        answer_model=result.model_used or s.answer_model,
        latency_ms=latency_ms,
    )



# --- judge-chat endpoint ---

class JudgeChatBody(BaseModel):
    question: str = Field(max_length=500)
    answer: str
    contexts: list[str]


class JudgeChatVerdict(BaseModel):
    faithfulness: bool
    relevance: bool
    reason: str


def _run_judge_chat(
    question: str, answer: str, contexts: list[str], model: str
) -> JudgeChatVerdict:
    from app import llm

    system = (Path(__file__).parent / "prompts" / "judge_chat_v1.md").read_text()
    payload = json.dumps(
        {"question": question, "answer": answer, "contexts": contexts, "expected": None},
        ensure_ascii=False,
    )

    def _parse(raw: str) -> JudgeChatVerdict:
        cleaned = _FENCE.sub("", raw.strip())
        data = json.loads(cleaned)
        return JudgeChatVerdict(
            faithfulness=bool(data["faithfulness"]),
            relevance=bool(data["relevance"]),
            reason=str(data.get("reason", "")),
        )

    raw = llm.generate(payload, system=system, temperature=0.0, model=model, json_mode=True)
    try:
        return _parse(raw)
    except Exception as e:
        retry = f"{payload}\n\nYour previous output was invalid ({e}). Return only the JSON."
        return _parse(
            llm.generate(retry, system=system, temperature=0.0, model=model, json_mode=True)
        )


@app.post("/judge-chat")
def judge_chat(body: JudgeChatBody, s: Settings = Depends(get_settings)):  # noqa: B008
    try:
        verdict = _run_judge_chat(body.question, body.answer, body.contexts, s.judge_model)
        return verdict.model_dump()
    except Exception as e:
        logger.warning("erro ao julgar chat: %s", e)
        return JSONResponse(
            status_code=503, content={"erro": "falha ao avaliar", "detalhe": str(e)}
        )
