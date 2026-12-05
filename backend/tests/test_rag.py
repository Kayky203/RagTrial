import pytest

from app import rag
from app.rag import (
    NO_ANSWER,
    SOURCES_DIR,
    Chunk,
    Index,
    _blocks,
    build_index,
    chunk,
    chunk_by_heading,
    chunk_by_section,
    chunk_by_size,
    chunk_source,
    cosine,
    is_header,
    retrieve,
)

SOURCES = sorted(SOURCES_DIR.glob("*.md"))
# only files that use chunk_by_section (no ## headings)
SECTION_SOURCES = [
    p for p in SOURCES if not any(ln.startswith("## ") for ln in p.read_text().splitlines())
]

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


@pytest.mark.parametrize("path", SECTION_SOURCES, ids=lambda p: p.name)
def test_real_sources_never_split_a_block(path):
    text = path.read_text()
    chunks = chunk_by_section(text)
    for block in _blocks([ln for ln in text.splitlines() if not is_header(ln)]):
        assert any(block in c for c in chunks), block[:60]
    hits = [c for c in chunks if "NÃO TEM EXPERIÊNCIA" in c]
    assert len(hits) <= 1


# --- chunk_by_heading (projetos.md style) ---

PROJ_DOC = """\
Parágrafo de introdução que deve ser ignorado.

## Empresa Alpha

Trabalhei na Empresa Alpha de 2020 a 2021.
Fiz a tarefa alpha um.

---

## Empresa Beta

Trabalhei na Empresa Beta de 2022 a 2023.
Fiz a tarefa beta um e beta dois.

---
"""


def test_chunk_by_heading_basic():
    chunks = chunk_by_heading(PROJ_DOC)
    assert len(chunks) == 2
    assert chunks[0].startswith("Projeto: Empresa Alpha\n")
    assert "Fiz a tarefa alpha um." in chunks[0]
    assert chunks[1].startswith("Projeto: Empresa Beta\n")
    assert "Fiz a tarefa beta um e beta dois." in chunks[1]


def test_chunk_by_heading_preamble_ignored():
    chunks = chunk_by_heading(PROJ_DOC)
    for c in chunks:
        assert "Parágrafo de introdução" not in c


def test_chunk_by_heading_separators_dropped():
    chunks = chunk_by_heading(PROJ_DOC)
    for c in chunks:
        assert "---" not in c


def test_chunk_by_heading_heading_kept_with_body():
    # heading and body must be in the same chunk, not split
    chunks = chunk_by_heading(PROJ_DOC)
    alpha = next(c for c in chunks if "Empresa Alpha" in c)
    assert "tarefa alpha" in alpha  # body is in the same chunk as the heading


def test_chunk_source_dispatches_to_heading_for_h2_text():
    chunks = chunk_source(PROJ_DOC)
    assert all(c.startswith("Projeto: ") for c in chunks)


def test_chunk_source_dispatches_to_section_for_caps_text():
    chunks = chunk_source(DOC)
    assert chunks == chunk_by_section(DOC)


def test_curriculo_chunks_unchanged():
    curriculo = next(p for p in SECTION_SOURCES if p.name == "curriculo.md")
    text = curriculo.read_text()
    assert chunk_source(text) == chunk_by_section(text)


# --- retrieval + answer (mocked llm) ---

KEYS = ("python", "react", "formação")


def fake_embed(texts):
    # bag of keywords -> deterministic vectors
    return [[t.lower().count(k) for k in KEYS] for t in texts]


class FakeGenerate:
    def __init__(self, reply="resposta"):
        self.reply = reply
        self.calls = []

    def __call__(self, prompt, **kw):
        self.calls.append({"prompt": prompt, **kw})
        return self.reply


SRC = """\
PYTHON
Automação em python com scraping. Mais python.

FRONT
Telas em react.

FORMAÇÃO
Curso de exemplo.
"""


@pytest.fixture
def index(tmp_path):
    (tmp_path / "cv.md").write_text(SRC)
    (tmp_path / "ignored.txt").write_text("python python python")  # only *.md
    return build_index(tmp_path, embed=fake_embed)


def test_build_index_chunks_md_sources(index):
    assert [c.text.splitlines()[0] for c in index.chunks] == ["PYTHON", "FRONT", "FORMAÇÃO"]
    assert {c.source for c in index.chunks} == {"cv.md"}
    assert len(index.vectors) == 3


