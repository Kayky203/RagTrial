"""print every chunk for a corpus: source, page, first 120 chars.

usage (from repo root):
  uv run --project backend python scripts/show_chunks.py --corpus kayky
"""

import argparse
import sys
from pathlib import Path

# allow imports from backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.rag import CHUNK_SIZE, CHUNK_STRATEGY, PDF_EXTRACT_MODE, build_index

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="list chunks for a corpus")
    parser.add_argument("--corpus", default="kayky")
    parser.add_argument("--strategy", default=CHUNK_STRATEGY)
    parser.add_argument("--chunk-size", type=int, default=CHUNK_SIZE)
    parser.add_argument("--pdf-mode", default=PDF_EXTRACT_MODE)
    args = parser.parse_args()

    sources_dir = ROOT / "backend" / "data" / args.corpus / "sources"
    if not sources_dir.is_dir():
        print(f"error: sources dir not found: {sources_dir}", file=sys.stderr)
        sys.exit(1)

    index = build_index(
        sources_dir,
        strategy=args.strategy,
        size=args.chunk_size,
        pdf_extract_mode=args.pdf_mode,
        embed=lambda texts: [[0.0] * 10 for _ in texts],  # dummy embed; no api call
    )

    print(f"corpus: {args.corpus}  chunks: {len(index.chunks)}\n")
    for i, chunk in enumerate(index.chunks, 1):
        page_info = f" p.{chunk.page}" if chunk.page is not None else ""
        preview = chunk.text[:120].replace("\n", " ")
        print(f"[{i:4}] {chunk.source}{page_info}  |  {preview}")


if __name__ == "__main__":
    main()
