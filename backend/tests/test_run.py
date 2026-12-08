import json
from pathlib import Path

import jsonschema
import pytest

from app import rag
from app.llm import LLM, QuotaExhausted
from app.rag import ContextItem, RagResult
from app.schemas import Judge, Run, RunConfig, RunIndex
from evals import run as run_mod
from evals.dataset import DatasetCase
from evals.run import execute, format_table, main, rebuild_index, resume, run_case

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
    ctx = [ContextItem(text="ctx", score=0.9)]
    return RagResult(answer=f"answer to {question}, in 2021", contexts=ctx)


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

    assert (run.summary.n_cases, run.summary.n_errors, run.summary.n_judged) == (4, 1, 3)
    assert run.summary.pass_rate.correctness == 1.0  # errored f2 excluded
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
    assert lines[0].split()[:4] == ["scope", "n", "err", "judged"]
    assert lines[1].split()[:4] == ["all", "4", "1", "3"]
    assert any(line.startswith("no_answer") for line in lines)


# --- daily quota abort ---


class QuotaAfter:
    """judge that works n times, then hits the daily quota."""

    def __init__(self, n):
        self.n = n
        self.calls = 0

    def __call__(self, **kw):
        self.calls += 1
        if self.calls > self.n:
            raise QuotaExhausted("daily quota exhausted (429 RESOURCE_EXHAUSTED): quota")
        return FakeJudge()(**kw)


def test_daily_quota_aborts_remaining_and_writes_partial_run(env):
    judge = QuotaAfter(1)
    ds, sources, results = env
    run = execute(
        "q",
        dataset_path=ds,
        sources_dir=sources,
        results_dir=results,
        answer_fn=fake_answer,
        judge_fn=judge,
        config=CONFIG,
        log=lambda _: None,
    )
    # f1 judged, f2 rag error (normal), s1 hits quota, n1 skipped without any call
    assert judge.calls == 2
    by_id = {c.id: c for c in run.cases}
    assert by_id["f1"].error is None
    assert by_id["f2"].error == "RuntimeError: rag down"
    assert by_id["s1"].error.startswith("QuotaExhausted:")
    assert by_id["n1"].error.startswith("skipped: daily quota")
    assert (results / "q.json").exists()
    assert [
        r.id for r in RunIndex.model_validate_json((results / "index.json").read_text()).runs
    ] == ["q"]
    assert run.summary.n_errors == 3 and run.summary.pass_rate.correctness == 1.0


# --- resume ---


def test_resume_only_touches_errored(env):
    ds, sources, results = env
    first = go(env, "r")  # f2 errored ("boom" question)
    old = {c.id: c for c in first.cases}

    asked, judge = [], FakeJudge()

    def fixed_answer(q):
        asked.append(q)
        return RagResult(answer="recovered 2021", contexts=[ContextItem(text="ctx", score=0.9)])

    run = resume(
        "r",
        dataset_path=ds,
        sources_dir=sources,
        results_dir=results,
        answer_fn=fixed_answer,
        judge_fn=judge,
        config=CONFIG,
        log=lambda _: None,
    )
    assert asked == ["boom"]  # only the errored case was rerun
    assert [c["question"] for c in judge.calls] == ["boom"]
    assert [c.id for c in run.cases] == ["f1", "f2", "s1", "n1"]  # order kept
    for i in ("f1", "s1", "n1"):
        assert run.cases[[c.id for c in run.cases].index(i)] == old[i]  # untouched
    f2 = run.cases[1]
    assert f2.error is None and f2.answer == "recovered 2021"
    assert run.summary.n_errors == 0 and run.summary.n_judged == 4

    saved = Run.model_validate_json((results / "r.json").read_text())
    assert saved == run
    [entry] = RunIndex.model_validate_json((results / "index.json").read_text()).runs
    assert entry.summary == run.summary


def test_resume_refuses_changed_config(env):
    ds, sources, results = env
    go(env, "r")
    with pytest.raises(ValueError, match="answer_model"):
        resume(
            "r",
            dataset_path=ds,
            sources_dir=sources,
            results_dir=results,
            answer_fn=fake_answer,
            judge_fn=FakeJudge(),
            config=CONFIG.model_copy(update={"answer_model": "other"}),
            log=lambda _: None,
        )


def test_resume_missing_run(env):
    with pytest.raises(ValueError, match="no run to resume"):
        resume("nope", results_dir=env[2], config=CONFIG, log=lambda _: None)


