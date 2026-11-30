import json
from pathlib import Path

import jsonschema

from app.export_schema import SCHEMAS, TS_PATH, render_json, render_ts
from app.schemas import Case, Judge, Run, summarize

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "evals" / "results" / "sample.json"
RESULTS_SCHEMA = ROOT / "evals" / "results.schema.json"


def J(c=True, f=True, r=True, refusal=None):
    return Judge(correctness=c, faithfulness=f, relevance=r, refusal_ok=refusal, reason="x")


def case(id, category="fact", judge=None, latency=100.0, error=None):
    return Case(
        id=id,
        category=category,
        question="q",
        expected="e",
        judge=judge,
        latency_ms=latency,
        error=error,
    )


def test_sample_run_validates():
    run = Run.model_validate_json(SAMPLE.read_text())
    assert {c.category for c in run.cases} == {"fact", "synthesis", "no_answer"}


def test_sample_matches_exported_json_schema():
    jsonschema.validate(json.loads(SAMPLE.read_text()), json.loads(RESULTS_SCHEMA.read_text()))


def test_sample_summary_matches_cases():
    run = Run.model_validate_json(SAMPLE.read_text())
    assert run.summary == summarize(run.cases)


def test_summary_math():
    cases = [
        case("a", judge=J(), latency=100),
        case("b", judge=J(c=False, f=False), latency=300),
        case("c", judge=J(c=False, f=None, r=None)),  # deterministic fail
        case("d", error="boom", latency=None),  # errored: excluded from every rate
        case("e", category="no_answer", judge=J(refusal=True), latency=200),
        case("f", category="no_answer", judge=J(c=False, refusal=False), latency=600),
        case("g", category="no_answer", error="quota", latency=None),
    ]
    s = summarize(cases)
    assert (s.n_cases, s.n_errors, s.n_judged) == (7, 2, 5)
    assert s.pass_rate.correctness == round(2 / 5, 4)  # d, g excluded
    assert s.pass_rate.faithfulness == round(3 / 4, 4)  # d, g and c (not evaluated) excluded
    assert s.pass_rate.relevance == 1.0
    assert s.pass_rate.refusal_ok == 0.5  # e, f only
    assert s.avg_latency_ms == 260.0  # (100+300+100+200+600)/5, errored cases have none

    fact = s.by_category["fact"]
    assert (fact.n_cases, fact.n_errors, fact.n_judged) == (4, 1, 3)
    assert fact.pass_rate.correctness == round(1 / 3, 4)
    assert fact.pass_rate.refusal_ok is None
    assert s.by_category["no_answer"].pass_rate.refusal_ok == 0.5
    assert "synthesis" not in s.by_category


def test_errors_are_not_failures():
    s = summarize([case("x", category="no_answer", error="boom", latency=None)])
    assert (s.n_errors, s.n_judged) == (1, 0)
    assert s.pass_rate.refusal_ok is None and s.pass_rate.correctness is None
    assert s.avg_latency_ms is None

    s = summarize([case("a", judge=J()), case("b", error="boom")])
    assert s.pass_rate.correctness == 1.0  # the error doesn't drag the rate down


def test_summarize_empty():
    s = summarize([])
    assert s.n_cases == 0 and s.avg_latency_ms is None
    assert s.pass_rate.correctness is None and s.by_category == {}


def test_exported_files_up_to_date():
    # fails if schemas.py changed without re-running: uv run python -m app.export_schema
    for path, model in SCHEMAS.items():
        assert json.loads(path.read_text()) == json.loads(render_json(model)), path
    assert TS_PATH.read_text() == render_ts()
