"""rag pipeline: load sources -> chunk -> embed -> cosine top_k -> answer from context only."""

import hashlib
import json
import math
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from app import llm
from app.config import get_corpus_meta
from app.schemas import ChunkStrategy

PROMPT_VERSION = "answer_v1"
CHUNK_STRATEGY: ChunkStrategy = "section"
CHUNK_SIZE = 500  # max chars per chunk
CHUNK_OVERLAP = 50  # "size" strategy only
TOP_K = 4
DEFAULT_CORPUS = "kayky"

CORPORA_DIR = Path(__file__).resolve().parents[1] / "data"
# backward-compat: points to the default corpus sources
SOURCES_DIR = CORPORA_DIR / DEFAULT_CORPUS / "sources"
PROMPTS_DIR = Path(__file__).parent / "prompts"
NO_ANSWER = "Não sei: essa informação não está nos documentos sobre o Kayky."

BULLET = re.compile(r"^\s*([-*•]|\d+[.)])\s")


class ContextItem(BaseModel):
    text: str
    score: float


class RagResult(BaseModel):
    answer: str
    contexts: list[ContextItem]
    cached: bool = False  # true when the llm answer was served from the disk cache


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


def chunk_by_heading(text: str) -> list[str]:
    """one chunk per ## section; preamble and --- separators are dropped.

    chunk text = "Projeto: <title>\\n<body>" where body is the full text under the heading.
    """
    chunks = []
    title: str | None = None
    body_lines: list[str] = []

    for line in text.splitlines():
        if line.startswith("## "):
            if title is not None:
                body = "\n".join(body_lines).strip()
                if body:
                    chunks.append(f"Projeto: {title}\n{body}")
            title = line[3:].strip()
            body_lines = []
        elif line.strip() == "---":
            continue  # horizontal separator between sections, not content
        elif title is not None:
            body_lines.append(line)
        # lines before the first ## are preamble: ignored

    if title is not None:
        body = "\n".join(body_lines).strip()
        if body:
            chunks.append(f"Projeto: {title}\n{body}")

    return chunks


def chunk_source(
    text: str, strategy: ChunkStrategy = CHUNK_STRATEGY, size: int = CHUNK_SIZE
) -> list[str]:
    """dispatch: ## -structured sources use chunk_by_heading; others use chunk()."""
    if any(line.startswith("## ") for line in text.splitlines()):
        return chunk_by_heading(text)
    return chunk(text, strategy, size)


# --- index ---

EmbedFn = Callable[[list[str]], list[list[float]]]
GenerateFn = Callable[..., str]


@dataclass(frozen=True)
class Chunk:
    text: str
    source: str  # file name


@dataclass(frozen=True)
class Index:
    chunks: list[Chunk]
    vectors: list[list[float]]


def load_sources(sources_dir: Path) -> list[tuple[str, str]]:
    return [(p.name, p.read_text()) for p in sorted(sources_dir.glob("*.md"))]


def _corpus_sources_dir(corpus_id: str) -> Path:
    return CORPORA_DIR / corpus_id / "sources"


def _corpus_hash_from_dir(sources_dir: Path, strategy: ChunkStrategy) -> str:
    """sha-256 of sorted source texts + chunk strategy; first 16 hex chars."""
    sources = load_sources(sources_dir)
    raw = json.dumps(
        {"sources": dict(sorted(sources)), "strategy": strategy},
        sort_keys=True,
        ensure_ascii=False,
    ).encode()
    return hashlib.sha256(raw).hexdigest()[:16]


def corpus_hash(corpus_id: str = DEFAULT_CORPUS, strategy: ChunkStrategy = CHUNK_STRATEGY) -> str:
    return _corpus_hash_from_dir(_corpus_sources_dir(corpus_id), strategy)