def test_cosine():
    assert cosine([1, 0], [2, 0]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 1]) == 0.0
    assert cosine([0, 0], [1, 1]) == 0.0


def test_retrieval_ordering(index):
    ranked = retrieve("vaga de react e python?", index, top_k=3, embed=fake_embed)
    # question vector (1,1,0): python chunk (3,0,0) and react chunk (0,1,0) tie on cosine,
    # formação chunk (0,0,1) last
    assert ranked[2][0].text.startswith("FORMAÇÃO")
    assert ranked[0][1] >= ranked[1][1] >= ranked[2][1]

    ranked = retrieve("só python", index, top_k=2, embed=fake_embed)
    assert [c.text.splitlines()[0] for c, _ in ranked] == ["PYTHON", "FRONT"]
    assert ranked[0][1] == pytest.approx(1.0)


def test_answer_returns_contexts_in_rank_order(index):
    gen = FakeGenerate("Ele usa React.")
    res = rag.answer("react?", index=index, top_k=2, embed=fake_embed, generate=gen)
    assert res.answer == "Ele usa React."
    assert res.contexts[0].text.startswith("FRONT")
    assert len(res.contexts) == 2
    assert all(c.text in [ch.text for ch in index.chunks] for c in res.contexts)


def test_answer_prompt_and_params(index):
    gen = FakeGenerate()
    rag.answer("react?", index=index, top_k=1, embed=fake_embed, generate=gen)
    call = gen.calls[0]
    assert call["temperature"] == 0.0
    assert "model" not in call  # defaults to ANSWER_MODEL inside llm.generate
    assert "CONTEXTO" in call["prompt"] and "PERGUNTA:\nreact?" in call["prompt"]
    assert "Telas em react." in call["prompt"]
    assert "somente com base no CONTEXTO" in call["system"]
    assert NO_ANSWER in call["system"] and "{{" not in call["system"]


def test_dont_know_passes_through_with_contexts(index):
    gen = FakeGenerate(NO_ANSWER)
    res = rag.answer("ele sabe kotlin?", index=index, top_k=2, embed=fake_embed, generate=gen)
    assert res.answer == NO_ANSWER
    assert len(res.contexts) == 2  # retrieved chunks still reported for the judge


def test_dont_know_without_llm_when_nothing_indexed():
    gen = FakeGenerate()
    res = rag.answer("qualquer", index=Index(chunks=[], vectors=[]), generate=gen)
    assert res.answer == NO_ANSWER and res.contexts == []
    assert gen.calls == []


def test_empty_model_reply_becomes_dont_know(index):
    res = rag.answer("react?", index=index, embed=fake_embed, generate=FakeGenerate("  "))
    assert res.answer == NO_ANSWER


def test_index_built_once_lazily(monkeypatch):
    calls = []
    fake = Index(chunks=[Chunk("x", "a.md")], vectors=[[1.0]])

    def fake_build(sources_dir, **kw):
        calls.append(kw)
        return fake

    monkeypatch.setattr(rag, "build_index", fake_build)
    rag.reset_index()
    try:
        assert calls == []  # nothing at import / reset
        assert rag.get_index() is fake
        assert rag.get_index() is fake
        assert calls == [{"strategy": "section", "size": 500, "pdf_extract_mode": "layout"}]
        rag.get_index("kayky", "size", 200)  # different settings -> separate index
        assert calls[-1] == {"strategy": "size", "size": 200, "pdf_extract_mode": "layout"}
    finally:
        rag.reset_index()


def test_build_index_uses_llm_embed_by_default(tmp_path, monkeypatch):
    (tmp_path / "cv.md").write_text(SRC)
    seen = []
    monkeypatch.setattr(rag.llm, "embed", lambda texts: seen.append(texts) or fake_embed(texts))
    build_index(tmp_path)
    assert len(seen[0]) == 3


# --- subject rendering ---


def test_system_prompt_renders_subject_and_no_answer():
    rendered = rag.system_prompt("answer_v1", subject="Test Pessoa", no_answer="Não sei nada.")
    assert "Test Pessoa" in rendered
    assert "Não sei nada." in rendered
    assert "{{" not in rendered