def test_resume_cli_rejects_filters():
    with pytest.raises(SystemExit):
        main(["--resume", "x", "--limit", "1"])
    with pytest.raises(SystemExit):
        main(["--resume", "x", "--name", "y"])


# --- index rebuild ---


def strip_n_judged(summary: dict) -> dict:
    """mimic a summary written before n_judged existed."""
    summary.pop("n_judged")
    for cat in summary["by_category"].values():
        cat.pop("n_judged")
    return summary


def make_legacy(results, name="run-001"):
    """legacy run file + legacy index entry, both without n_judged."""
    results.mkdir(parents=True, exist_ok=True)
    run = run_mod.make_run(name, CONFIG, [run_case(dc(), fake_answer, FakeJudge())])
    data = json.loads(run.model_dump_json())
    strip_n_judged(data["summary"])
    (results / f"{name}.json").write_text(json.dumps(data))
    entry = {k: data[k] for k in ("id", "timestamp", "config", "summary")}
    (results / "index.json").write_text(json.dumps({"runs": [entry]}))
    return run


def index_ids(results):
    return [r.id for r in RunIndex.model_validate_json((results / "index.json").read_text()).runs]


def test_legacy_index_auto_rebuilt_on_next_run(env):
    results = env[2]
    make_legacy(results)
    with pytest.raises(ValueError):  # the original bug
        RunIndex.model_validate_json((results / "index.json").read_text())

    logs = []
    ds, sources, _ = env
    execute(
        "new",
        dataset_path=ds,
        sources_dir=sources,
        results_dir=results,
        answer_fn=fake_answer,
        judge_fn=FakeJudge(),
        config=CONFIG,
        log=logs.append,
    )
    assert any("rebuilding" in m for m in logs)
    assert index_ids(results) == ["new", "run-001"]
    index = json.loads((results / "index.json").read_text())
    assert all("n_judged" in r["summary"] for r in index["runs"])
    # legacy run file got its summary recomputed too
    assert "n_judged" in json.loads((results / "run-001.json").read_text())["summary"]


def test_rebuild_index_lists_run_001_and_recomputes_summary(tmp_path):
    results = tmp_path / "results"
    legacy = make_legacy(results)
    # stored summary is wrong on purpose: rebuild must recompute from cases
    data = json.loads((results / "run-001.json").read_text())
    data["summary"]["n_cases"] = 999
    (results / "run-001.json").write_text(json.dumps(data))
    (results / "sample.json").write_text((ROOT / "evals" / "results" / "sample.json").read_text())
    (results / "broken.json").write_text('{"id": "broken"}')

    logs = []
    index = rebuild_index(results, log=logs.append)

    assert [r.id for r in index.runs] == ["run-001"]  # sample + broken excluded
    assert index.runs[0].summary == legacy.summary
    assert index.runs[0].summary.n_judged == 1
    assert any("skipping broken.json" in m for m in logs)
    assert Run.model_validate_json((results / "run-001.json").read_text()).summary.n_cases == 1
    jsonschema.validate(
        json.loads((results / "index.json").read_text()),
        json.loads((ROOT / "evals" / "index.schema.json").read_text()),
    )


def test_rebuild_index_leaves_fresh_run_files_untouched(tmp_path):
    results = tmp_path / "results"
    results.mkdir()
    run = run_mod.make_run("fresh", CONFIG, [run_case(dc(), fake_answer, FakeJudge())])
    run_mod.write_run(run, results)
    before = (results / "fresh.json").stat().st_mtime_ns
    logs = []
    rebuild_index(results, log=logs.append)
    assert (results / "fresh.json").stat().st_mtime_ns == before
    assert not any("refreshed" in m for m in logs)


def test_rebuild_index_cli(tmp_path, monkeypatch, capsys):
    results_root = tmp_path / "results"
    corpus_dir = results_root / "kayky"
    make_legacy(corpus_dir)
    monkeypatch.setattr(
        run_mod, "corpus_results_dir", lambda cid=run_mod.DEFAULT_CORPUS: results_root / cid
    )
    assert main(["--rebuild-index"]) == 0
    assert "run-001" in capsys.readouterr().out
    assert index_ids(corpus_dir) == ["run-001"]
    with pytest.raises(SystemExit):
        main(["--rebuild-index", "--limit", "1"])


def test_sample_name_reserved(env):
    with pytest.raises(ValueError):
        go(env, "sample")


# --- rag overrides ---


