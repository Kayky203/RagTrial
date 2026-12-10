"""gemini wrapper: disk cache, retry com backoff/jitter, timeout, rpm limiter, fallback chain."""

import concurrent.futures
import hashlib
import json
import logging
import random
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors, types

from app.config import get_settings

logger = logging.getLogger(__name__)

EMBED_BATCH = 100  # max texts per embed request
DAILY_QUOTA_DELAY_S = 300  # 429 com retry delay > isso é cota diária
SLOW_CALL_S = 8.0  # avisa no log se a chamada demorar mais que isso


_waits = threading.local()
_cache_hits = threading.local()
_last_model = threading.local()


def waited_s() -> float:
    """segundos gastos em rate-limiter / backoff nesta thread (contador monotônico)."""
    return getattr(_waits, "s", 0.0)


def last_was_cached() -> bool:
    """true se a última chamada generate() desta thread veio do cache em disco."""
    return getattr(_cache_hits, "hit", False)


def last_model_used() -> str:
    """modelo que respondeu o último generate() nesta thread; vazio = modelo primário."""
    return getattr(_last_model, "name", "")


class QuotaExhausted(Exception):
    """cota diária atingida: não adianta tentar hoje."""


class CallTimeout(Exception):
    """chamada http excedeu o timeout configurado."""


class BudgetExhausted(Exception):
    """orçamento total de tempo da cadeia de fallback esgotado."""


