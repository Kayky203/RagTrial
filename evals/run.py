"""eval runner: rag.answer -> must_include check -> judge -> evals/results/<name>.json.

run from repo root:
  uv run --project backend python -m evals.run --name baseline [--limit N] [--category fact]
  uv run --project backend python -m evals.run --resume baseline   # rerun only errored cases
  uv run --project backend python -m evals.run --rebuild-index     # regenerate index.json

rag overrides (recorded in run config): --top-k N --chunk-strategy section|size --prompt-version V
"""

import argparse
import json
import re
import sys
import time
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, get_args

from app import rag
from app.llm import QuotaExhausted, waited_s
from app.schemas import (
    Case,
    Category,
    ChunkStrategy,
    Judge,
    Run,
    RunConfig,
    RunIndex,
    RunIndexEntry,
    summarize,
)
from evals.dataset import (
    DATASET_VERSION,
    DEFAULT_CORPUS,
    DatasetCase,
    DatasetError,
    corpus_dataset_path,
    forbidden_terms,
    load,
    missing_terms,
)

ROOT = Path(__file__).resolve().parents[1]
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
# sample.json is a schema fixture, not a real run: never indexed
RESERVED_NAMES = {"index", "sample"}

# homographs excluídos do conjunto PT para evitar falsos positivos:
#   "do"/"a" → preposição/artigo PT, mas ambíguos com EN (removidos antes)
#   "os" → artigo PT plural, mas colide com "OS" (sistema operacional) em EN
_EN_STOPS = frozenset(
    "the is are was were has have does do what which who how when where why did can "
    "could would should tell me about his her their your my in on at to from with "
    "and or not it he she they we you a an of for by been be had than that this "
    "there these those".split()
)
_PT_STOPS = frozenset(
    "o a as um uma que de da em no na por para com e nao se ele ela seu sua "
    "seus suas qual quais quem como quando onde porque ja foi tem ter teve sao dos "
    "das ao aos mais mas pelo pela pelos pelas isso este esta esses essas voce "
    "nos eles elas".split()
)


def detect_lang(text: str) -> Literal["en", "pt"] | None:
    """heurística de stopwords: "en", "pt" ou None (desconhecido).

    retorna None quando empate ou zero hits; None não é falha no runner.
    """
    nfkd = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(c for c in nfkd if not unicodedata.combining(c))
    words = re.findall(r"[a-z]+", ascii_text)
    en_count = sum(1 for w in words if w in _EN_STOPS)
    pt_count = sum(1 for w in words if w in _PT_STOPS)
    if en_count == pt_count:  # empate (incluindo 0 == 0)
        return None
    return "en" if en_count > pt_count else "pt"


def corpus_results_dir(corpus_id: str = DEFAULT_CORPUS) -> Path:
    return ROOT / "evals" / "results" / corpus_id


# default results dir for the default corpus
RESULTS_DIR = corpus_results_dir(DEFAULT_CORPUS)

AnswerFn = Callable[[str], object]  # returns something with .answer and .contexts
JudgeFn = Callable[..., Judge]

# rag settings the cli can override; everything else in RunConfig comes from env / code
OVERRIDABLE = ("top_k", "chunk_strategy", "prompt_version")