def test_overrides_recorded_in_config(env):
    run = go(env, overrides={"top_k": 8, "chunk_strategy": "size", "prompt_version": "answer_v1"})
    assert (run.config.top_k, run.config.chunk_strategy) == (8, "size")
    saved = Run.model_validate_json((env[2] / "t1.json").read_text())
    assert saved.config.top_k == 8 and saved.config.chunk_strategy == "size"
    [entry] = RunIndex.model_validate_json((env[2] / "index.json").read_text()).runs
    assert entry.config.top_k == 8


def test_none_overrides_keep_defaults(env):
    run = go(env, overrides={"top_k": None, "chunk_strategy": None, "prompt_version": None})
    # corpus_hash is computed at run time; only check the overridable fields are unchanged
    for field in ("top_k", "chunk_strategy", "prompt_version"):
        assert getattr(run.config, field) == getattr(CONFIG, field)
    assert run.config.corpus_hash  # was computed from tmp sources


@pytest.mark.parametrize(
    "overrides,match",
    [
        ({"prompt_version": "answer_v999"}, "unknown prompt version"),
        ({"top_k": 0}, "top_k"),
        ({"chunk_strategy": "words"}, "chunk_strategy"),
        ({"answer_model": "x"}, "not overridable"),
    ],
)
def test_bad_overrides_rejected(env, overrides, match):
    with pytest.raises(ValueError, match=match):
        go(env, overrides=overrides)


def test_default_top_k_is_12():
    """Settings.rag_top_k defaults to 12 (the new system default)."""
    from app.config import Settings

    s = Settings(
        _env_file=None,
        gemini_api_key="k",
        answer_model="a",
        judge_model="j",
        embed_model="e",
    )
    assert s.rag_top_k == 12


def test_answer_v2_prompt_loads_and_version_recorded(env):
    """answer_v2.md exists and --prompt-version answer_v2 is stored in the run config."""
    from app.rag import PROMPTS_DIR

    assert (PROMPTS_DIR / "answer_v2.md").exists(), "answer_v2.md must exist"
    run = go(env, overrides={"prompt_version": "answer_v2"})
    assert run.config.prompt_version == "answer_v2"
    saved = Run.model_validate_json((env[2] / "t1.json").read_text())
    assert saved.config.prompt_version == "answer_v2"


def test_effective_config_drives_rag(env, monkeypatch):
    seen = []

    def fake_rag_answer(question, **kw):
        seen.append(kw)
        return RagResult(answer="a 2021", contexts=[ContextItem(text="c", score=0.8)])

    monkeypatch.setattr(rag, "answer", fake_rag_answer)
    ds, sources, results = env
    run = execute(
        "eff",
        limit=1,
        dataset_path=ds,
        sources_dir=sources,
        results_dir=results,
        judge_fn=FakeJudge(),  # no answer_fn: built from the effective config
        config=CONFIG,
        overrides={"top_k": 2, "chunk_strategy": "size"},
        log=lambda _: None,
    )
    expected = {
        "corpus_id": "kayky",
        "top_k": 2,
        "chunk_strategy": "size",
        "chunk_size": 500,
        "prompt_version": "answer_v1",
        "pdf_extract_mode": "layout",
        "no_cache": False,
        "allow_fallback": False,
    }
    assert seen == [expected]
    config_keys = {"top_k", "chunk_strategy", "chunk_size", "prompt_version"}
    assert {k: getattr(run.config, k) for k in config_keys} == {
        k: v for k, v in expected.items() if k in config_keys
    }


def test_resume_replays_stored_rag_config(env, monkeypatch):
    first = go(env, "r", overrides={"top_k": 7})  # f2 errors
    assert first.summary.n_errors == 1
    seen = []
    monkeypatch.setattr(
        rag, "answer", lambda q, **kw: seen.append(kw) or RagResult(answer="ok 2021", contexts=[])
    )
    ds, sources, results = env
    run = resume(
        "r",
        dataset_path=ds,
        sources_dir=sources,
        results_dir=results,
        judge_fn=FakeJudge(),
        config=CONFIG,  # env config has top_k=4: not a conflict, stored 7 is replayed
        log=lambda _: None,
    )
    assert [kw["top_k"] for kw in seen] == [7]
    assert run.config.top_k == 7 and run.summary.n_errors == 0


def test_cli_rejects_overrides_with_resume():
    with pytest.raises(SystemExit):
        main(["--resume", "x", "--top-k", "3"])
    with pytest.raises(SystemExit):
        main(["--rebuild-index", "--prompt-version", "answer_v1"])


# --- latency ---


class FakeTime:
    def __init__(self):
        self.now = 0.0

    def clock(self):
        return self.now

    def sleep(self, s):
        self.now += s


