"""tests for app/limits.py: daily rate-limiting."""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app import main, rag
from app.config import Settings, get_settings
from app.limits import DailyLimiter, _limiter, client_ip
from app.rag import ContextItem, RagResult

_TEST_SETTINGS = dict(
    _env_file=None,
    gemini_api_key="test-key",
    answer_model="test-model",
    judge_model="test-judge",
    embed_model="test-embed",
    chat_rpm=0,
    chat_daily_cap=0,
    cors_origins=[],
)


@pytest.fixture(autouse=True)
def _reset():
    _limiter.reset()
    main._ip_limiter.reset()
    main._daily_cap.reset()
    main.app.user_middleware.clear()
    main.app.middleware_stack = None
    yield
    _limiter.reset()
    main._ip_limiter.reset()
    main._daily_cap.reset()
    main.app.user_middleware.clear()
    main.app.middleware_stack = None


def _ok_answer(q, **_):
    return RagResult(answer="oi", contexts=[ContextItem(text="ctx", score=0.9)])


def _mock_request(headers: dict[str, str] | None = None, host: str = "127.0.0.1") -> MagicMock:
    r = MagicMock()
    h = {k.lower(): v for k, v in (headers or {}).items()}
    r.headers.get = lambda k, d="": h.get(k.lower(), d)
    r.client = MagicMock()
    r.client.host = host
    return r


# --- DailyLimiter unit tests ---


def test_ip_limit_enforced():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    assert lim.check("1.2.3.4", per_ip=2, global_cap=0) is None
    lim.record("1.2.3.4")
    assert lim.check("1.2.3.4", per_ip=2, global_cap=0) is None
    lim.record("1.2.3.4")
    assert lim.check("1.2.3.4", per_ip=2, global_cap=0) == "ip_limit"


def test_global_cap_enforced():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    lim.record("1.1.1.1")
    lim.record("2.2.2.2")
    assert lim.check("3.3.3.3", per_ip=0, global_cap=2) == "global_limit"


def test_different_ips_are_independent():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    lim.record("1.1.1.1")
    # different ip hasn't used quota
    assert lim.check("2.2.2.2", per_ip=1, global_cap=0) is None


def test_day_rollover_resets_counts():
    lim = DailyLimiter()
    today = "2024-01-01"
    lim._get_today = lambda: today  # type: ignore[method-assign]
    lim.record("1.2.3.4")
    assert lim.check("1.2.3.4", per_ip=1, global_cap=0) == "ip_limit"
    # advance to next day
    today = "2024-01-02"
    assert lim.check("1.2.3.4", per_ip=1, global_cap=0) is None


def test_zero_caps_mean_unlimited():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    for _ in range(100):
        lim.record("1.1.1.1")
    assert lim.check("1.1.1.1", per_ip=0, global_cap=0) is None


# --- DailyLimiter.remaining ---


def test_remaining_ip_limited():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    lim.record("1.2.3.4")
    assert lim.remaining("1.2.3.4", per_ip=3, global_cap=0) == 2


def test_remaining_global_limited():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    lim.record("1.1.1.1")
    lim.record("2.2.2.2")
    assert lim.remaining("3.3.3.3", per_ip=0, global_cap=5) == 3


def test_remaining_min_of_both():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    # ip used 1 of 3 -> ip_remaining=2; global used 1 of 2 -> global_remaining=1
    lim.record("1.2.3.4")
    assert lim.remaining("1.2.3.4", per_ip=3, global_cap=2) == 1


def test_remaining_unlimited():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    assert lim.remaining("1.2.3.4", per_ip=0, global_cap=0) is None


def test_remaining_never_negative():
    lim = DailyLimiter()
    lim._get_today = lambda: "2024-01-01"  # type: ignore[method-assign]
    for _ in range(5):
        lim.record("1.2.3.4")
    assert lim.remaining("1.2.3.4", per_ip=3, global_cap=0) == 0


# --- client_ip header precedence ---


def test_client_ip_uses_cf_header_in_public_mode():
    r = _mock_request(headers={"cf-connecting-ip": "1.2.3.4"}, host="10.0.0.1")
    assert client_ip(r, public_mode=True) == "1.2.3.4"


def test_client_ip_ignores_cf_header_when_not_public():
    r = _mock_request(headers={"cf-connecting-ip": "1.2.3.4"}, host="10.0.0.1")
    assert client_ip(r, public_mode=False) == "10.0.0.1"


def test_client_ip_falls_back_to_host_when_no_cf():
    r = _mock_request(host="192.168.1.1")
    assert client_ip(r, public_mode=True) == "192.168.1.1"


# --- integration: limits disabled when PUBLIC_MODE=false ---


def test_limits_disabled_when_public_mode_false(monkeypatch):
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": False, "rate_limit_per_ip": 1, "rate_limit_global": 1}
    )
    monkeypatch.setattr(rag, "answer", _ok_answer)
    c = TestClient(main.app)
    for _ in range(3):
        r = c.post("/chat", json={"question": "q"})
        assert r.status_code == 200
    main.app.dependency_overrides.clear()


def test_ip_limit_in_public_mode(monkeypatch):
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": True, "rate_limit_per_ip": 2, "rate_limit_global": 100}
    )
    monkeypatch.setattr(rag, "answer", _ok_answer)
    c = TestClient(main.app)
    assert c.post("/chat", json={"question": "q1"}).status_code == 200
    assert c.post("/chat", json={"question": "q2"}).status_code == 200
    r = c.post("/chat", json={"question": "q3"})
    assert r.status_code == 429
    data = r.json()
    assert data["code"] == "ip_limit"
    assert "message" in data
    main.app.dependency_overrides.clear()


def test_global_cap_in_public_mode(monkeypatch):
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": True, "rate_limit_per_ip": 100, "rate_limit_global": 1}
    )
    monkeypatch.setattr(rag, "answer", _ok_answer)
    c = TestClient(main.app)
    assert c.post("/chat", json={"question": "q1"}).status_code == 200
    r = c.post("/chat", json={"question": "q2"})
    assert r.status_code == 429
    assert r.json()["code"] == "global_limit"
    main.app.dependency_overrides.clear()
