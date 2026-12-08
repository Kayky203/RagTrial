"""tests for POST /judge-chat."""

import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Settings, get_settings

_TEST_SETTINGS = dict(
    _env_file=None,
    gemini_api_key="test-key",
    answer_model="test-model",
    judge_model="test-judge",
    embed_model="test-embed",
    chat_rpm=100,
    chat_daily_cap=0,
    cors_origins=[],
)


@pytest.fixture(autouse=True)
def _reset():
    main._ip_limiter.reset()
    main._daily_cap.reset()
    main.app.user_middleware.clear()
    main.app.middleware_stack = None
    yield
    main._ip_limiter.reset()
    main._daily_cap.reset()
    main.app.user_middleware.clear()
    main.app.middleware_stack = None


@pytest.fixture
def client():
    main.app.dependency_overrides[get_settings] = lambda: Settings(**_TEST_SETTINGS)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def test_judge_chat_success(client, monkeypatch):
    mock_raw = json.dumps(
        {"faithfulness": True, "relevance": True, "correctness": None, "reason": "looks good"}
    )

    import app.llm as llm_mod

    monkeypatch.setattr(llm_mod, "generate", lambda *a, **kw: mock_raw)

    r = client.post(
        "/judge-chat",
        json={
            "question": "onde ele trabalhou?",
            "answer": "trabalhou na empresa X",
            "contexts": ["empresa X, 2020-2022"],
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["faithfulness"] is True
    assert data["relevance"] is True
    assert data["reason"] == "looks good"
    # stateless: only faithfulness + relevance + reason (no correctness)
    assert "correctness" not in data


def test_judge_chat_question_too_long(client):
    r = client.post(
        "/judge-chat",
        json={
            "question": "x" * 501,
            "answer": "y",
            "contexts": [],
        },
    )
    assert r.status_code == 422


def test_judge_chat_llm_error(client, monkeypatch):
    import app.llm as llm_mod

    def _raise(*a, **kw):
        raise RuntimeError("quota")

    monkeypatch.setattr(llm_mod, "generate", _raise)

    r = client.post(
        "/judge-chat",
        json={"question": "x", "answer": "y", "contexts": ["ctx"]},
    )
    assert r.status_code == 503


def test_judge_chat_bad_json_retries(client, monkeypatch):
    """llm returns bad json first, valid on retry."""
    import app.llm as llm_mod

    calls = []

    def fake_generate(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            return "not json at all"
        return json.dumps({"faithfulness": False, "relevance": True, "reason": "retry ok"})

    monkeypatch.setattr(llm_mod, "generate", fake_generate)

    r = client.post(
        "/judge-chat",
        json={"question": "q", "answer": "a", "contexts": []},
    )
    assert r.status_code == 200
    assert r.json()["faithfulness"] is False
    assert len(calls) == 2