class RateLimiter:
    """janela deslizante: no máximo `rpm` chamadas em qualquer janela de 60s."""

    def __init__(
        self,
        rpm: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.rpm = rpm
        self.clock = clock
        self.sleep = sleep
        self.calls: deque[float] = deque()
        self.lock = threading.Lock()

    def acquire(self) -> None:
        with self.lock:
            while True:
                now = self.clock()
                while self.calls and now - self.calls[0] >= 60:
                    self.calls.popleft()
                if len(self.calls) < self.rpm:
                    self.calls.append(now)
                    return
                self.sleep(60 - (now - self.calls[0]))


class DiskCache:
    def __init__(self, path: Path | None):
        self.path = path  # none desativa cache

    @staticmethod
    def key(**parts: Any) -> str:
        raw = json.dumps(parts, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, key: str) -> Any | None:
        if self.path is None:
            return None
        f = self.path / f"{key}.json"
        return json.loads(f.read_text()) if f.exists() else None

    def set(self, key: str, value: Any) -> None:
        if self.path is None:
            return
        self.path.mkdir(parents=True, exist_ok=True)
        tmp = self.path / f"{key}.tmp"
        tmp.write_text(json.dumps(value))
        tmp.replace(self.path / f"{key}.json")  # atômico


def _error_details(e: errors.APIError) -> list[dict]:
    body = e.details if isinstance(e.details, dict) else {}
    details = body.get("error", {}).get("details", [])
    return [d for d in details if isinstance(d, dict)]


def retry_delay(e: errors.APIError) -> float | None:
    """segundos do RetryInfo do google.rpc, ex: '52s' -> 52.0."""
    for d in _error_details(e):
        if d.get("@type", "").endswith("RetryInfo"):
            m = re.fullmatch(r"([\d.]+)s", str(d.get("retryDelay", "")))
            if m:
                return float(m.group(1))
    return None


def is_daily_quota(e: errors.APIError) -> bool:
    if e.code != 429:
        return False
    delay = retry_delay(e)
    if delay is not None and delay > DAILY_QUOTA_DELAY_S:
        return True
    return any(
        "PerDay" in str(v.get("quotaId", ""))
        for d in _error_details(e)
        for v in d.get("violations", [])
        if isinstance(v, dict)
    )


def is_retryable(e: errors.APIError) -> bool:
    return (e.code == 429 or e.code >= 500) and not is_daily_quota(e)


def _default_run(fn: Callable[[], Any], timeout_s: float) -> Any:
    """executa fn() com timeout; levanta CallTimeout se exceder."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fn)
        try:
            return future.result(timeout=timeout_s)
        except concurrent.futures.TimeoutError:
            raise CallTimeout(f"timeout após {timeout_s}s") from None


class LLM:
    def __init__(
        self,
        client: Any,
        answer_model: str,
        embed_model: str,
        cache_dir: Path | None = None,
        rpm: int = 10,
        max_retries: int = 3,
        base_delay: float = 2.0,
        max_delay: float = 60.0,
        timeout_s: float = 20.0,
        jitter_factor: float = 0.25,  # fração do backoff adicionada como jitter aleatório
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        _run: Callable[[Callable, float], Any] | None = None,
        fallback_models: list[str] | None = None,
        fallback_after: int = 2,  # tentativas no modelo atual antes de trocar
        total_budget_s: float = 50.0,
    ):
        self.client = client
        self.answer_model = answer_model
        self.embed_model = embed_model
        self.cache = DiskCache(cache_dir)
        self.limiter = RateLimiter(rpm, clock=clock, sleep=self._throttle)
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.timeout_s = timeout_s
        self.jitter_factor = jitter_factor
        self.sleep = sleep
        self._clock = clock
        self._run = _run if _run is not None else _default_run
        self.fallback_models: list[str] = list(fallback_models) if fallback_models else []
        self.fallback_after = fallback_after
        self.total_budget_s = total_budget_s

    def _throttle(self, seconds: float) -> None:
        _waits.s = waited_s() + seconds
        self.sleep(seconds)

    def _call(
        self,
        fn: Callable[[], Any],
        label: str = "call",
        *,
        max_retries_override: int | None = None,
        deadline: float | None = None,
    ) -> Any:
        effective_retries = (
            max_retries_override if max_retries_override is not None else self.max_retries
        )
        total = effective_retries + 1
        for attempt in range(total):
            if deadline is not None:
                remaining = deadline - self._clock()
                if remaining <= 0:
                    raise BudgetExhausted("orçamento de tempo esgotado")
                effective_timeout = min(self.timeout_s, remaining)
            else:
                effective_timeout = self.timeout_s
            self.limiter.acquire()
            logger.info("[gemini] %s tentativa=%d/%d", label, attempt + 1, total)
            t0 = self._clock()
            try:
                result = self._run(fn, effective_timeout)
                elapsed = self._clock() - t0
                if elapsed > SLOW_CALL_S:
                    logger.warning(
                        "[gemini] resposta lenta (%.1fs), possível alta demanda", elapsed
                    )
                logger.info("[gemini] %s ok em %.1fs", label, elapsed)
                return result
            except CallTimeout:
                if attempt == effective_retries:
                    raise
                backoff = min(self.base_delay * 2**attempt, self.max_delay)
                jitter = random.uniform(0, backoff * self.jitter_factor)
                wait = backoff + jitter
                logger.warning(
                    "[gemini] timeout (tentativa %d/%d), aguardando %.1fs",
                    attempt + 1,
                    total,
                    wait,
                )
                self._throttle(wait)
            except errors.APIError as e:
                if is_daily_quota(e):
                    raise QuotaExhausted(
                        f"daily quota exhausted ({e.code} {e.status}): {e.message}"
                    ) from e
                if not is_retryable(e) or attempt == effective_retries:
                    raise
                backoff = min(self.base_delay * 2**attempt, self.max_delay)
                jitter = random.uniform(0, backoff * self.jitter_factor)
                wait = max(backoff + jitter, retry_delay(e) or 0)
                logger.warning(
                    "[gemini] %d alta demanda (tentativa %d/%d), aguardando %.1fs",
                    e.code,
                    attempt + 1,
                    total,
                    wait,
                )
                self._throttle(wait)
        # nunca deve chegar aqui; silencia o type checker
        raise RuntimeError("unreachable")  # pragma: no cover

    def generate(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.0,
        model: str | None = None,
        json_mode: bool = False,
        *,
        no_cache: bool = False,
        allow_fallback: bool = True,
        max_output_tokens: int | None = None,
    ) -> str:
        model = model or self.answer_model
        models_chain = (
            [model] + self.fallback_models if (allow_fallback and self.fallback_models) else [model]
        )
        cfg = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json" if json_mode else None,
            max_output_tokens=max_output_tokens,
        )
        has_fallback = len(models_chain) > 1
        deadline = (self._clock() + self.total_budget_s) if has_fallback else None
        # com fallback: cada modelo tem fallback_after tentativas; sem fallback: max_retries normal
        attempts_per_model = self.fallback_after if has_fallback else (self.max_retries + 1)

        last_exc: BaseException | None = None
        for idx, m in enumerate(models_chain):
            key = self.cache.key(
                op="generate",
                model=m,
                prompt=prompt,
                system=system,
                temperature=temperature,
                json_mode=json_mode,
                max_output_tokens=max_output_tokens,
            )
            if not no_cache and (hit := self.cache.get(key)) is not None:
                _cache_hits.hit = True
                _last_model.name = "" if idx == 0 else m
                return hit
            if idx == 0:
                _cache_hits.hit = False

            try:
                resp = self._call(
                    lambda mm=m: self.client.models.generate_content(
                        model=mm, contents=prompt, config=cfg
                    ),
                    label=f"generate model={m}",
                    max_retries_override=attempts_per_model - 1,
                    deadline=deadline,
                )
                text = resp.text or ""
                if text:
                    self.cache.set(key, text)
                # vazio = modelo primário; preenchido = modelo de fallback
                _last_model.name = "" if idx == 0 else m
                return text
            except BudgetExhausted:
                raise
            except QuotaExhausted:
                raise
            except (errors.APIError, CallTimeout) as e:
                last_exc = e
                if idx < len(models_chain) - 1:
                    reason = str(e.code) if isinstance(e, errors.APIError) else "timeout"
                    logger.warning(
                        "[gemini] fallback %s->%s motivo=%s", m, models_chain[idx + 1], reason
                    )

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("unreachable")  # pragma: no cover

    def embed(self, texts: list[str]) -> list[list[float]]:
        keys = [self.cache.key(op="embed", model=self.embed_model, text=t) for t in texts]
        out: list[list[float] | None] = [self.cache.get(k) for k in keys]
        missing = [i for i, v in enumerate(out) if v is None]

        for start in range(0, len(missing), EMBED_BATCH):
            idx = missing[start : start + EMBED_BATCH]
            batch = [texts[i] for i in idx]
            resp = self._call(
                lambda b=batch: self.client.models.embed_content(  # noqa: E501
                    model=self.embed_model, contents=b
                ),
                label=f"embed model={self.embed_model}",
            )
            for i, emb in zip(idx, resp.embeddings, strict=True):
                out[i] = list(emb.values)
                self.cache.set(keys[i], out[i])

        return out  # type: ignore[return-value]


@lru_cache
def default_llm() -> LLM:
    s = get_settings()
    return LLM(
        client=genai.Client(api_key=s.gemini_api_key),
        answer_model=s.answer_model,
        embed_model=s.embed_model,
        cache_dir=s.llm_cache_dir,
        rpm=s.llm_rpm,
        max_retries=s.gemini_max_retries,
        timeout_s=s.gemini_timeout_s,
        fallback_models=s.gemini_fallback_models,
        fallback_after=s.gemini_fallback_after,
        total_budget_s=s.gemini_total_budget_s,
    )


def generate(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.0,
    model: str | None = None,
    json_mode: bool = False,
    *,
    no_cache: bool = False,
    allow_fallback: bool = True,
    max_output_tokens: int | None = None,
) -> str:
    return default_llm().generate(
        prompt,
        system,
        temperature,
        model,
        json_mode,
        no_cache=no_cache,
        allow_fallback=allow_fallback,
        max_output_tokens=max_output_tokens,
    )


def embed(texts: list[str]) -> list[list[float]]:
    return default_llm().embed(texts)
