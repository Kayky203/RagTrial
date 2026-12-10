import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from app import main, rag
from app.config import Settings, get_settings
from app.limits import _limiter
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
    cors_origins=[],  # disabled; CORS tests set this explicitly
)


@pytest.fixture(autouse=True)
def _reset_limiters():
    main._ip_limiter.reset()
    main._daily_cap.reset()
    _limiter.reset()
    # reset middleware so CORS tests start clean and don't bleed into each other
    main.app.user_middleware.clear()
    main.app.middleware_stack = None
    yield
    main._ip_limiter.reset()
    main._daily_cap.reset()
    _limiter.reset()
    main.app.user_middleware.clear()
    main.app.middleware_stack = None


@pytest.fixture
def client():
    main.app.dependency_overrides[get_settings] = lambda: Settings(**_TEST_SETTINGS)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _ok_answer(q, **_):
    return RagResult(answer="oi", contexts=[ContextItem(text="ctx", score=0.9)])


# --- basic ---


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_chat_success(client, monkeypatch):
    seen = []

    def fake_answer(q, **_):
        seen.append(q)
        return _ok_answer(q)

    monkeypatch.setattr(rag, "answer", fake_answer)
    r = client.post("/chat", json={"question": "  quem é o kayky?  "})
    assert r.status_code == 200
    data = r.json()
    assert data["answer"] == "oi"
    assert data["contexts"][0]["text"] == "ctx" and data["contexts"][0]["score"] == 0.9
    assert data["answer_model"] == "test-model"
    assert isinstance(data["latency_ms"], (int, float))
    assert seen == ["quem é o kayky?"]  # stripped before rag call


# --- input validation ---


@pytest.mark.parametrize(
    "body",
    [{}, {"question": ""}, {"question": "   "}, {"question": "x" * 301}],
)
def test_chat_validates_input(client, body):
    assert client.post("/chat", json=body).status_code == 422


def test_chat_extra_fields_rejected(client):
    assert client.post("/chat", json={"question": "q", "extra": "x"}).status_code == 422


def test_chat_control_chars_rejected(client):
    assert client.post("/chat", json={"question": "q\x00evil"}).status_code == 422


def test_chat_max_question_chars(client, monkeypatch):
    monkeypatch.setattr(rag, "answer", _ok_answer)
    # max_question_chars=300 (default in _TEST_SETTINGS)
    assert client.post("/chat", json={"question": "x" * 300}).status_code == 200
    assert client.post("/chat", json={"question": "x" * 301}).status_code == 422


# --- upstream errors map to clean 503 ---


def test_chat_upstream_429_is_503(client, monkeypatch):
    def boom(q, **_):
        raise errors.APIError(429, {})

    monkeypatch.setattr(rag, "answer", boom)
    r = client.post("/chat", json={"question": "x"})
    assert r.status_code == 503
    data = r.json()
    assert data.get("erro") == "alta_demanda"
    assert "mensagem" in data
    # must not leak api keys or stack traces
    assert "test-key" not in str(data)
    assert "Traceback" not in str(data)


def test_chat_upstream_5xx_is_503(client, monkeypatch):
    def boom(q, **_):
        raise errors.APIError(503, {})

    monkeypatch.setattr(rag, "answer", boom)
    r = client.post("/chat", json={"question": "x"})
    assert r.status_code == 503
    assert r.json().get("erro") == "alta_demanda"


def test_chat_daily_quota_is_503(client, monkeypatch):
    def boom(q, **_):
        raise QuotaExhausted("daily quota exhausted")

    monkeypatch.setattr(rag, "answer", boom)
    r = client.post("/chat", json={"question": "x"})
    assert r.status_code == 503
    data = r.json()
    assert data.get("erro") == "alta_demanda" and "mensagem" in data


def test_chat_unexpected_4xx_is_502(client, monkeypatch):
    def boom(q, **_):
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


def test_settings_public_mode_defaults():
    s = Settings(**_TEST_SETTINGS)
    assert s.public_mode is False
    assert s.rate_limit_per_ip == 5
    assert s.rate_limit_global == 100
    assert s.max_question_chars == 300
    assert s.max_output_tokens == 1024


def test_settings_public_mode_toggle(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "GEMINI_API_KEY=k\nANSWER_MODEL=a\nJUDGE_MODEL=j\nEMBED_MODEL=e\n"
        "PUBLIC_MODE=true\nPUBLIC_CORS_ORIGINS=https://example.com\n"
    )
    s = Settings(_env_file=str(env))
    assert s.public_mode is True
    assert s.public_cors_origins == ["https://example.com"]
    assert s.active_cors_origins == ["https://example.com"]


def test_judge_chat_404_in_public_mode():
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": True}
    )
    c = TestClient(main.app)
    r = c.post("/judge-chat", json={"question": "q", "answer": "a", "contexts": []})
    assert r.status_code == 404
    main.app.dependency_overrides.clear()


# --- GET /limits ---


def test_limits_non_public(client):
    r = client.get("/limits")
    assert r.status_code == 200
    assert r.json() == {"public_mode": False}


def test_limits_public():
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": True, "rate_limit_per_ip": 5, "rate_limit_global": 100}
    )
    c = TestClient(main.app)
    r = c.get("/limits", headers={"cf-connecting-ip": "1.2.3.4"})
    assert r.status_code == 200
    data = r.json()
    assert data["public_mode"] is True
    assert data["limit"] == 5
    assert data["remaining"] == 5  # none used yet
    main.app.dependency_overrides.clear()