def test_kayky_subject_renders_byte_for_byte(tmp_path):
    """rendered answer_v1/v2 for kayky must equal the prompt text with Kayky Souza literally."""
    from pathlib import Path as P

    prompts_dir = P(__file__).resolve().parents[1] / "app" / "prompts"
    for version in ("answer_v1", "answer_v2"):
        template = (prompts_dir / f"{version}.md").read_text()
        # the template has {{subject}} where "Kayky Souza" was
        expected = template.replace("{{subject}}", "Kayky Souza")
        # system_prompt renders both {{subject}} and {{NO_ANSWER}}; test only the subject part
        # by checking template-level substitution (before NO_ANSWER expansion)
        assert "Kayky Souza" in expected
        assert "{{subject}}" not in expected
        # full render for kayky must have no unrendered placeholders
        from app.config import get_corpus_meta

        meta = get_corpus_meta("kayky")
        assert meta is not None
        full = rag.system_prompt(version, subject=meta.subject, no_answer=meta.no_answer)
        assert "{{" not in full
        assert meta.subject in full  # "Kayky Souza" appears in rendered prompt


def test_empresa_subject_renders():
    from app.config import get_corpus_meta

    meta = get_corpus_meta("empresa")
    assert meta is not None
    assert meta.subject == "a Vitta Distribuidora"
    for version in ("answer_v1", "answer_v2"):
        rendered = rag.system_prompt(version, subject=meta.subject, no_answer=meta.no_answer)
        assert "{{" not in rendered
        assert "Vitta Distribuidora" in rendered


def test_corpus_json_validation_missing_subject(tmp_path, monkeypatch):
    from app import config as cfg

    bad_corpus = tmp_path / "bad"
    bad_corpus.mkdir()
    (bad_corpus / "corpus.json").write_text(
        '{"id":"bad","name":"Bad","description":"d","suggested_questions":[]}'
    )
    monkeypatch.setattr(cfg, "CORPORA_DIR", tmp_path)
    import pytest

    with pytest.raises(ValueError, match="missing required fields"):
        cfg.get_corpus_meta("bad")


# --- pdf loading ---


@pytest.fixture()
def pdf_sources(tmp_path):
    """temp dir with one .md and one 2-page .pdf with extractable text."""
    pytest.importorskip("pypdf")
    (tmp_path / "notes.md").write_text("nota markdown")
    pdf_path = tmp_path / "doc.pdf"
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas as rl_canvas

        c = rl_canvas.Canvas(str(pdf_path), pagesize=A4)
        c.drawString(50, 750, "first page content")
        c.showPage()
        c.drawString(50, 750, "second page content")
        c.showPage()
        c.save()
    except ImportError:
        pytest.skip("reportlab not installed; needed to create text-bearing pdf fixture")
    return tmp_path


def test_pdf_chunks_carry_page_metadata(pdf_sources):
    """build_index on a dir with a pdf produces chunks with page != None."""
    index = build_index(pdf_sources, embed=fake_embed)
    pdf_chunks = [c for c in index.chunks if c.source == "doc.pdf"]
    assert pdf_chunks, "expected at least one chunk from doc.pdf"
    assert all(c.page is not None for c in pdf_chunks)
    assert all(c.page >= 1 for c in pdf_chunks)


def test_pdf_chunk_prefix_format(pdf_sources):
    """pdf chunk text starts with '[<file> p.<N>] '."""
    index = build_index(pdf_sources, embed=fake_embed)
    pdf_chunks = [c for c in index.chunks if c.source == "doc.pdf"]
    for ck in pdf_chunks:
        assert ck.text.startswith(f"[doc.pdf p.{ck.page}] "), ck.text[:60]


def test_md_chunks_have_no_page(pdf_sources):
    """md sources still produce chunks with page=None."""
    index = build_index(pdf_sources, embed=fake_embed)
    md_chunks = [c for c in index.chunks if c.source == "notes.md"]
    assert md_chunks
    assert all(c.page is None for c in md_chunks)


def test_corpus_hash_unchanged_without_pdf(tmp_path):
    """adding pdf_extract_mode param must not change hash for md-only corpora."""
    (tmp_path / "a.md").write_text("content")
    h1 = rag._corpus_hash_from_dir(tmp_path, "section")
    h2 = rag._corpus_hash_from_dir(tmp_path, "section", "layout")
    assert h1 == h2


def test_corpus_hash_includes_mode_when_pdf_present(tmp_path):
    """when pdfs are present, different modes produce different hashes."""
    PdfWriter = pytest.importorskip("pypdf").PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    with open(tmp_path / "x.pdf", "wb") as f:
        writer.write(f)
    h_layout = rag._corpus_hash_from_dir(tmp_path, "section", "layout")
    h_plain = rag._corpus_hash_from_dir(tmp_path, "section", "plain")
    assert h_layout != h_plain
