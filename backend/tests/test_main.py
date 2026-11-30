import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from app import main, rag
from app.config import Settings
from app.llm import QuotaExhausted
from app.rag import RagResult


@pytest.fixture
def client():
    return TestClient(main.app)


def test_chat_calls_rag_answer(client, monkeypatch):
    seen = []

    def fake_answer(q):
        seen.append(q)
        return RagResult(answer="oi", contexts=["ctx"])

    monkeypatch.setattr(rag, "answer", fake_answer)
    r = client.post("/chat", json={"question": "  quem é o kayky?  "})
    assert r.status_code == 200
    assert r.json() == {"answer": "oi", "contexts": ["ctx"]}
    assert seen == ["quem é o kayky?"]


@pytest.mark.parametrize("body", [{}, {"question": ""}, {"question": "x" * 2001}])
def test_chat_validates_input(client, body):
    assert client.post("/chat", json=body).status_code == 422


def test_chat_model_error_is_502(client, monkeypatch):
    def boom(q):
        raise errors.APIError(503, {})

    monkeypatch.setattr(rag, "answer", boom)
    assert client.post("/chat", json={"question": "x"}).status_code == 502


def test_chat_daily_quota_is_429(client, monkeypatch):
    def boom(q):
        raise QuotaExhausted("daily quota exhausted")

    monkeypatch.setattr(rag, "answer", boom)
    assert client.post("/chat", json={"question": "x"}).status_code == 429


def test_settings_reject_empty_model_names():
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            gemini_api_key="k",
            answer_model="",
            judge_model="j",
            embed_model="e",
        )