def test_limits_does_not_consume_quota():
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": True, "rate_limit_per_ip": 5, "rate_limit_global": 100}
    )
    c = TestClient(main.app)
    for _ in range(3):
        c.get("/limits", headers={"cf-connecting-ip": "1.2.3.4"})
    r = c.get("/limits", headers={"cf-connecting-ip": "1.2.3.4"})
    assert r.json()["remaining"] == 5  # unchanged
    main.app.dependency_overrides.clear()


def test_chat_remaining_in_response(monkeypatch):
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": True, "rate_limit_per_ip": 5, "rate_limit_global": 100}
    )
    monkeypatch.setattr(rag, "answer", _ok_answer)
    c = TestClient(main.app)
    r = c.post("/chat", json={"question": "q"}, headers={"cf-connecting-ip": "1.2.3.4"})
    assert r.status_code == 200
    assert r.json()["remaining"] == 4  # 5-1=4
    main.app.dependency_overrides.clear()


def test_chat_remaining_decrements(monkeypatch):
    main.app.dependency_overrides[get_settings] = lambda: Settings(
        **{**_TEST_SETTINGS, "public_mode": True, "rate_limit_per_ip": 5, "rate_limit_global": 100}
    )
    monkeypatch.setattr(rag, "answer", _ok_answer)
    c = TestClient(main.app)
    r1 = c.post("/chat", json={"question": "q1"}, headers={"cf-connecting-ip": "5.5.5.5"})
    r2 = c.post("/chat", json={"question": "q2"}, headers={"cf-connecting-ip": "5.5.5.5"})
    assert r1.json()["remaining"] == 4
    assert r2.json()["remaining"] == 3
    main.app.dependency_overrides.clear()


def test_chat_remaining_none_when_private(client, monkeypatch):
    monkeypatch.setattr(rag, "answer", _ok_answer)
    r = client.post("/chat", json={"question": "q"})
    assert r.status_code == 200
    assert r.json()["remaining"] is None


# --- cors settings parsing ---


def test_settings_cors_from_env_file(tmp_path):
    # verifies that pydantic-settings reads CORS_ORIGINS from .env (not os.getenv)
    env = tmp_path / ".env"
    env.write_text(
        "GEMINI_API_KEY=k\nANSWER_MODEL=a\nJUDGE_MODEL=j\nEMBED_MODEL=e\n"
        "CORS_ORIGINS=https://example.com,https://www.example.com\n"
    )
    s = Settings(_env_file=str(env))
    assert s.cors_origins == ["https://example.com", "https://www.example.com"]


def test_settings_cors_json_list_from_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "GEMINI_API_KEY=k\nANSWER_MODEL=a\nJUDGE_MODEL=j\nEMBED_MODEL=e\n"
        'CORS_ORIGINS=["https://a.example","https://b.example"]\n'
    )
    s = Settings(_env_file=str(env))
    assert s.cors_origins == ["https://a.example", "https://b.example"]


def test_settings_cors_empty_string_gives_empty_list():
    s = Settings(**{**_TEST_SETTINGS, "cors_origins": ""})
    assert s.cors_origins == []


def test_settings_cors_dev_defaults():
    # when cors_origins is absent, Field default kicks in -> dev origins
    env_fields = {k: v for k, v in _TEST_SETTINGS.items() if k != "cors_origins"}
    s = Settings(**env_fields)
    assert "localhost:5173" in s.cors_origins[0]


# --- cors middleware ---


def _add_cors(origins: list[str]) -> None:
    """add CORSMiddleware directly (middleware_stack is None after _reset_limiters)."""
    from fastapi.middleware.cors import CORSMiddleware

    main.app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )


def test_cors_allowed_origin():
    _add_cors(["http://allowed.example"])
    c = TestClient(main.app)
    r = c.get("/health", headers={"Origin": "http://allowed.example"})
    assert r.headers.get("access-control-allow-origin") == "http://allowed.example"


def test_cors_disallowed_origin():
    _add_cors(["http://allowed.example"])
    c = TestClient(main.app)
    r = c.get("/health", headers={"Origin": "http://nope.example"})
    assert "access-control-allow-origin" not in r.headers


def test_cors_preflight():
    _add_cors(["http://allowed.example"])
    c = TestClient(main.app)
    r = c.options(
        "/health",
        headers={
            "Origin": "http://allowed.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.headers.get("access-control-allow-origin") == "http://allowed.example"


def test_cors_no_origins_configured():
    # _reset_limiters cleared user_middleware -> no CORS middleware -> no header
    c = TestClient(main.app)
    r = c.get("/health", headers={"Origin": "http://anywhere.example"})
    assert "access-control-allow-origin" not in r.headers


# --- corpus endpoints ---


def test_chat_default_corpus_works(client, monkeypatch):
    monkeypatch.setattr(rag, "answer", _ok_answer)
    r = client.post("/chat", json={"question": "quem é kayky?"})
    assert r.status_code == 200


def test_chat_explicit_corpus_valid(client, monkeypatch):
    monkeypatch.setattr(rag, "answer", _ok_answer)
    r = client.post("/chat", json={"question": "q", "corpus_id": "kayky"})
    assert r.status_code == 200


def test_chat_unknown_corpus_404(client):
    r = client.post("/chat", json={"question": "q", "corpus_id": "nope"})
    assert r.status_code == 404
    assert "nope" in r.json().get("detail", "")


def test_get_corpora(client):
    r = client.get("/corpora")
    assert r.status_code == 200
    corpora = r.json()
    assert isinstance(corpora, list)
    assert any(c["id"] == "kayky" for c in corpora)
    kayky = next(c for c in corpora if c["id"] == "kayky")
    assert "name" in kayky and "description" in kayky and "suggested_questions" in kayky
