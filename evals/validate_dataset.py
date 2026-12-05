"""validates the eval dataset and reports category counts. exits 1 on errors.

run from repo root: uv run --project backend python -m evals.validate_dataset [path]
"""

import argparse
import sys
from pathlib import Path

from evals.dataset import (
    DEFAULT_CORPUS,
    category_counts,
    corpus_dataset_path,
    corpus_sources_dir,
    validate,
)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--corpus",
        default=DEFAULT_CORPUS,
        help=f"corpus id (default {DEFAULT_CORPUS})",
    )
    p.add_argument("path", nargs="?", type=Path, default=None)
    p.add_argument("--sources", type=Path, default=None)
    args = p.parse_args(argv)
    if args.path is None:
        args.path = corpus_dataset_path(args.corpus)
    if args.sources is None:
        args.sources = corpus_sources_dir(args.corpus)

    cases, errors = validate(args.path, args.sources)
    for e in errors:
        print(f"error: {e}", file=sys.stderr)

    print(f"{args.path}: {len(cases)} valid case(s)")
    for cat, n in category_counts(cases).items():
        print(f"  {cat.value:<10} {n}")
    print("ok" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
