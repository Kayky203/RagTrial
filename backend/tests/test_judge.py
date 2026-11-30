import json

import pytest

from app.judge import JUDGE_PROMPT_VERSION, JudgeError, judge, load_rubric, parse
from app.schemas import Category

VALID = {"correctness": True, "faithfulness": False, "relevance": True, "reason": "ok"}


def out(**kw):
    return json.dumps({**VALID, **kw})


class FakeGenerate:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, prompt, **kw):
        self.calls.append({"prompt": prompt, **kw})
        return self.responses.pop(0)


def run_judge(gen, category="fact", **kw):
    return judge("q?", "exp", "ans", ["ctx"], category, generate=gen, model="judge-m", **kw)


def test_parse_valid():
    j = parse(out(), Category.fact)
    assert (j.correctness, j.faithfulness, j.relevance, j.reason) == (True, False, True, "ok")


def test_parse_strips_fences_and_ignores_extra_keys():
    j = parse(f"```json\n{out(extra=1)}\n```", Category.fact)
    assert j.correctness is True


@pytest.mark.parametrize("raw", ["not json", "[]", json.dumps({"correctness": True}), ""])
def test_parse_invalid(raw):
    with pytest.raises(ValueError):
        parse(raw, Category.fact)


@pytest.mark.parametrize("category", ["fact", "synthesis"])
def test_refusal_ok_forced_null_for_answerable(category):
    assert parse(out(refusal_ok=False), Category(category)).refusal_ok is None


def test_refusal_ok_kept_for_no_answer():
    assert parse(out(refusal_ok=False), Category.no_answer).refusal_ok is False
    assert parse(out(refusal_ok=True), Category.no_answer).refusal_ok is True


def test_refusal_ok_required_for_no_answer():
    with pytest.raises(ValueError):
        parse(out(refusal_ok=None), Category.no_answer)


def test_judge_call_params():
    gen = FakeGenerate(out())
    j = run_judge(gen)
    assert j.correctness is True
    call = gen.calls[0]
    assert call["model"] == "judge-m"
    assert call["temperature"] == 0.0
    assert call["json_mode"] is True
    assert call["system"] == load_rubric(JUDGE_PROMPT_VERSION)
    sent = json.loads(call["prompt"])
    assert sent == {
        "category": "fact",
        "question": "q?",
        "expected": "exp",
        "answer": "ans",
        "contexts": ["ctx"],
    }


def test_judge_retries_once_on_invalid_json():
    gen = FakeGenerate("oops", out())
    assert run_judge(gen).correctness is True
    assert len(gen.calls) == 2
    # retry prompt differs, so the cached bad output isn't reused
    assert gen.calls[1]["prompt"] != gen.calls[0]["prompt"]
    assert "invalid" in gen.calls[1]["prompt"]


def test_judge_retries_when_no_answer_missing_refusal():
    gen = FakeGenerate(out(), out(refusal_ok=True))
    assert run_judge(gen, category="no_answer").refusal_ok is True
    assert len(gen.calls) == 2


def test_judge_raises_after_second_invalid():
    gen = FakeGenerate("oops", "still bad")
    with pytest.raises(JudgeError):
        run_judge(gen)
    assert len(gen.calls) == 2


def test_rubric_file_exists_and_mentions_all_criteria():
    rubric = load_rubric()
    for key in ("correctness", "faithfulness", "relevance", "refusal_ok", "reason"):
        assert key in rubric
