"""gemini wrapper: disk cache, retry with backoff on 429/5xx, rpm rate limiter."""

import hashlib
import json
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

EMBED_BATCH = 100  # max texts per embed request
DAILY_QUOTA_DELAY_S = 300  # a 429 asking to wait longer than this is treated as daily quota


_waits = threading.local()
_cache_hits = threading.local()


def waited_s() -> float:
    """seconds this thread has spent in rate-limiter / backoff sleep (monotonic counter).

    callers diff it around a block to exclude throttling from measured latency.
    """
    return getattr(_waits, "s", 0.0)


def last_was_cached() -> bool:
    """true if the most recent generate() call on this thread was served from the disk cache."""
    return getattr(_cache_hits, "hit", False)


class QuotaExhausted(Exception):
    """daily quota hit: retrying today is pointless."""


class RateLimiter:
    """sliding window: at most `rpm` calls in any 60s."""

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
        self.path = path  # none disables caching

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
        tmp.replace(self.path / f"{key}.json")  # atomic


def _error_details(e: errors.APIError) -> list[dict]:
    body = e.details if isinstance(e.details, dict) else {}
    details = body.get("error", {}).get("details", [])
    return [d for d in details if isinstance(d, dict)]


def retry_delay(e: errors.APIError) -> float | None:
    """seconds from the google.rpc.RetryInfo detail, e.g. "52s" -> 52.0."""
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
    # QuotaFailure violations name the quota, e.g. "GenerateRequestsPerDayPerProjectPerModel"
    return any(
        "PerDay" in str(v.get("quotaId", ""))
        for d in _error_details(e)
        for v in d.get("violations", [])
        if isinstance(v, dict)
    )


def is_retryable(e: errors.APIError) -> bool:
    return (e.code == 429 or e.code >= 500) and not is_daily_quota(e)


class LLM:
    def __init__(
        self,
        client: Any,
        answer_model: str,
        embed_model: str,
        cache_dir: Path | None = None,
        rpm: int = 10,
        max_retries: int = 5,
        base_delay: float = 2.0,
        max_delay: float = 60.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.client = client
        self.answer_model = answer_model
        self.embed_model = embed_model
        self.cache = DiskCache(cache_dir)
        self.limiter = RateLimiter(rpm, clock=clock, sleep=self._throttle)
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.sleep = sleep

    def _throttle(self, seconds: float) -> None:
        _waits.s = waited_s() + seconds
        self.sleep(seconds)

    def _call(self, fn: Callable[[], Any]) -> Any:
        for attempt in range(self.max_retries + 1):
            self.limiter.acquire()
            try:
                return fn()
            except errors.APIError as e:
                if is_daily_quota(e):
                    raise QuotaExhausted(
                        f"daily quota exhausted ({e.code} {e.status}): {e.message}"
                    ) from e
                if not is_retryable(e) or attempt == self.max_retries:
                    raise
                # honor the server's RetryInfo when it asks for longer than our backoff
                backoff = min(self.base_delay * 2**attempt, self.max_delay)
                self._throttle(max(backoff, retry_delay(e) or 0))

    def generate(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.0,
        model: str | None = None,
        json_mode: bool = False,
        *,
        no_cache: bool = False,
    ) -> str:
        model = model or self.answer_model
        key = self.cache.key(
            op="generate",
            model=model,
            prompt=prompt,
            system=system,
            temperature=temperature,
            json_mode=json_mode,
        )
        if not no_cache and (hit := self.cache.get(key)) is not None:
            _cache_hits.hit = True
            return hit
        _cache_hits.hit = False

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json" if json_mode else None,
        )
        resp = self._call(
            lambda: self.client.models.generate_content(model=model, contents=prompt, config=config)
        )
        text = resp.text or ""
        if text:  # don't cache empty / blocked responses
            self.cache.set(key, text)
        return text

    def embed(self, texts: list[str]) -> list[list[float]]:
        # cache per text so re-runs only embed what's new
        keys = [self.cache.key(op="embed", model=self.embed_model, text=t) for t in texts]
        out: list[list[float] | None] = [self.cache.get(k) for k in keys]
        missing = [i for i, v in enumerate(out) if v is None]

        for start in range(0, len(missing), EMBED_BATCH):
            idx = missing[start : start + EMBED_BATCH]
            batch = [texts[i] for i in idx]
            resp = self._call(
                lambda b=batch: self.client.models.embed_content(model=self.embed_model, contents=b)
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
        max_retries=s.llm_max_retries,
    )


def generate(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.0,
    model: str | None = None,
    json_mode: bool = False,
    *,
    no_cache: bool = False,
) -> str:
    return default_llm().generate(prompt, system, temperature, model, json_mode, no_cache=no_cache)


def embed(texts: list[str]) -> list[list[float]]:
    return default_llm().embed(texts)
