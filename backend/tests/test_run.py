import json
from pathlib import Path

import jsonschema
import pytest

from app.rag import RagResult
from app.schemas import Judge, Run, RunConfig, RunIndex
from evals.dataset import DatasetCase
from evals.run import execute, format_table, run_case

ROOT = Path(__file__).resolve().parents[2]
CONFIG = RunConfig(
    answer_model="a",
    judge_model="j",
    prompt_version="answer_v1",
    judge_prompt_version="judge_v1",
    chunk_strategy="section",
    chunk_size=500,
    top_k=4,
)


def dc(id="f1", category="fact", must_include=()):
    return DatasetCase(
        id=id,
        category=category,
        question=f"question {id}",
        expected="expected 2021",
        source=None if category == "no_answer" else "cv.md",
        must_include=list(must_include),
    )


def fake_answer(question):
    if "boom" in question:
        raise RuntimeError("rag down")
    return RagResult(answer=f"answer to {question}, in 2021", contexts=["ctx"])


class FakeJudge:
    def __init__(self):
        self.calls = []

    def __call__(self, **kw):
        self.calls.append(kw)
        no_answer = kw["category"] == "no_answer"
        return Judge(
            correctness=True,
            faithfulness=True,
            relevance=True,
            refusal_ok=True if no_answer else None,
            reason="fine",
        )


def test_run_case_ok():
    j = FakeJudge()
    case = run_case(dc(must_include=["2021"]), fake_answer, j)
    assert case.error is None and case.judge.correctness is True
    assert case.answer.startswith("answer to") and case.contexts == ["ctx"]
    assert case.latency_ms is not None and case.latency_ms >= 0
    assert j.calls[0]["contexts"] == ["ctx"] and j.calls[0]["expected"] == "expected 2021"


def test_must_include_missing_fails_without_judge():
    j = FakeJudge()
    case = run_case(dc(must_include=["2021", "Acme"]), fake_answer, j)
    assert j.calls == []
    assert case.must_include_missing == ["Acme"]
    assert case.judge.correctness is False
    assert case.judge.faithfulness is None and case.judge.relevance is None
    assert "Acme" in case.judge.reason


def test_rag_error_recorded():
    case = run_case(dc(id="boom"), fake_answer, FakeJudge())
    assert case.error == "RuntimeError: rag down"
    assert case.judge is None and case.latency_ms is None


def test_judge_error_recorded_keeps_answer():
    def bad_judge(**kw):
        raise ValueError("bad json")

    case = run_case(dc(), fake_answer, bad_judge)
    assert case.error == "ValueError: bad json"
    assert case.answer and case.latency_ms is not None


@pytest.fixture
def env(tmp_path):
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "cv.md").write_text("x")
    rows = [
        {
            "id": "f1",
            "category": "fact",
            "question": "q1",
            "expected": "e",
            "source": "cv.md",
        },
        {
            "id": "f2",
            "category": "fact",
            "question": "boom",
            "expected": "e",
            "source": "cv.md",
        },
        {
            "id": "s1",
            "category": "synthesis",
            "question": "q3",
            "expected": "e",
            "source": "cv.md",
        },
        {"id": "n1", "category": "no_answer", "question": "q4", "expected": "e"},
    ]
    ds = tmp_path / "dataset.jsonl"
    ds.write_text("\n".join(json.dumps(r) for r in rows))
    return ds, sources, tmp_path / "results"


def go(env, name="t1", **kw):
    ds, sources, results = env
    return execute(
        name,
        dataset_path=ds,
        sources_dir=sources,
        results_dir=results,
        answer_fn=fake_answer,
        judge_fn=FakeJudge(),
        config=CONFIG,
        log=lambda _: None,
        **kw,
    )


def test_execute_writes_valid_results(env):
    run = go(env)
    path = env[2] / "t1.json"
    data = json.loads(path.read_text())
    schema = json.loads((ROOT / "evals" / "results.schema.json").read_text())
    jsonschema.validate(data, schema)
    assert Run.model_validate(data) == run

    assert run.summary.n_cases == 4 and run.summary.n_errors == 1
    assert run.summary.pass_rate.correctness == 0.75
    assert run.summary.pass_rate.refusal_ok == 1.0
    assert run.config.judge_prompt_version == "judge_v1"


def test_execute_filters(env):
    assert [c.id for c in go(env, category="fact").cases] == ["f1", "f2"]
    assert [c.id for c in go(env, limit=1).cases] == ["f1"]


def test_index_updated_and_deduplicated(env):
    go(env, "a")
    go(env, "b")
    go(env, "a")  # re-run replaces entry
    index_path = env[2] / "index.json"
    index = RunIndex.model_validate_json(index_path.read_text())
    assert [r.id for r in index.runs] == ["a", "b"]  # newest first
    schema = json.loads((ROOT / "evals" / "index.schema.json").read_text())
    jsonschema.validate(json.loads(index_path.read_text()), schema)


@pytest.mark.parametrize("name", ["../x", "index", "a b", ""])
def test_rejects_bad_names(env, name):
    with pytest.raises(ValueError):
        go(env, name)


def test_format_table(env):
    table = format_table(go(env))
    lines = table.splitlines()
    assert lines[0].split()[:3] == ["scope", "n", "err"]
    assert lines[1].split()[:3] == ["all", "4", "1"]
    assert any(line.startswith("no_answer") for line in lines)
