from pathlib import Path

import pytest

from app.rag import _blocks, chunk, chunk_by_section, chunk_by_size, is_header

SOURCES = sorted((Path(__file__).resolve().parents[1] / "data" / "sources").glob("*"))

# synthetic cv-like text: structure only, no real facts
DOC = """\
RESUMO
Desenvolvedor de software. Texto de exemplo.

EXPERIÊNCIA
Empresa A — Cargo A (2020–2021)
- tarefa a1
- tarefa a2

Empresa B — Cargo B (2021–2023)
- tarefa b1
- tarefa b2
- tarefa b3

Empresa C — Cargo C (2023–atual)
- tarefa c1

NÃO TEM EXPERIÊNCIA COM
- tecnologia x

- tecnologia y
- tecnologia z

FORMAÇÃO
Curso de exemplo, 2019.
"""


@pytest.mark.parametrize(
    "line,expected",
    [
        ("NÃO TEM EXPERIÊNCIA", True),
        ("EXPERIÊNCIA", True),
        ("# Experience", True),
        ("  FORMAÇÃO  ", True),
        ("Empresa A — Cargo A (2020–2021)", False),
        ("- AWS", False),
        ("1. SQL", False),
        ("SQL, AWS, GCP", False),
        ("2021 - 2023", False),
        ("AB", False),
        ("", False),
    ],
)
def test_is_header(line, expected):
    assert is_header(line) is expected


def test_nao_tem_experiencia_block_stays_in_one_chunk():
    chunks = chunk_by_section(DOC, max_size=200)
    hits = [c for c in chunks if "NÃO TEM EXPERIÊNCIA" in c]
    assert len(hits) == 1
    for item in ("tecnologia x", "tecnologia y", "tecnologia z"):
        assert item in hits[0]
        assert sum(item in c for c in chunks) == 1


def test_section_that_fits_is_one_chunk():
    chunks = chunk_by_section(DOC, max_size=1000)
    assert [c.splitlines()[0] for c in chunks] == [
        "RESUMO",
        "EXPERIÊNCIA",
        "NÃO TEM EXPERIÊNCIA COM",
        "FORMAÇÃO",
    ]


def test_long_section_splits_between_job_entries_keeping_header():
    chunks = chunk_by_section(DOC, max_size=90)
    exp = [c for c in chunks if c.startswith("EXPERIÊNCIA\n")]
    assert len(exp) > 1
    for job in ("Empresa A", "Empresa B", "Empresa C"):
        [c] = [c for c in exp if job in c]  # each job in exactly one chunk
        assert f"tarefa {job[-1].lower()}1" in c


def test_oversized_job_entry_is_not_split():
    chunks = chunk_by_section(DOC, max_size=10)
    [b] = [c for c in chunks if "Empresa B" in c]
    assert "tarefa b1" in b and "tarefa b3" in b


def test_text_without_headers():
    assert chunk_by_section("bloco um\n\nbloco dois", max_size=1000) == ["bloco um\n\nbloco dois"]
    assert chunk_by_section("bloco um\n\nbloco dois", max_size=10) == ["bloco um", "bloco dois"]
    assert chunk_by_section("") == []


def test_chunk_by_size_windows_with_overlap():
    text = "abcdefghij" * 3  # 30 chars
    chunks = chunk_by_size(text, size=12, overlap=2)
    assert all(len(c) <= 12 for c in chunks)
    assert chunks[0][-2:] == chunks[1][:2]  # overlap
    assert "".join(c[2:] if i else c for i, c in enumerate(chunks)) == text


def test_chunk_by_size_bad_overlap():
    with pytest.raises(ValueError):
        chunk_by_size("x", size=10, overlap=10)


def test_chunk_dispatch_and_default():
    assert chunk(DOC) == chunk_by_section(DOC)
    assert chunk(DOC, "size", 100) == chunk_by_size(DOC, 100)
    with pytest.raises(ValueError):
        chunk(DOC, "nope")  # type: ignore[arg-type]


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_real_sources_never_split_a_block(path):
    text = path.read_text()
    chunks = chunk_by_section(text)
    for block in _blocks([ln for ln in text.splitlines() if not is_header(ln)]):
        assert any(block in c for c in chunks), block[:60]
    hits = [c for c in chunks if "NÃO TEM EXPERIÊNCIA" in c]
    assert len(hits) <= 1
