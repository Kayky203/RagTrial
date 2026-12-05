"""compares two runs: config diff, per-criterion pass-rate deltas, per-case flips.

run from repo root: uv run --project backend python -m evals.compare run-001 run-002
"""

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

from app.schemas import CRITERIA, Case, Run, Stats, Summary, summarize
from evals.dataset import DEFAULT_CORPUS
from evals.run import corpus_results_dir, load_run


@dataclass
class Flip:
    case_id: str
    criterion: str
    before: bool
    after: bool


@dataclass
class Comparison:
    a: Run
    b: Run
    config_diff: dict[str, tuple] = field(default_factory=dict)
    flips: list[Flip] = field(default_factory=list)
    errored: list[str] = field(default_factory=list)  # errored in either run: no verdict to compare
    only_a: list[str] = field(default_factory=list)
    only_b: list[str] = field(default_factory=list)
    # summaries restricted to cases present in both runs (for meaningful deltas)
    common_summary_a: Summary | None = None
    common_summary_b: Summary | None = None

    @property
    def fixed(self) -> list[Flip]:
        return [f for f in self.flips if f.after]

    @property
    def broken(self) -> list[Flip]:
        return [f for f in self.flips if not f.after]


def compare(a: Run, b: Run) -> Comparison:
    cmp = Comparison(a=a, b=b)
    ca, cb = a.config.model_dump(), b.config.model_dump()
    cmp.config_diff = {k: (ca[k], cb[k]) for k in ca if ca[k] != cb[k]}

    cases_b = {c.id: c for c in b.cases}
    ids_a = {c.id for c in a.cases}
    cmp.only_a = [c.id for c in a.cases if c.id not in cases_b]
    cmp.only_b = [c.id for c in b.cases if c.id not in ids_a]

    common_ids = ids_a & set(cases_b)
    cmp.common_summary_a = summarize([c for c in a.cases if c.id in common_ids])
    cmp.common_summary_b = summarize([c for c in b.cases if c.id in common_ids])

    for x in a.cases:
        y = cases_b.get(x.id)
        if y is None:
            continue
        if x.error or y.error or x.judge is None or y.judge is None:
            cmp.errored.append(x.id)
            continue
        for crit in CRITERIA:
            before, after = getattr(x.judge, crit), getattr(y.judge, crit)
            # null = not evaluated / not applicable: no flip
            if before is not None and after is not None and before != after:
                cmp.flips.append(Flip(x.id, crit, before, after))
    return cmp


def _pct(rate: float | None) -> str:
    return "-" if rate is None else f"{rate:.1%}"


def _delta(a: float | None, b: float | None) -> str:
    if a is None or b is None:
        return "-"
    d = (b - a) * 100
    return f"{d:+.1f}pp" if round(d, 1) else "="


def _rate_rows(scope: str, sa: Stats | None, sb: Stats | None) -> list[tuple[str, ...]]:
    rows = []
    for crit in CRITERIA:
        ra = getattr(sa.pass_rate, crit) if sa else None
        rb = getattr(sb.pass_rate, crit) if sb else None
        if ra is None and rb is None:
            continue
        rows.append((scope, crit, _pct(ra), _pct(rb), _delta(ra, rb)))
    return rows


def _table(rows: list[tuple[str, ...]]) -> str:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(v.ljust(w) for v, w in zip(r, widths, strict=True)) for r in rows)


def _case_verdict(case: Case) -> str:
    if case.error:
        return "error"
    if case.judge is None:
        return "no verdict"
    fails = [k for k in CRITERIA if getattr(case.judge, k) is False]
    return "fail: " + ", ".join(fails) if fails else "pass"


def format_comparison(cmp: Comparison) -> str:
    a, b = cmp.a, cmp.b
    out = [f"{a.id} -> {b.id}"]

    ia, ib = a.config.corpus_id, b.config.corpus_id
    if ia != ib:
        out.append(f"\nwarn: comparing runs from different corpora ({ia!r} vs {ib!r})")
    ha, hb = a.config.corpus_hash, b.config.corpus_hash
    if ha and hb and ha != hb:
        out.append("\nwarn: corpus changed between runs (sources or chunk strategy differ)")

    if cmp.config_diff:
        out.append("\nconfig:")
        out += [f"  {k}: {va} -> {vb}" for k, (va, vb) in cmp.config_diff.items()]
    else:
        out.append("\nconfig: identical")

    # use common-case summaries so exclusive cases don't skew the deltas
    sa = cmp.common_summary_a or a.summary
    sb = cmp.common_summary_b or b.summary

    if cmp.only_a or cmp.only_b:
        out.append(
            f"\nnote: case sets differ — deltas over {sa.n_cases} common cases"
            f" ({len(cmp.only_a)} only in {a.id}, {len(cmp.only_b)} only in {b.id})"
        )

    rows: list[tuple[str, ...]] = [("scope", "criterion", a.id, b.id, "delta")]
    rows += _rate_rows("all", sa, sb)
    for cat in sorted(set(sa.by_category) | set(sb.by_category)):
        rows += _rate_rows(cat.value, sa.by_category.get(cat), sb.by_category.get(cat))
    out += ["", _table(rows)]
    out.append(
        f"\njudged/errors: {sa.n_judged}/{sa.n_errors} -> {sb.n_judged}/{sb.n_errors}"
        f"   avg latency: {sa.avg_latency_ms} -> {sb.avg_latency_ms} ms"
    )

    for title, flips in (("fail -> pass", cmp.fixed), ("pass -> fail", cmp.broken)):
        out.append(f"\n{title} ({len(flips)}):")
        by_case: dict[str, list[str]] = {}
        for f in flips:
            by_case.setdefault(f.case_id, []).append(f.criterion)
        out += [f"  {cid}: {', '.join(crits)}" for cid, crits in by_case.items()] or ["  none"]

    if cmp.errored:
        out.append(f"\nnot compared (errored in a run): {', '.join(cmp.errored)}")

    if cmp.only_a:
        cases_a = {c.id: c for c in a.cases}
        out.append(f"\nonly in {a.id} ({len(cmp.only_a)}):")
        out += [f"  {cid}: {_case_verdict(cases_a[cid])}" for cid in cmp.only_a]
    if cmp.only_b:
        cases_b_map = {c.id: c for c in b.cases}
        out.append(f"\nonly in {b.id} ({len(cmp.only_b)}):")
        out += [f"  {cid}: {_case_verdict(cases_b_map[cid])}" for cid in cmp.only_b]

    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("a", help="baseline run name")
    p.add_argument("b", help="candidate run name")
    p.add_argument(
        "--corpus",
        default=DEFAULT_CORPUS,
        help=f"corpus id for results dir (default {DEFAULT_CORPUS})",
    )
    p.add_argument("--results", type=Path, default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    results = args.results or corpus_results_dir(args.corpus)

    runs = []
    for name in (args.a, args.b):
        path = results / f"{name}.json"
        if not path.exists():
            print(f"error: no run at {path}", file=sys.stderr)
            return 1
        runs.append(load_run(path)[0])  # summary recomputed with current summarize()
    print(format_comparison(compare(*runs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