def test_latency_excludes_rate_limiter_sleep():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    t = FakeTime()
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text="x")
    llm = LLM(client, "m", "e", cache_dir=None, rpm=1, sleep=t.sleep, clock=t.clock)

    def answer_fn(q):
        llm.generate("first")
        t.now += 0.3  # real work
        llm.generate("second")  # rpm=1: limiter sleeps ~59.7s
        t.now += 0.2
        return RagResult(answer="a 2021", contexts=[])

    case = run_case(dc(), answer_fn, FakeJudge(), clock=t.clock)
    assert t.now > 60  # the sleep did happen
    assert case.latency_ms == 500.0  # but isn't counted


# --- cached flag ---


def test_run_case_reads_cached_flag_from_result():
    """run_case sets case.cached=True when the answer result has cached=True."""

    def cached_answer(q: str) -> RagResult:
        return RagResult(answer=f"answer to {q}, in 2021", contexts=[], cached=True)

    c = run_case(dc(), cached_answer, FakeJudge())
    assert c.cached is True


def test_run_case_cached_defaults_false():
    c = run_case(dc(), fake_answer, FakeJudge())
    assert c.cached is False


def test_stats_avg_latency_excludes_cached():
    """stats().avg_latency_ms is the mean of non-cached calls only."""
    from app.schemas import Case, Category
    from app.schemas import stats as compute_stats

    cases = [
        Case(
            id="a",
            category=Category.fact,
            question="q",
            expected="e",
            latency_ms=100.0,
            cached=False,
        ),
        Case(
            id="b",
            category=Category.fact,
            question="q",
            expected="e",
            latency_ms=500.0,
            cached=True,
        ),
    ]
    s = compute_stats(cases)
    assert s.avg_latency_ms == 100.0  # only the non-cached case counts


def test_stats_avg_latency_null_when_all_cached():
    """stats().avg_latency_ms is null when every case was a cache hit."""
    from app.schemas import Case, Category
    from app.schemas import stats as compute_stats

    cases = [
        Case(
            id="a",
            category=Category.fact,
            question="q",
            expected="e",
            latency_ms=50.0,
            cached=True,
        ),
    ]
    s = compute_stats(cases)
    assert s.avg_latency_ms is None


# --- corpus abstraction ---


def test_corpus_id_recorded_in_run(env):
    run = go(env)
    assert run.config.corpus_id == "kayky"
    saved = Run.model_validate_json((env[2] / "t1.json").read_text())
    assert saved.config.corpus_id == "kayky"


def test_corpus_isolation_separate_index(monkeypatch):
    """different corpus_ids use separate index cache entries."""
    from app import rag

    built = []
    orig = rag.build_index

    def counting_build(sources_dir, **kw):
        built.append(sources_dir.parent.name)  # corpus dir name = corpus_id
        return orig(sources_dir, **kw)

    monkeypatch.setattr(rag, "build_index", counting_build)
    rag.reset_index()
    try:
        rag.get_index("kayky")
        rag.get_index("kayky")  # cached: no second build
        assert built == ["kayky"]
    finally:
        rag.reset_index()


def test_corpus_cli_flag(monkeypatch):
    """--corpus flag is passed through to execute."""
    seen_corpora = []

    def fake_execute(name, *a, corpus_id=run_mod.DEFAULT_CORPUS, **kw):
        seen_corpora.append(corpus_id)
        raise SystemExit(0)  # stop after capturing the arg

    monkeypatch.setattr(run_mod, "execute", fake_execute)
    with pytest.raises(SystemExit):
        main(["--name", "c1", "--corpus", "kayky"])
    assert seen_corpora == ["kayky"]


def test_legacy_run_loads_with_default_corpus_id():
    """a run without corpus_id in its JSON is loaded with corpus_id='kayky'."""
    data = {
        "id": "legacy",
        "timestamp": "2024-01-01T00:00:00Z",
        "config": {
            "answer_model": "a",
            "judge_model": "j",
            "prompt_version": "answer_v1",
            "judge_prompt_version": "judge_v1",
            "chunk_strategy": "section",
            "chunk_size": 500,
            "top_k": 4,
            "corpus_hash": "",
            "dataset_version": "",
        },
        "cases": [],
        "summary": {
            "n_cases": 0,
            "n_errors": 0,
            "n_judged": 0,
            "pass_rate": {
                "correctness": None,
                "faithfulness": None,
                "relevance": None,
                "refusal_ok": None,
            },
            "avg_latency_ms": None,
            "by_category": {},
        },
    }
    run = Run.model_validate(data)
    assert run.config.corpus_id == "kayky"