def build_index(
    sources_dir: Path,
    strategy: ChunkStrategy = CHUNK_STRATEGY,
    size: int = CHUNK_SIZE,
    embed: EmbedFn | None = None,
) -> Index:
    embed = embed or llm.embed
    chunks = [
        Chunk(text=c, source=name)
        for name, text in load_sources(sources_dir)
        for c in chunk_source(text, strategy, size)
    ]
    vectors = embed([c.text for c in chunks]) if chunks else []
    return Index(chunks=chunks, vectors=vectors)


_indexes: dict[tuple[str, str, int], Index] = {}
_index_lock = threading.Lock()


def get_index(
    corpus_id: str = DEFAULT_CORPUS,
    strategy: ChunkStrategy = CHUNK_STRATEGY,
    size: int = CHUNK_SIZE,
) -> Index:
    """built once per (corpus_id, strategy, size), on first use."""
    key = (corpus_id, strategy, size)
    if key not in _indexes:
        with _index_lock:
            if key not in _indexes:
                _indexes[key] = build_index(
                    _corpus_sources_dir(corpus_id), strategy=strategy, size=size
                )
    return _indexes[key]


def reset_index() -> None:
    _indexes.clear()


# --- retrieval + answer ---


def cosine(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


def retrieve(
    question: str, index: Index, top_k: int = TOP_K, embed: EmbedFn | None = None
) -> list[tuple[Chunk, float]]:
    """chunks ranked by cosine similarity, best first (ties keep source order)."""
    if not index.chunks:
        return []
    embed = embed or llm.embed
    [q] = embed([question])
    scored = [(c, cosine(q, v)) for c, v in zip(index.chunks, index.vectors, strict=True)]
    scored.sort(key=lambda cs: cs[1], reverse=True)
    return scored[:top_k]


def prompt_path(version: str) -> Path:
    return PROMPTS_DIR / f"{version}.md"


def system_prompt(
    version: str = PROMPT_VERSION,
    subject: str = "",
    no_answer: str = "",
) -> str:
    text = prompt_path(version).read_text()
    text = text.replace("{{NO_ANSWER}}", no_answer or NO_ANSWER)
    text = text.replace("{{subject}}", subject)
    return text


def build_prompt(question: str, chunks: list[Chunk]) -> str:
    context = "\n\n".join(f"[{i}] ({c.source})\n{c.text}" for i, c in enumerate(chunks, 1))
    return f"CONTEXTO:\n{context}\n\nPERGUNTA:\n{question}"


def answer(
    question: str,
    *,
    corpus_id: str = DEFAULT_CORPUS,
    index: Index | None = None,
    top_k: int = TOP_K,
    chunk_strategy: ChunkStrategy = CHUNK_STRATEGY,
    chunk_size: int = CHUNK_SIZE,
    prompt_version: str = PROMPT_VERSION,
    embed: EmbedFn | None = None,
    generate: GenerateFn | None = None,
    no_cache: bool = False,
) -> RagResult:
    if index is None:
        index = get_index(corpus_id, chunk_strategy, chunk_size)
    chunks_scored = retrieve(question, index, top_k, embed)

    meta = get_corpus_meta(corpus_id)
    subject = meta.subject if meta else ""
    effective_no_answer = meta.no_answer if meta else NO_ANSWER

    if not chunks_scored:
        return RagResult(answer=effective_no_answer, contexts=[])

    chunks = [c for c, _ in chunks_scored]
    sys = system_prompt(prompt_version, subject=subject, no_answer=effective_no_answer)
    if generate is None:
        text = llm.generate(
            build_prompt(question, chunks),
            system=sys,
            temperature=0.0,
            no_cache=no_cache,
        )
        cached = llm.last_was_cached()
    else:
        text = generate(build_prompt(question, chunks), system=sys, temperature=0.0)
        cached = False
    return RagResult(
        answer=text.strip() or effective_no_answer,
        contexts=[ContextItem(text=c.text, score=round(score, 4)) for c, score in chunks_scored],
        cached=cached,
    )
