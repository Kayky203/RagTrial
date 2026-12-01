import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from app import main, rag
from app.config import Settings, get_settings
from app.llm import QuotaExhausted
from app.rag import ContextItem, RagResult

_TEST_SETTINGS = dict(
    _env_file=None,
    gemini_api_key="test-key",
    answer_model="test-model",
    judge_model="test-judge",
    embed_model="test-embed",
    chat_rpm=100,  # effectively unlimited
    chat_daily_cap=0,  # disabled
)


@pytest.fixture(autouse=True)
def _reset_limiters():
    main._ip_limiter.reset()
    main._daily_cap.reset()
    yield
    main._ip_limiter.reset()
    main._daily_cap.reset()


@pytest.fixture
def client():
    main.app.dependency_overrides[get_settings] = lambda: Settings(**_TEST_SETTINGS)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _ok_answer(q):
    return RagResult(answer="oi", contexts=[ContextItem(text="ctx", score=0.9)])


# --- basic ---


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_chat_success(client, monkeypatch):
    seen = []

    def fake_answer(q):
        seen.append(q)
        return _ok_answer(q)

    monkeypatch.setattr(rag, "answer", fake_answer)
    r = client.post("/chat", json={"question": "  quem é o kayky?  "})
    assert r.status_code == 200
    data = r.json()
    assert data["answer"] == "oi"
    assert data["contexts"] == [{"text": "ctx", "score": 0.9}]
    assert data["answer_model"] == "test-model"
    assert isinstance(data["latency_ms"], (int, float))
    assert seen == ["quem é o kayky?"]  # stripped before rag call


# --- input validation ---


@pytest.mark.parametrize(
    "body",
    [{}, {"question": ""}, {"question": "   "}, {"question": "x" * 501}],
)
def test_chat_validates_input(client, body):
    assert client.post("/chat", json=body).status_code == 422


def test_chat_max_500_chars(client, monkeypatch):
    monkeypatch.setattr(rag, "answer", _ok_answer)
    assert client.post("/chat", json={"question": "x" * 500}).status_code == 200
    assert client.post("/chat", json={"question": "x" * 501}).status_code == 422


# --- upstream errors map to clean 503 ---


def test_chat_upstream_429_is_503(client, monkeypatch):
    def boom(q):
        raise errors.APIError(429, {})

    monkeypatch.setattr(rag, "answer", boom)
    r = client.post("/chat", json={"question": "x"})
    assert r.status_code == 503
    data = r.json()
    assert "error" in data and "retry_after" in data
    # must not leak api keys or stack traces
    assert "test-key" not in str(data)
    assert "Traceback" not in str(data)


def test_chat_upstream_5xx_is_503(client, monkeypatch):
    def boom(q):
        raise errors.APIError(503, {})

    monkeypatch.setattr(rag, "answer", boom)
    r = client.post("/chat", json={"question": "x"})
    assert r.status_code == 503
    assert "error" in r.json()


def test_chat_daily_quota_is_503(client, monkeypatch):
    def boom(q):
        raise QuotaExhausted("daily quota exhausted")

    monkeypatch.setattr(rag, "answer", boom)
    r = client.post("/chat", json={"question": "x"})
    assert r.status_code == 503
    data = r.json()
    assert "error" in data and "retry_after" in data


def test_chat_unexpected_4xx_is_502(client, monkeypatch):
    def boom(q):
        raise errors.APIError(400, {})

    monkeypatch.setattr(rag, "answer", boom)
    r = client.post("/chat", json={"question": "x"})
    assert r.status_code == 502
    assert "test-key" not in r.text


# --- per-IP rate limit ---


def test_per_ip_rate_limit(monkeypatch):
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "chat_rpm": 2}
    )
    monkeypatch.setattr(rag, "answer", _ok_answer)
    c = TestClient(main.app)
    assert c.post("/chat", json={"question": "a"}).status_code == 200
    assert c.post("/chat", json={"question": "b"}).status_code == 200
    r = c.post("/chat", json={"question": "c"})
    assert r.status_code == 429
    assert "Retry-After" in r.headers
    data = r.json()
    assert "retry_after" in data and data["retry_after"] > 0
    main.app.dependency_overrides.clear()


# --- global daily cap ---


def test_daily_cap(monkeypatch):
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "chat_daily_cap": 1, "chat_rpm": 0}
    )
    monkeypatch.setattr(rag, "answer", _ok_answer)
    c = TestClient(main.app)
    assert c.post("/chat", json={"question": "a"}).status_code == 200
    r = c.post("/chat", json={"question": "b"})
    assert r.status_code == 503
    assert "retry_after" in r.json()
    main.app.dependency_overrides.clear()


# --- settings validation ---


def test_settings_reject_empty_model_names():
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            gemini_api_key="k",
            answer_model="",
            judge_model="j",
            embed_model="e",
        )
