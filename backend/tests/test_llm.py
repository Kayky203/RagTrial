from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import errors

from app.llm import (
    LLM,
    CallTimeout,
    QuotaExhausted,
    RateLimiter,
    is_daily_quota,
    retry_delay,
    waited_s,
)


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.now += s


def text_resp(text):
    return SimpleNamespace(text=text)


def embed_resp(vectors):
    return SimpleNamespace(embeddings=[SimpleNamespace(values=v) for v in vectors])


def direct_run(fn, timeout_s):
    """substituto de _default_run que chama fn() diretamente, sem timeout real."""
    return fn()


def timeout_run(fn, timeout_s):
    """simula timeout: sempre levanta CallTimeout."""
    raise CallTimeout(f"timeout após {timeout_s}s")


def make_llm(tmp_path, client=None, run=None, **kw):
    t = FakeTime()
    # jitter_factor=0 por padrão: backoff determinístico nos testes
    kw.setdefault("jitter_factor", 0.0)
    llm = LLM(
        client=client or MagicMock(),
        answer_model="answer-m",
        embed_model="embed-m",
        cache_dir=tmp_path,
        sleep=t.sleep,
        clock=t.clock,
        _run=run if run is not None else direct_run,
        **kw,
    )
    return llm, t


def test_generate_passes_params(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.generate_content.return_value = text_resp("hi")

    assert llm.generate("q", system="sys", temperature=0.3) == "hi"
    kw = llm.client.models.generate_content.call_args.kwargs
    assert kw["model"] == "answer-m"
    assert kw["contents"] == "q"
    assert kw["config"].system_instruction == "sys"
    assert kw["config"].temperature == 0.3


def test_generate_model_override(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.generate_content.return_value = text_resp("ok")
    llm.generate("q", model="judge-m")
    assert llm.client.models.generate_content.call_args.kwargs["model"] == "judge-m"


def test_generate_json_mode(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.generate_content.return_value = text_resp("{}")
    llm.generate("q", json_mode=True)
    cfg = llm.client.models.generate_content.call_args.kwargs["config"]
    assert cfg.response_mime_type == "application/json"
    llm.generate("q")  # different cache key
    assert llm.client.models.generate_content.call_count == 2


def test_generate_cache_hit_skips_api(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.generate_content.return_value = text_resp("cached")
    llm.generate("q")

    # fresh instance, same dir: served from disk
    llm2, _ = make_llm(tmp_path)
    assert llm2.generate("q") == "cached"
    llm2.client.models.generate_content.assert_not_called()


def test_generate_cache_key_includes_params(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.generate_content.return_value = text_resp("x")
    llm.generate("q", temperature=0.0)
    llm.generate("q", temperature=0.5)
    llm.generate("q", system="other")
    llm.generate("q", model="judge-m")
    assert llm.client.models.generate_content.call_count == 4


def test_empty_response_not_cached(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.generate_content.return_value = text_resp(None)
    assert llm.generate("q") == ""
    llm.generate("q")
    assert llm.client.models.generate_content.call_count == 2


@pytest.mark.parametrize("code", [429, 500, 503])
def test_retries_with_backoff(tmp_path, code):
    llm, t = make_llm(tmp_path, base_delay=1.0)
    err = errors.APIError(code, {"error": {"message": "boom"}})
    llm.client.models.generate_content.side_effect = [err, err, text_resp("ok")]

    assert llm.generate("q") == "ok"
    assert t.sleeps == [1.0, 2.0]


def test_backoff_capped(tmp_path):
    llm, t = make_llm(tmp_path, base_delay=1.0, max_delay=3.0, max_retries=4)
    err = errors.APIError(429, {})
    llm.client.models.generate_content.side_effect = [err] * 4 + [text_resp("ok")]
    llm.generate("q")
    assert t.sleeps == [1.0, 2.0, 3.0, 3.0]


def test_gives_up_after_max_retries(tmp_path):
    llm, _ = make_llm(tmp_path, max_retries=2)
    llm.client.models.generate_content.side_effect = errors.APIError(503, {})
    with pytest.raises(errors.APIError):
        llm.generate("q")
    assert llm.client.models.generate_content.call_count == 3


def test_no_retry_on_4xx(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.generate_content.side_effect = errors.APIError(400, {})
    with pytest.raises(errors.APIError):
        llm.generate("q")
    assert llm.client.models.generate_content.call_count == 1


def test_embed_caches_per_text(tmp_path):
    llm, _ = make_llm(tmp_path)
    llm.client.models.embed_content.return_value = embed_resp([[1.0], [2.0]])
    assert llm.embed(["a", "b"]) == [[1.0], [2.0]]

    # only "c" is new
    llm.client.models.embed_content.return_value = embed_resp([[3.0]])
    assert llm.embed(["b", "c", "a"]) == [[2.0], [3.0], [1.0]]
    assert llm.client.models.embed_content.call_args.kwargs["contents"] == ["c"]
    assert llm.client.models.embed_content.call_args.kwargs["model"] == "embed-m"


def test_embed_batches(tmp_path, monkeypatch):
    monkeypatch.setattr("app.llm.EMBED_BATCH", 2)
    llm, _ = make_llm(tmp_path)
    llm.client.models.embed_content.side_effect = lambda model, contents: embed_resp(
        [[float(len(c))] for c in contents]
    )
    assert llm.embed(["a", "bb", "ccc"]) == [[1.0], [2.0], [3.0]]
    assert llm.client.models.embed_content.call_count == 2


def test_cache_disabled(tmp_path):
    llm = LLM(client=MagicMock(), answer_model="m", embed_model="e", cache_dir=None)
    llm.client.models.generate_content.return_value = text_resp("x")
    llm.generate("q")
    llm.generate("q")
    assert llm.client.models.generate_content.call_count == 2


def test_rate_limiter_waits_for_window():
    t = FakeTime()
    rl = RateLimiter(rpm=2, clock=t.clock, sleep=t.sleep)
    rl.acquire()
    t.now = 10
    rl.acquire()
    rl.acquire()  # 3rd call must wait until first leaves the 60s window
    assert t.sleeps == [50.0]


def test_cache_hits_skip_rate_limiter(tmp_path):
    llm, t = make_llm(tmp_path, rpm=1)
    llm.client.models.generate_content.return_value = text_resp("x")
    for _ in range(5):
        llm.generate("q")
    assert t.sleeps == []


# --- daily quota ---


def quota_error(delay=None, quota_id=None, code=429):
    details = []
    if quota_id:
        details.append(
            {
                "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                "violations": [{"quotaId": quota_id}],
            }
        )
    if delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay})
    body = {
        "error": {
            "code": code,
            "message": "quota",
            "status": "RESOURCE_EXHAUSTED",
            "details": details,
        }
    }
    return errors.ClientError(code, body)


def test_retry_delay_parsing():
    assert retry_delay(quota_error("52s")) == 52.0
    assert retry_delay(quota_error("1.5s")) == 1.5
    assert retry_delay(quota_error()) is None
    assert retry_delay(errors.ClientError(429, "not a dict")) is None


@pytest.mark.parametrize(
    "err,daily",
    [
        (quota_error("3600s"), True),  # retry delay > 5 min
        (quota_error("301s"), True),
        (quota_error("300s"), False),
        (quota_error("52s"), False),  # per-minute limit, retryable
        (quota_error(None, "GenerateRequestsPerDayPerProjectPerModel-FreeTier"), True),
        (quota_error("20s", "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"), False),
        (quota_error("3600s", code=503), False),  # only 429
    ],
)
def test_is_daily_quota(err, daily):
    assert is_daily_quota(err) is daily


def test_daily_quota_not_retried_and_no_wait(tmp_path):
    llm, t = make_llm(tmp_path)
    llm.client.models.generate_content.side_effect = quota_error("7200s")
    with pytest.raises(QuotaExhausted, match="daily quota"):
        llm.generate("q")
    assert llm.client.models.generate_content.call_count == 1
    assert t.sleeps == []


def test_short_retry_info_is_honored(tmp_path):
    llm, t = make_llm(tmp_path, base_delay=1.0)
    llm.client.models.generate_content.side_effect = [quota_error("30s"), text_resp("ok")]
    assert llm.generate("q") == "ok"
    assert t.sleeps == [30.0]  # server delay beats the 1s backoff


def test_waited_s_counts_limiter_and_backoff_sleep(tmp_path):
    llm, t = make_llm(tmp_path, rpm=1, base_delay=2.0)
    err = errors.APIError(503, {})
    llm.client.models.generate_content.side_effect = [text_resp("a"), err, text_resp("b")]
    w0 = waited_s()
    llm.generate("q1")
    llm.generate("q2")  # limiter waits 60s, fails, backoff 2s, limiter waits again
    assert waited_s() - w0 == pytest.approx(sum(t.sleeps))
    assert sum(t.sleeps) > 60


# --- timeout ---


def test_timeout_retries_then_succeeds(tmp_path):
    calls = [0]

    def run(fn, timeout_s):
        calls[0] += 1
        if calls[0] < 2:
            raise CallTimeout("timeout")
        return fn()

    llm, _ = make_llm(tmp_path, run=run, max_retries=2, base_delay=1.0)
    llm.client.models.generate_content.return_value = text_resp("ok")
    assert llm.generate("q") == "ok"
    assert calls[0] == 2


def test_timeout_exhausts_retries(tmp_path):
    llm, _ = make_llm(tmp_path, run=timeout_run, max_retries=2, base_delay=1.0)
    with pytest.raises(CallTimeout):
        llm.generate("q")


def test_503_retry_then_success(tmp_path):
    llm, _ = make_llm(tmp_path, max_retries=2, base_delay=1.0)
    err = errors.APIError(503, {})
    llm.client.models.generate_content.side_effect = [err, err, text_resp("ok")]
    assert llm.generate("q") == "ok"
    assert llm.client.models.generate_content.call_count == 3


def test_final_failure_propagates(tmp_path):
    llm, _ = make_llm(tmp_path, max_retries=2, base_delay=1.0)
    llm.client.models.generate_content.side_effect = errors.APIError(503, {})
    with pytest.raises(errors.APIError):
        llm.generate("q")
    assert llm.client.models.generate_content.call_count == 3


def test_jitter_is_added_to_backoff(tmp_path):
    llm, t = make_llm(tmp_path, max_retries=1, base_delay=10.0, max_delay=100.0, jitter_factor=0.25)
    err = errors.APIError(503, {})
    llm.client.models.generate_content.side_effect = [err, text_resp("ok")]
    llm.generate("q")
    # backoff base = 10s; jitter pode adicionar até 25% → sleep entre 10 e 12.5
    assert len(t.sleeps) == 1
    assert 10.0 <= t.sleeps[0] <= 12.5


def test_embed_timeout_retries(tmp_path):
    calls = [0]

    def run(fn, timeout_s):
        calls[0] += 1
        if calls[0] < 2:
            raise CallTimeout("timeout")
        return fn()

    llm, _ = make_llm(tmp_path, run=run, max_retries=2, base_delay=1.0)
    llm.client.models.embed_content.return_value = embed_resp([[1.0, 2.0]])
    result = llm.embed(["texto"])
    assert result == [[1.0, 2.0]]
    assert calls[0] == 2
