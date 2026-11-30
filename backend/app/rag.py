"""rag pipeline. chunking is implemented; answer() is still a stub (runner interface only)."""

import re

from pydantic import BaseModel

from app.schemas import ChunkStrategy

PROMPT_VERSION = "answer_v1"
CHUNK_STRATEGY: ChunkStrategy = "section"
CHUNK_SIZE = 500  # max chars per chunk
CHUNK_OVERLAP = 50  # "size" strategy only
TOP_K = 4

BULLET = re.compile(r"^\s*([-*•]|\d+[.)])\s")


class RagResult(BaseModel):
    answer: str
    contexts: list[str]


def is_header(line: str) -> bool:
    """markdown header, or a short ALL-CAPS line (e.g. "NÃO TEM EXPERIÊNCIA")."""
    s = line.strip()
    if s.startswith("#"):
        return True
    if not s or len(s) > 80 or BULLET.match(s) or "," in s:
        return False
    letters = [c for c in s if c.isalpha()]
    return len(letters) >= 3 and all(c.isupper() for c in letters)


def _sections(text: str) -> list[tuple[str | None, list[str]]]:
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for line in text.splitlines():
        if is_header(line):
            sections.append((line.strip(), []))
        else:
            sections[-1][1].append(line)
    return sections


def _blocks(lines: list[str]) -> list[str]:
    """blank-line-separated blocks (a job entry is one block)."""
    blocks, cur = [], []
    for line in lines + [""]:
        if line.strip():
            cur.append(line.rstrip())
        elif cur:
            blocks.append("\n".join(cur))
            cur = []
    return blocks


def chunk_by_section(text: str, max_size: int = CHUNK_SIZE) -> list[str]:
    """one chunk per section if it fits; otherwise pack its blocks up to max_size.

    blocks are never split (an oversized block stays whole) and every chunk keeps its
    section header for context.
    """
    chunks = []
    for header, lines in _sections(text):
        blocks = _blocks(lines)
        if not blocks:
            continue  # header with no content
        prefix = f"{header}\n" if header else ""

        def join(bs: list[str], prefix: str = prefix) -> str:
            return prefix + "\n\n".join(bs)

        cur: list[str] = []
        for b in blocks:
            if cur and len(join(cur + [b])) > max_size:
                chunks.append(join(cur))
                cur = []
            cur.append(b)
        chunks.append(join(cur))
    return chunks


def chunk_by_size(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """fixed char windows with overlap. baseline, ignores structure."""
    if not 0 <= overlap < size:
        raise ValueError("overlap must be in [0, size)")
    text = text.strip()
    step = size - overlap
    chunks = [text[i : i + size].strip() for i in range(0, max(len(text) - overlap, 1), step)]
    return [c for c in chunks if c]


def chunk(text: str, strategy: ChunkStrategy = CHUNK_STRATEGY, size: int = CHUNK_SIZE) -> list[str]:
    if strategy == "section":
        return chunk_by_section(text, size)
    if strategy == "size":
        return chunk_by_size(text, size)
    raise ValueError(f"unknown chunk strategy {strategy!r}")


def answer(question: str) -> RagResult:
    raise NotImplementedError("rag.answer not implemented yet")
