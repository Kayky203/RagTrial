"""eval runner: rag.answer -> must_include check -> judge -> evals/results/<name>.json.

run from repo root:
  uv run --project backend python -m evals.run --name baseline [--limit N] [--category fact]
  uv run --project backend python -m evals.run --resume baseline   # rerun only errored cases
"""

import argparse
import re
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from app.llm import QuotaExhausted
from app.schemas import Case, Category, Judge, Run, RunConfig, RunIndex, RunIndexEntry, summarize
from evals.dataset import (
    DATASET_PATH,
    SOURCES_DIR,
    DatasetCase,
    DatasetError,
    load,
    missing_terms,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "evals" / "results"
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
RESERVED_NAMES = {"index"}

AnswerFn = Callable[[str], object]  # returns something with .answer and .contexts
JudgeFn = Callable[..., Judge]


def run_case(dc: DatasetCase, answer_fn: AnswerFn, judge_fn: JudgeFn) -> Case:
    answer, contexts, missing = "", [], []
    verdict, latency, error = None, None, None
    try:
        t0 = time.perf_counter()
        res = answer_fn(dc.question)
        latency = round((time.perf_counter() - t0) * 1000, 1)
        answer, contexts = res.answer, list(res.contexts)

        missing = missing_terms(answer, dc.must_include)
        if missing:
            # cheap deterministic fail, skip the judge call
            verdict = Judge(
                correctness=False,
                faithfulness=None,
                relevance=None,
                refusal_ok=None,
                reason=f"deterministic: answer missing required terms: {', '.join(missing)}",
            )
        else:
            verdict = judge_fn(
                question=dc.question,
                expected=dc.expected,
                answer=answer,
                contexts=contexts,
                category=dc.category,
            )
    except QuotaExhausted:
        raise  # caller aborts the remaining cases
    except Exception as e:  # record and keep going
        verdict, error = None, f"{type(e).__name__}: {e}"

    return Case(
        id=dc.id,
        category=dc.category,
        question=dc.question,
        expected=dc.expected,
        answer=answer,
        contexts=contexts,
        must_include_missing=missing,
        judge=verdict,
        latency_ms=latency,
        error=error,
    )


def error_case(dc: DatasetCase, error: str) -> Case:
    return Case(
        id=dc.id, category=dc.category, question=dc.question, expected=dc.expected, error=error
    )


def select(
    cases: list[DatasetCase], category: Category | None = None, limit: int | None = None
) -> list[DatasetCase]:
    if category is not None:
        cases = [c for c in cases if c.category == category]
    return cases[:limit] if limit is not None else cases


def case_status(case: Case) -> str:
    if case.error:
        return f"ERROR {case.error}"
    j = case.judge
    fails = [
        k
        for k in ("correctness", "faithfulness", "relevance", "refusal_ok")
        if getattr(j, k) is False
    ]
    return "pass" if not fails else "fail: " + ", ".join(fails)


def run_cases(
    name: str,
    cases: list[DatasetCase],
    answer_fn: AnswerFn,
    judge_fn: JudgeFn,
    log: Callable[[str], None] = print,
) -> list[Case]:
    """runs cases in order; on daily quota, marks the rest as errored without calling the llm."""
    results: list[Case] = []
    quota: str | None = None
    for i, dc in enumerate(cases, 1):
        if quota is not None:
            case = error_case(dc, f"skipped: {quota}")
        else:
            try:
                case = run_case(dc, answer_fn, judge_fn)
            except QuotaExhausted as e:
                quota = str(e)
                case = error_case(dc, f"QuotaExhausted: {e}")
                log(f"{quota}. skipping {len(cases) - i} remaining case(s).")
                log(f"rerun the errored cases later with: --resume {name}")
        log(f"[{i}/{len(cases)}] {dc.id}: {case_status(case)}")
        results.append(case)
    return results


def make_run(name: str, config: RunConfig, cases: list[Case]) -> Run:
    return Run(
        id=name,
        timestamp=datetime.now(UTC),
        config=config,
        cases=cases,
        summary=summarize(cases),
    )


def run_eval(
    name: str,
    cases: list[DatasetCase],
    config: RunConfig,
    answer_fn: AnswerFn,
    judge_fn: JudgeFn,
    log: Callable[[str], None] = print,
) -> Run:
    return make_run(name, config, run_cases(name, cases, answer_fn, judge_fn, log))


def write_run(run: Run, results_dir: Path = RESULTS_DIR) -> Path:
    results_dir.mkdir(parents=True, exist_ok=True)
    data = run.model_dump_json(indent=2)
    Run.model_validate_json(data)  # round-trip check before writing
    path = results_dir / f"{run.id}.json"
    path.write_text(data + "\n")
    return path


def update_index(run: Run, results_dir: Path = RESULTS_DIR) -> Path:
    path = results_dir / "index.json"
    index = RunIndex.model_validate_json(path.read_text()) if path.exists() else RunIndex(runs=[])
    entry = RunIndexEntry(
        id=run.id, timestamp=run.timestamp, config=run.config, summary=run.summary
    )
    runs = [r for r in index.runs if r.id != run.id] + [entry]
    runs.sort(key=lambda r: r.timestamp, reverse=True)
    path.write_text(RunIndex(runs=runs).model_dump_json(indent=2) + "\n")
    return path


def _pct(rate: float | None) -> str:
    return "-" if rate is None else f"{rate:.0%}"


def format_table(run: Run) -> str:
    header = ("scope", "n", "err", "judged", "correct", "faithful", "relevant", "refusal", "avg ms")
    rows = [("all", run.summary)] + [(c.value, s) for c, s in run.summary.by_category.items()]
    lines = [header]
    for scope, s in rows:
        pr = s.pass_rate
        lines.append(
            (
                scope,
                str(s.n_cases),
                str(s.n_errors),
                str(s.n_judged),
                _pct(pr.correctness),
                _pct(pr.faithfulness),
                _pct(pr.relevance),
                _pct(pr.refusal_ok),
                "-" if s.avg_latency_ms is None else f"{s.avg_latency_ms:.0f}",
            )
        )
    widths = [max(len(r[i]) for r in lines) for i in range(len(header))]
    return "\n".join("  ".join(v.ljust(w) for v, w in zip(r, widths, strict=True)) for r in lines)


def default_config() -> RunConfig:
    from app import rag
    from app.config import get_settings
    from app.judge import JUDGE_PROMPT_VERSION

    s = get_settings()
    return RunConfig(
        answer_model=s.answer_model,
        judge_model=s.judge_model,
        prompt_version=rag.PROMPT_VERSION,
        judge_prompt_version=JUDGE_PROMPT_VERSION,
        chunk_strategy=rag.CHUNK_STRATEGY,
        chunk_size=rag.CHUNK_SIZE,
        top_k=rag.TOP_K,
    )


def execute(
    name: str,
    limit: int | None = None,
    category: Category | None = None,
    *,
    dataset_path: Path = DATASET_PATH,
    sources_dir: Path = SOURCES_DIR,
    results_dir: Path = RESULTS_DIR,
    answer_fn: AnswerFn | None = None,
    judge_fn: JudgeFn | None = None,
    config: RunConfig | None = None,
    log: Callable[[str], None] = print,
) -> Run:
    if not NAME_RE.match(name) or name in RESERVED_NAMES:
        raise ValueError(f"invalid run name {name!r}")
    cases = select(load(dataset_path, sources_dir), category, limit)
    if not cases:
        raise ValueError("no cases selected")

    answer_fn, judge_fn = _deps(answer_fn, judge_fn)
    run = run_eval(name, cases, config or default_config(), answer_fn, judge_fn, log)
    return _save(run, results_dir, log)


def resume(
    name: str,
    *,
    dataset_path: Path = DATASET_PATH,
    sources_dir: Path = SOURCES_DIR,
    results_dir: Path = RESULTS_DIR,
    answer_fn: AnswerFn | None = None,
    judge_fn: JudgeFn | None = None,
    config: RunConfig | None = None,
    log: Callable[[str], None] = print,
) -> Run:
    """reruns only the errored cases of an existing run; other cases are kept as-is."""
    if not NAME_RE.match(name) or name in RESERVED_NAMES:
        raise ValueError(f"invalid run name {name!r}")
    path = results_dir / f"{name}.json"
    if not path.exists():
        raise ValueError(f"no run to resume at {path}")
    old = Run.model_validate_json(path.read_text())

    config = config or default_config()
    if config != old.config:
        changed = [k for k, v in config.model_dump().items() if getattr(old.config, k) != v]
        raise ValueError(
            f"config changed since run {name!r} ({', '.join(changed)}); start a new run"
        )

    errored = [c.id for c in old.cases if c.error is not None]
    if not errored:
        log(f"run {name!r} has no errored cases, nothing to resume")
        return old

    by_id = {dc.id: dc for dc in load(dataset_path, sources_dir)}
    gone = [i for i in errored if i not in by_id]
    if gone:
        log(f"not in dataset anymore, left as errored: {', '.join(gone)}")
    todo = [by_id[i] for i in errored if i in by_id]

    log(f"resuming {name!r}: {len(todo)} errored case(s)")
    answer_fn, judge_fn = _deps(answer_fn, judge_fn)
    redone = {c.id: c for c in run_cases(name, todo, answer_fn, judge_fn, log)}
    cases = [redone.get(c.id, c) for c in old.cases]
    return _save(make_run(name, config, cases), results_dir, log)


def _deps(answer_fn: AnswerFn | None, judge_fn: JudgeFn | None) -> tuple[AnswerFn, JudgeFn]:
    if answer_fn is None:
        from app import rag

        answer_fn = rag.answer
    if judge_fn is None:
        from app.judge import judge

        judge_fn = judge
    return answer_fn, judge_fn


def _save(run: Run, results_dir: Path, log: Callable[[str], None]) -> Run:
    log(f"wrote {write_run(run, results_dir)}")
    update_index(run, results_dir)
    return run


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--name", help="new run name (default: run-<utc timestamp>)")
    mode.add_argument("--resume", metavar="NAME", help="rerun only errored cases of NAME")
    p.add_argument("--limit", type=int)
    p.add_argument("--category", type=Category, choices=list(Category))
    args = p.parse_args(argv)
    if args.resume and (args.limit is not None or args.category is not None):
        p.error("--limit/--category can't be combined with --resume")

    try:
        if args.resume:
            run = resume(args.resume)
        else:
            name = args.name or f"run-{datetime.now(UTC):%Y%m%d-%H%M%S}"
            run = execute(name, args.limit, args.category)
    except (DatasetError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    print()
    print(format_table(run))
    if run.summary.n_errors:
        print(f"\n{run.summary.n_errors} errored case(s). retry with: --resume {run.id}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
