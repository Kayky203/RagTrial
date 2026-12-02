from app.schemas import Case, Judge, RunConfig
from evals.compare import compare, format_comparison, main
from evals.run import make_run, write_run

CONFIG = RunConfig(
    answer_model="a",
    judge_model="j",
    prompt_version="answer_v1",
    judge_prompt_version="judge_v1",
    chunk_strategy="section",
    chunk_size=500,
    top_k=4,
)


def J(c=True, f=True, r=True, refusal=None):
    return Judge(correctness=c, faithfulness=f, relevance=r, refusal_ok=refusal, reason="x")


def case(id, judge=None, category="fact", error=None):
    return Case(
        id=id, category=category, question="q", expected="e", judge=judge, error=error, latency_ms=1
    )


def runs():
    a = make_run(
        "run-001",
        CONFIG,
        [
            case("c1", J(c=False)),  # will be fixed
            case("c2", J()),  # will break
            case("c3", J()),  # unchanged
            case("c4", J(c=False, f=None, r=None)),  # deterministic fail -> judged pass
            case("c5", error="boom"),  # errored in a
            case("n1", J(refusal=False), category="no_answer"),
            case("gone", J()),
        ],
    )
    b = make_run(
        "run-002",
        CONFIG.model_copy(update={"top_k": 8}),
        [
            case("c1", J()),
            case("c2", J(c=False, f=False)),
            case("c3", J()),
            case("c4", J()),
            case("c5", J()),
            case("n1", J(refusal=True), category="no_answer"),
            case("new", J()),
        ],
    )
    return a, b


def test_compare_flips():
    cmp = compare(*runs())
    fixed = {(f.case_id, f.criterion) for f in cmp.fixed}
    broken = {(f.case_id, f.criterion) for f in cmp.broken}
    assert fixed == {("c1", "correctness"), ("c4", "correctness"), ("n1", "refusal_ok")}
    assert broken == {("c2", "correctness"), ("c2", "faithfulness")}
    # null -> bool (c4 faithfulness) is not a flip; errored case not compared
    assert ("c4", "faithfulness") not in fixed
    assert cmp.errored == ["c5"]
    assert cmp.only_a == ["gone"] and cmp.only_b == ["new"]
    assert cmp.config_diff == {"top_k": (4, 8)}


def test_format_comparison_deltas_and_flips():
    text = format_comparison(compare(*runs()))
    assert "top_k: 4 -> 8" in text
    # deltas over 6 common cases (gone/new excluded)
    # a common correctness: c1(F),c2(T),c3(T),c4(F),n1(T) = 3/5 = 60.0%; c5 errored
    # b common correctness: c2(F),c1/c3/c4/c5/n1(T) = 5/6 = 83.3%
    line = next(ln for ln in text.splitlines() if ln.split()[:2] == ["all", "correctness"])
    assert line.split()[2:] == ["60.0%", "83.3%", "+23.3pp"]
    assert "fail -> pass (3):" in text and "c1: correctness" in text
    assert "pass -> fail (2):" in text and "c2: correctness, faithfulness" in text
    assert "not compared (errored in a run): c5" in text
    # warning and verdicts for exclusive cases
    assert "case sets differ" in text
    assert "gone: pass" in text
    assert "new: pass" in text


def test_identical_runs():
    a, _ = runs()
    cmp = compare(a, a)
    assert cmp.flips == [] and cmp.config_diff == {}
    assert "config: identical" in format_comparison(cmp)


def test_compare_common_case_stats():
    """common_summary_a/b reflect only the cases present in both runs."""
    a, b = runs()
    cmp = compare(a, b)
    # common cases: c1,c2,c3,c4,c5,n1 — 'gone' excluded from a, 'new' from b
    assert cmp.common_summary_a is not None
    assert cmp.common_summary_b is not None
    assert cmp.common_summary_a.n_cases == 6
    assert cmp.common_summary_b.n_cases == 6


def test_compare_no_warning_when_sets_identical():
    a, _ = runs()
    text = format_comparison(compare(a, a))
    assert "case sets differ" not in text


def test_compare_exclusive_cases_show_verdicts():
    """only_a/only_b sections include per-case verdicts, not just ids."""
    a, b = runs()
    text = format_comparison(compare(a, b))
    # gone is in A only, judge=J() -> pass
    assert "only in run-001 (1):" in text
    assert "  gone: pass" in text
    # new is in B only, judge=J() -> pass
    assert "only in run-002 (1):" in text
    assert "  new: pass" in text


def test_compare_exclusive_error_case_shows_error_verdict():
    """an error-only exclusive case shows 'error' as verdict."""
    a, b = runs()
    # inject an errored case that's only in a
    a_with_errored_exclusive = make_run(
        "run-001x",
        CONFIG,
        list(a.cases) + [case("erronly", error="boom")],
    )
    cmp = compare(a_with_errored_exclusive, b)
    text = format_comparison(cmp)
    assert "erronly: error" in text


def test_corpus_hash_warning_when_hashes_differ():
    a, _ = runs()
    b_new_corpus = make_run(
        "run-002b",
        CONFIG.model_copy(update={"corpus_hash": "aabbccdd11223344"}),
        list(a.cases),
    )
    a_with_hash = make_run(
        "run-001b",
        CONFIG.model_copy(update={"corpus_hash": "0011223344556677"}),
        list(a.cases),
    )
    text = format_comparison(compare(a_with_hash, b_new_corpus))
    assert "warn: corpus changed" in text


def test_no_corpus_hash_warning_when_hashes_match():
    a, _ = runs()
    same_hash = "0011223344556677"
    ra = make_run("run-001c", CONFIG.model_copy(update={"corpus_hash": same_hash}), list(a.cases))
    rb = make_run("run-002c", CONFIG.model_copy(update={"corpus_hash": same_hash}), list(a.cases))
    text = format_comparison(compare(ra, rb))
    assert "warn: corpus changed" not in text


def test_no_corpus_hash_warning_when_hash_empty():
    # old runs without corpus_hash (empty string) should not trigger the warning
    a, _ = runs()
    text = format_comparison(compare(a, a))
    assert "warn: corpus changed" not in text


def test_cli(tmp_path, capsys):
    a, b = runs()
    write_run(a, tmp_path)
    write_run(b, tmp_path)
    assert main(["run-001", "run-002", "--results", str(tmp_path)]) == 0
    assert "pass -> fail (2):" in capsys.readouterr().out
    assert main(["run-001", "nope", "--results", str(tmp_path)]) == 1