def run_case(
    dc: DatasetCase,
    answer_fn: AnswerFn,
    judge_fn: JudgeFn,
    clock: Callable[[], float] = time.perf_counter,
    waited: Callable[[], float] = waited_s,
) -> Case:
    answer, contexts, missing, forbidden = "", [], [], []
    verdict, latency, error = None, None, None
    cached = False
    model_used: str | None = None
    try:
        t0, w0 = clock(), waited()
        res = answer_fn(dc.question)
        # exclude rate-limiter / backoff sleep: latency = time actually spent working
        elapsed = (clock() - t0) - (waited() - w0)
        latency = round(max(elapsed, 0.0) * 1000, 1)
        answer, contexts = res.answer, [c.text for c in res.contexts]
        cached = getattr(res, "cached", False)
        model_used = getattr(res, "model_used", None) or None

        missing = missing_terms(answer, dc.must_include)
        forbidden = forbidden_terms(answer, dc.must_not_include)

        def _fmt(item):
            return "[" + " | ".join(item) + "]" if isinstance(item, list) else item

        lang_fail: str | None = None
        if dc.expected_lang is not None:
            got = detect_lang(answer)
            # None = desconhecido (margem insuficiente): não é falha
            if got is not None and got != dc.expected_lang:
                lang_fail = f"wrong language: expected {dc.expected_lang}, got {got}"

        if missing or forbidden or lang_fail:
            reason_parts = []
            if missing:
                reason_parts.append(
                    "answer missing required terms: " + ", ".join(_fmt(i) for i in missing)
                )
            if forbidden:
                reason_parts.append("answer contains forbidden terms: " + ", ".join(forbidden))
            if lang_fail:
                reason_parts.append(lang_fail)
            # cheap deterministic fail, skip the judge call
            verdict = Judge(
                correctness=False,
                faithfulness=None,
                relevance=None,
                refusal_ok=None,
                reason="deterministic: " + "; ".join(reason_parts),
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
        must_not_include_found=forbidden,
        judge=verdict,
        latency_ms=latency,
        cached=cached,
        error=error,
        model_used=model_used,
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


def write_run(run: Run, results_dir: Path | None = None) -> Path:
    eff_results = results_dir or corpus_results_dir(run.config.corpus_id)
    eff_results.mkdir(parents=True, exist_ok=True)
    data = run.model_dump_json(indent=2)
    Run.model_validate_json(data)  # round-trip check before writing
    path = eff_results / f"{run.id}.json"
    path.write_text(data + "\n")
    return path


def load_run(path: Path) -> tuple[Run, bool]:
    """loads a run, recomputing its summary from cases with the current summarize().

    returns (run, stale) where stale = stored summary differs (e.g. predates a schema change).
    raises ValueError if config or cases don't match the current schema.
    """
    data = json.loads(path.read_text())
    stored = data.pop("summary", None)
    cases = [Case.model_validate(c) for c in data.get("cases", [])]
    run = Run.model_validate({**data, "cases": cases, "summary": summarize(cases)})
    return run, stored != run.summary.model_dump(mode="json")


def rebuild_index(
    results_dir: Path | None = None,
    corpus_id: str = DEFAULT_CORPUS,
    log: Callable[[str], None] = print,
) -> RunIndex:
    """regenerates index.json from every results/<corpus_id>/<name>.json."""
    eff_results = results_dir or corpus_results_dir(corpus_id)
    entries = []
    for path in sorted(eff_results.glob("*.json")):
        if path.stem in RESERVED_NAMES:
            continue
        try:
            run, stale = load_run(path)
        except ValueError as e:
            log(f"skipping {path.name}: not a valid run ({str(e).splitlines()[0]})")
            continue
        if run.id != path.stem:
            log(f"skipping {path.name}: id {run.id!r} doesn't match file name")
            continue
        if stale:
            write_run(run, eff_results)
            log(f"refreshed summary in {path.name}")
        entries.append(
            RunIndexEntry(
                id=run.id, timestamp=run.timestamp, config=run.config, summary=run.summary
            )
        )
    entries.sort(key=lambda r: r.timestamp, reverse=True)
    index = RunIndex(runs=entries)
    (eff_results / "index.json").write_text(index.model_dump_json(indent=2) + "\n")
    log(f"rebuilt index.json: {len(entries)} run(s)")
    return index


def update_index(
    run: Run, results_dir: Path | None = None, log: Callable[[str], None] = print
) -> Path:
    eff_results = results_dir or corpus_results_dir(run.config.corpus_id)
    path = eff_results / "index.json"
    try:
        index = (
            RunIndex.model_validate_json(path.read_text()) if path.exists() else RunIndex(runs=[])
        )
    except ValueError as e:
        # e.g. legacy entries missing a newer summary field. the run file is already written,
        # so a rebuild picks it up
        log(f"index.json invalid ({str(e).splitlines()[0]}), rebuilding from run files")
        rebuild_index(eff_results, log=log)
        return path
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


def default_config(corpus_id: str = DEFAULT_CORPUS) -> RunConfig:
    from app.config import get_settings
    from app.judge import JUDGE_PROMPT_VERSION

    s = get_settings()
    return RunConfig(
        answer_model=s.answer_model,
        judge_model=s.judge_model,
        prompt_version=s.rag_prompt_version,
        judge_prompt_version=JUDGE_PROMPT_VERSION,
        chunk_strategy=rag.CHUNK_STRATEGY,
        chunk_size=rag.CHUNK_SIZE,
        top_k=s.rag_top_k,
        corpus_id=corpus_id,
    )


def apply_overrides(config: RunConfig, overrides: dict | None) -> RunConfig:
    """returns the effective config; validates values and that the prompt file exists."""
    overrides = {k: v for k, v in (overrides or {}).items() if v is not None}
    unknown = set(overrides) - set(OVERRIDABLE)
    if unknown:
        raise ValueError(f"not overridable: {', '.join(sorted(unknown))}")
    config = RunConfig.model_validate({**config.model_dump(), **overrides})
    if not rag.prompt_path(config.prompt_version).exists():
        raise ValueError(f"unknown prompt version {config.prompt_version!r}")
    return config


def rag_answer_fn(
    config: RunConfig,
    *,
    no_cache: bool = False,
    allow_fallback: bool = False,
) -> AnswerFn:
    """rag.answer bound to the run config, so recorded config == what actually ran."""

    def answer(question: str) -> rag.RagResult:
        return rag.answer(
            question,
            corpus_id=config.corpus_id,
            top_k=config.top_k,
            chunk_strategy=config.chunk_strategy,
            chunk_size=config.chunk_size,
            prompt_version=config.prompt_version,
            pdf_extract_mode=config.pdf_extract_mode,
            no_cache=no_cache,
            allow_fallback=allow_fallback,
        )

    return answer


def execute(
    name: str,
    limit: int | None = None,
    category: Category | None = None,
    *,
    corpus_id: str = DEFAULT_CORPUS,
    no_cache: bool = False,
    allow_fallback: bool = False,
    dataset_path: Path | None = None,
    sources_dir: Path | None = None,
    results_dir: Path | None = None,
    answer_fn: AnswerFn | None = None,
    judge_fn: JudgeFn | None = None,
    config: RunConfig | None = None,
    overrides: dict | None = None,
    log: Callable[[str], None] = print,
) -> Run:
    if not NAME_RE.match(name) or name in RESERVED_NAMES:
        raise ValueError(f"invalid run name {name!r}")
    eff_sources = sources_dir or rag._corpus_sources_dir(corpus_id)
    eff_dataset = dataset_path or corpus_dataset_path(corpus_id)
    eff_results = results_dir or corpus_results_dir(corpus_id)
    config = apply_overrides(config or default_config(corpus_id), overrides)
    config = config.model_copy(
        update={
            "corpus_id": corpus_id,
            "corpus_hash": rag._corpus_hash_from_dir(
                eff_sources, config.chunk_strategy, config.pdf_extract_mode
            ),
            "dataset_version": DATASET_VERSION,
        }
    )
    cases = select(load(eff_dataset, eff_sources), category, limit)
    if not cases:
        raise ValueError("no cases selected")

    answer_fn, judge_fn = _deps(
        answer_fn, judge_fn, config, no_cache=no_cache, allow_fallback=allow_fallback
    )
    run = run_eval(name, cases, config, answer_fn, judge_fn, log)
    return _save(run, eff_results, log)


def resume(
    name: str,
    *,
    corpus_id: str = DEFAULT_CORPUS,
    dataset_path: Path | None = None,
    sources_dir: Path | None = None,
    results_dir: Path | None = None,
    answer_fn: AnswerFn | None = None,
    judge_fn: JudgeFn | None = None,
    config: RunConfig | None = None,
    log: Callable[[str], None] = print,
) -> Run:
    """reruns only the errored cases of an existing run; other cases are kept as-is."""
    if not NAME_RE.match(name) or name in RESERVED_NAMES:
        raise ValueError(f"invalid run name {name!r}")
    eff_results = results_dir or corpus_results_dir(corpus_id)
    path = eff_results / f"{name}.json"
    if not path.exists():
        raise ValueError(f"no run to resume at {path}")
    old = Run.model_validate_json(path.read_text())

    # derive corpus from stored run; override overrides this
    run_corpus = old.config.corpus_id
    eff_sources = sources_dir or rag._corpus_sources_dir(run_corpus)
    eff_dataset = dataset_path or corpus_dataset_path(run_corpus)

    # rag settings are replayed from the stored config; env-derived ones must still match
    # corpus_id, corpus_hash, pdf_extract_mode, dataset_version are corpus/computed: excluded
    _RESUME_SKIP = {"corpus_id", "corpus_hash", "pdf_extract_mode", "dataset_version"}
    current = config or default_config(run_corpus)
    changed = [
        k
        for k, v in current.model_dump().items()
        if k not in OVERRIDABLE and k not in _RESUME_SKIP and getattr(old.config, k) != v
    ]
    if changed:
        raise ValueError(
            f"config changed since run {name!r} ({', '.join(changed)}); start a new run"
        )

    errored = [c.id for c in old.cases if c.error is not None]
    if not errored:
        log(f"run {name!r} has no errored cases, nothing to resume")
        return old

    by_id = {dc.id: dc for dc in load(eff_dataset, eff_sources)}
    gone = [i for i in errored if i not in by_id]
    if gone:
        log(f"not in dataset anymore, left as errored: {', '.join(gone)}")
    todo = [by_id[i] for i in errored if i in by_id]

    log(f"resuming {name!r}: {len(todo)} errored case(s)")
    answer_fn, judge_fn = _deps(answer_fn, judge_fn, old.config)
    redone = {c.id: c for c in run_cases(name, todo, answer_fn, judge_fn, log)}
    cases = [redone.get(c.id, c) for c in old.cases]
    return _save(make_run(name, old.config, cases), eff_results, log)


def _deps(
    answer_fn: AnswerFn | None,
    judge_fn: JudgeFn | None,
    config: RunConfig,
    *,
    no_cache: bool = False,
    allow_fallback: bool = False,
) -> tuple[AnswerFn, JudgeFn]:
    if answer_fn is None:
        answer_fn = rag_answer_fn(config, no_cache=no_cache, allow_fallback=allow_fallback)
    if judge_fn is None:
        from app.config import get_corpus_meta
        from app.judge import judge

        meta = get_corpus_meta(config.corpus_id)
        subject = meta.subject if meta else ""

        def judge_fn(**kw):  # type: ignore[misc]
            return judge(**kw, subject=subject)

    return answer_fn, judge_fn


def _save(run: Run, results_dir: Path, log: Callable[[str], None]) -> Run:
    log(f"wrote {write_run(run, results_dir)}")
    update_index(run, results_dir, log)
    return run


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--name", help="new run name (default: run-<utc timestamp>)")
    mode.add_argument("--resume", metavar="NAME", help="rerun only errored cases of NAME")
    mode.add_argument(
        "--rebuild-index",
        action="store_true",
        help="regenerate index.json from all results/*.json (recomputes summaries)",
    )
    p.add_argument(
        "--corpus",
        default=DEFAULT_CORPUS,
        help=f"corpus id (default {DEFAULT_CORPUS}); must exist in backend/data/",
    )
    p.add_argument("--limit", type=int)
    p.add_argument("--category", type=Category, choices=list(Category))
    p.add_argument("--top-k", type=int, help=f"chunks retrieved (default {rag.TOP_K})")
    p.add_argument(
        "--chunk-strategy",
        choices=get_args(ChunkStrategy),
        help=f"default {rag.CHUNK_STRATEGY}",
    )
    p.add_argument("--prompt-version", help=f"answer prompt (default {rag.PROMPT_VERSION})")
    p.add_argument("--no-cache", action="store_true", help="bypass llm disk cache for answer calls")
    p.add_argument(
        "--allow-fallback",
        action="store_true",
        help="habilita troca de modelo quando o primário está indisponível"
        " (requer GEMINI_FALLBACK_MODELS)",
    )
    args = p.parse_args(argv)
    overrides = {k: getattr(args, k) for k in OVERRIDABLE}
    run_only = [args.limit, args.category, *overrides.values()]
    if (args.resume or args.rebuild_index) and (
        any(v is not None for v in run_only) or args.no_cache
    ):
        p.error(
            "--limit/--category/--top-k/--chunk-strategy/--prompt-version/--no-cache "
            "only apply to new runs"
        )

    if args.rebuild_index:
        for r in rebuild_index(corpus_id=args.corpus).runs:
            print(f"  {r.id}  {r.timestamp:%Y-%m-%d %H:%M}  n={r.summary.n_cases}")
        return 0

    try:
        if args.resume:
            run = resume(args.resume, corpus_id=args.corpus)
        else:
            name = args.name or f"run-{datetime.now(UTC):%Y%m%d-%H%M%S}"
            run = execute(
                name,
                args.limit,
                args.category,
                corpus_id=args.corpus,
                overrides=overrides,
                no_cache=args.no_cache,
                allow_fallback=args.allow_fallback,
            )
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
