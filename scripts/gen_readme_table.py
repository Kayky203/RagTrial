#!/usr/bin/env python3
"""reads evals/results/index.json and injects a markdown results table into README.md.

idempotent: re-running replaces the previous table in place.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "evals" / "results" / "index.json"
README = ROOT / "README.md"

START = "<!-- RESULTS:START -->"
END = "<!-- RESULTS:END -->"

HEADERS = [
    "Run",
    "Dataset",
    "Mudança vs anterior",
    "Correção k/n",
    "Fidelidade",
    "Relevância",
    "Recusa",
]


def _num_id(run_id: str) -> int:
    m = re.search(r"(\d+)$", run_id)
    return int(m.group(1)) if m else 0


def _pct(rate: float | None) -> str:
    return "–" if rate is None else f"{rate * 100:.0f}%"


def _k_over_n(rate: float | None, n: int) -> str:
    if rate is None:
        return "–"
    return f"{round(rate * n)}/{n}"


def _config_diff(prev: dict | None, curr: dict) -> str:
    if prev is None:
        return "baseline"
    parts = []
    if prev["top_k"] != curr["top_k"]:
        parts.append(f"top\\_k {prev['top_k']}→{curr['top_k']}")
    if prev["prompt_version"] != curr["prompt_version"]:
        parts.append(f"prompt→{curr['prompt_version']}")
    # corpus changed: empty→hash (first time) or hash→different hash
    prev_hash = prev.get("corpus_hash") or ""
    curr_hash = curr.get("corpus_hash") or ""
    if prev_hash != curr_hash and curr_hash:
        parts.append("corpus↑")
    if (prev.get("dataset_version") or "") != (curr.get("dataset_version") or ""):
        parts.append(f"dataset→{curr.get('dataset_version') or '?'}")
    if prev["chunk_strategy"] != curr["chunk_strategy"]:
        parts.append(f"estratégia→{curr['chunk_strategy']}")
    return ", ".join(parts) if parts else "–"


def gen_table(runs: list[dict]) -> str:
    ordered = sorted(runs, key=lambda r: _num_id(r["id"]))
    sep = [":---", ":---:", ":---", ":---:", ":---:", ":---:", ":---:"]
    lines = [
        "| " + " | ".join(HEADERS) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    for i, r in enumerate(ordered):
        prev_cfg = ordered[i - 1]["config"] if i > 0 else None
        cfg = r["config"]
        pr = r["summary"]["pass_rate"]
        n = r["summary"]["n_judged"]
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{r['id']}`",
                    cfg.get("dataset_version") or "–",
                    _config_diff(prev_cfg, cfg),
                    _k_over_n(pr["correctness"], n),
                    _pct(pr["faithfulness"]),
                    _pct(pr["relevance"]),
                    _pct(pr.get("refusal_ok")),
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def main() -> None:
    if not INDEX.exists():
        print(f"index not found: {INDEX}", file=sys.stderr)
        sys.exit(1)

    data = json.loads(INDEX.read_text())
    table = gen_table(data["runs"])

    if not README.exists():
        print(table)
        return

    text = README.read_text()

    if START not in text or END not in text:
        print(table)
        return

    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    replacement = f"{START}\n\n{table}\n\n{END}"
    new_text = pattern.sub(replacement, text)

    if new_text != text:
        README.write_text(new_text)
        print(f"injected table into {README.name}")
    else:
        print("table already up to date")


if __name__ == "__main__":
    main()
