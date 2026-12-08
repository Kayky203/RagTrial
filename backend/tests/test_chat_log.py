"""tests for chat_log module and /chat-log endpoints."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import chat_log as cl
from app import main
from app.chat_log import ChatLogEntry, ChatVerdict, LogContextItem
from app.config import Settings, get_settings
from app.rag import ContextItem, RagResult

_TEST_SETTINGS = dict(
    _env_file=None,
    gemini_api_key="test-key",
    answer_model="test-model",
    judge_model="test-judge",
    embed_model="test-embed",
    chat_rpm=100,
    chat_daily_cap=0,
    cors_origins=[],
    chat_log=False,  # explicit: default is True but we want disabled in most tests
)

_TEST_LOG_SETTINGS = {**_TEST_SETTINGS, "chat_log": True}


@pytest.fixture(autouse=True)
def _reset():
    main._ip_limiter.reset()
    main._daily_cap.reset()
    main.app.user_middleware.clear()
    main.app.middleware_stack = None
    cl._judging.clear()
    yield
    main._ip_limiter.reset()
    main._daily_cap.reset()
    main.app.user_middleware.clear()
    main.app.middleware_stack = None
    cl._judging.clear()


@pytest.fixture
def client():
    main.app.dependency_overrides[get_settings] = lambda: Settings(**_TEST_SETTINGS)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


@pytest.fixture
def log_client():
    main.app.dependency_overrides[get_settings] = lambda: Settings(**_TEST_LOG_SETTINGS)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _make_entry(tmp_path: Path, **overrides) -> ChatLogEntry:
    entry = ChatLogEntry(
        id="20241208T120000-aabb",
        ts="2024-12-08T12:00:00+00:00",
        corpus="kayky",
        question="onde ele trabalhou?",
        answer="ele trabalhou na empresa X.",
        contexts=[LogContextItem(text="empresa X, 2020-2022", score=0.9, source="cv.md")],
        model_used="test-model",
        config={"answer_model": "test-model", "top_k": 12, "prompt_version": "answer_v1"},
    )
    for k, v in overrides.items():
        object.__setattr__(entry, k, v)
    return entry


# --- unit tests ---


def test_append_and_list_recent(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    e1 = _make_entry(tmp_path, id="id-1")
    e2 = _make_entry(tmp_path, id="id-2")
    cl.append(e1)
    cl.append(e2)
    result = cl.list_recent("kayky", limit=10)
    assert [r.id for r in result] == ["id-2", "id-1"]


def test_list_recent_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    for i in range(5):
        cl.append(_make_entry(tmp_path, id=f"id-{i}"))
    result = cl.list_recent("kayky", limit=3)
    assert len(result) == 3
    assert result[0].id == "id-4"


def test_update_judge(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    entry = _make_entry(tmp_path)
    cl.append(entry)
    verdict = ChatVerdict(faithfulness=True, relevance=True, correctness=None, reason="ok")
    updated = cl.update_judge("kayky", entry.id, verdict)
    assert updated is not None
    assert updated.judge == verdict
    # persisted: re-read
    retrieved = cl.get_entry("kayky", entry.id)
    assert retrieved is not None
    assert retrieved.judge is not None
    assert retrieved.judge.faithfulness is True


def test_update_judge_missing_id(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    verdict = ChatVerdict(faithfulness=True, relevance=True, reason="x")
    result = cl.update_judge("kayky", "nonexistent", verdict)
    assert result is None


def test_effective_chat_log_default_on():
    """chat_log=True with dev env and localhost origins → enabled."""
    s = Settings(**{**_TEST_SETTINGS, "chat_log": True})
    assert s.effective_chat_log is True


def test_effective_chat_log_forced_off_production():
    """app_env=production forces effective_chat_log to False."""
    s = Settings(**{**_TEST_SETTINGS, "chat_log": True, "app_env": "production"})
    assert s.effective_chat_log is False


def test_effective_chat_log_forced_off_public_cors():
    """non-localhost CORS origin forces effective_chat_log to False."""
    s = Settings(
        **{**_TEST_SETTINGS, "chat_log": True, "cors_origins": ["https://example.com"]}
    )
    assert s.effective_chat_log is False


def test_effective_chat_log_localhost_cors():
    """localhost/127.0.0.1 CORS origins keep effective_chat_log True."""
    s = Settings(
        **{
            **_TEST_SETTINGS,
            "chat_log": True,
            "cors_origins": ["http://localhost:5173", "http://127.0.0.1:5173"],
        }
    )
    assert s.effective_chat_log is True


def test_chat_log_status_disabled(client):
    r = client.get("/chat-log/status")
    assert r.status_code == 200
    assert r.json() == {"enabled": False}


def test_chat_log_status_enabled(log_client):
    r = log_client.get("/chat-log/status")
    assert r.status_code == 200
    assert r.json() == {"enabled": True}


def test_judge_lock():
    assert cl.acquire_judge_lock("abc") is True
    assert cl.acquire_judge_lock("abc") is False  # already locked
    cl.release_judge_lock("abc")
    assert cl.acquire_judge_lock("abc") is True  # released
    cl.release_judge_lock("abc")


def test_next_chat_case_id_empty(tmp_path):
    p = tmp_path / "test.jsonl"
    assert cl.next_chat_case_id(p) == "c01"


def test_next_chat_case_id_sequence(tmp_path):
    p = tmp_path / "test.jsonl"
    p.write_text('{"id":"c01","x":1}\n{"id":"c03","x":2}\n')
    assert cl.next_chat_case_id(p) == "c04"


def test_parse_verdict_with_correctness():
    raw = '{"faithfulness": true, "relevance": false, "correctness": true, "reason": "ok"}'
    v = cl.parse_verdict(raw)
    assert v.faithfulness is True
    assert v.relevance is False
    assert v.correctness is True


def test_parse_verdict_null_correctness():
    raw = '{"faithfulness": true, "relevance": true, "correctness": null, "reason": "passes"}'
    v = cl.parse_verdict(raw)
    assert v.correctness is None


# --- endpoint tests ---


def test_get_chat_log_disabled(client):
    r = client.get("/chat-log?corpus=kayky")
    assert r.status_code == 404


def test_get_chat_log_empty(log_client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    r = log_client.get("/chat-log?corpus=kayky")
    assert r.status_code == 200
    assert r.json() == []


def test_get_chat_log_returns_entries(log_client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    e = _make_entry(tmp_path)
    cl.append(e)
    r = log_client.get("/chat-log?corpus=kayky&limit=5")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["id"] == e.id


def test_judge_endpoint_disabled(client):
    r = client.post("/chat-log/some-id/judge", json={})
    assert r.status_code == 404


def test_judge_endpoint_not_found(log_client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    r = log_client.post("/chat-log/nonexistent/judge?corpus=kayky", json={})
    assert r.status_code == 404


def test_judge_endpoint_success(log_client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    entry = _make_entry(tmp_path)
    cl.append(entry)

    mock_verdict = '{"faithfulness": true, "relevance": true, "correctness": null, "reason": "ok"}'

    def fake_judge_entry(e, *, expected=None, generate=None, model=None):
        return cl.parse_verdict(mock_verdict)

    monkeypatch.setattr(cl, "judge_entry", fake_judge_entry)
    r = log_client.post(f"/chat-log/{entry.id}/judge?corpus=kayky", json={})
    assert r.status_code == 200
    data = r.json()
    assert data["judge"]["faithfulness"] is True
    assert data["judge"]["correctness"] is None


def test_judge_endpoint_409_concurrent(log_client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    entry = _make_entry(tmp_path)
    cl.append(entry)
    cl._judging.add(entry.id)
    r = log_client.post(f"/chat-log/{entry.id}/judge?corpus=kayky", json={})
    assert r.status_code == 409
    cl._judging.discard(entry.id)


def test_save_case_disabled(client):
    r = client.post("/chat-log/some-id/save-case", json={"expected": "x", "category": "fact"})
    assert r.status_code == 404


def test_save_case_not_found(log_client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    r = log_client.post(
        "/chat-log/nonexistent/save-case?corpus=kayky",
        json={"expected": "x", "category": "no_answer"},
    )
    assert r.status_code == 404


def test_save_case_no_answer(log_client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    entry = _make_entry(tmp_path)
    cl.append(entry)

    dataset_path = tmp_path / "datasets" / "kayky.jsonl"
    dataset_path.parent.mkdir(parents=True, exist_ok=True)

    import evals.dataset as ds_mod

    monkeypatch.setattr(ds_mod, "DATASETS_DIR", tmp_path / "datasets")

    import app.chat_log as cl_mod

    monkeypatch.setattr(cl_mod, "next_chat_case_id", lambda p: "c01")

    r = log_client.post(
        f"/chat-log/{entry.id}/save-case?corpus=kayky",
        json={"expected": "não sei", "category": "no_answer"},
    )
    assert r.status_code == 200
    assert r.json()["case_id"] == "c01"
    saved = json.loads(dataset_path.read_text().strip())
    assert saved["id"] == "c01"
    assert saved["category"] == "no_answer"


def test_chat_appends_log_when_enabled(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "RESULTS_DIR", tmp_path)
    main.app.dependency_overrides[get_settings] = lambda: Settings(**_TEST_LOG_SETTINGS)
    client = TestClient(main.app)

    import app.rag as rag_mod

    def fake_answer(q, **_):
        return RagResult(
            answer="empresa X",
            contexts=[ContextItem(text="ctx", score=0.9, source="cv.md")],
        )

    monkeypatch.setattr(rag_mod, "answer", fake_answer)
    r = client.post("/chat", json={"question": "onde trabalhou?", "corpus_id": "kayky"})
    main.app.dependency_overrides.clear()
    assert r.status_code == 200
    entries = cl.list_recent("kayky")
    assert len(entries) == 1
    assert entries[0].question == "onde trabalhou?"
