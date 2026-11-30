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
    # correctness: a 4/6 judged pass (c2, c3, n1, gone; c5 errored) = 66.7%, b 6/7 = 85.7%
    line = next(ln for ln in text.splitlines() if ln.split()[:2] == ["all", "correctness"])
    assert line.split()[2:] == ["66.7%", "85.7%", "+19.0pp"]
    assert "fail -> pass (3):" in text and "c1: correctness" in text
    assert "pass -> fail (2):" in text and "c2: correctness, faithfulness" in text
    assert "not compared (errored in a run): c5" in text


def test_identical_runs():
    a, _ = runs()
    cmp = compare(a, a)
    assert cmp.flips == [] and cmp.config_diff == {}
    assert "config: identical" in format_comparison(cmp)


def test_cli(tmp_path, capsys):
    a, b = runs()
    write_run(a, tmp_path)
    write_run(b, tmp_path)
    assert main(["run-001", "run-002", "--results", str(tmp_path)]) == 0
    assert "pass -> fail (2):" in capsys.readouterr().out
    assert main(["run-001", "nope", "--results", str(tmp_path)]) == 1
