"""testes para detect_lang, renderização de answer_v4/v5 e run_case com idioma."""

from app.rag import PROMPTS_DIR, system_prompt
from app.schemas import Category
from evals.run import _PT_STOPS, detect_lang

# --- detect_lang ---


def test_detect_lang_english_question():
    assert detect_lang("What databases has Kayky used?") == "en"


def test_detect_lang_english_with_name():
    assert detect_lang("What is his English level?") == "en"


def test_detect_lang_portuguese_question():
    assert detect_lang("Quais bancos de dados o Kayky já usou?") == "pt"


def test_detect_lang_portuguese_question_no_accent():
    assert detect_lang("qual e o nivel de ingles dele") == "pt"


def test_detect_lang_mixed_is_unknown():
    # empate de stopwords → desconhecido (não é falha)
    assert detect_lang("What é a stack dele?") is None


def test_detect_lang_very_short_is_unknown():
    # zero stopwords → desconhecido
    assert detect_lang("MySQL?") is None


def test_detect_lang_english_synthesis():
    assert detect_lang("Which contracts do not have automatic renewal?") == "en"


def test_detect_lang_english_no_answer():
    assert detect_lang("What is the financial director's salary?") == "en"


# --- quatro casos explícitos da spec ---


def test_detect_lang_s06_en_answer():
    # resposta real do run-010: claramente inglês apesar de "OS" no texto
    answer = (
        "Kayky Souza has experience with the following infrastructure and deployment "
        "technologies:\n\n*   **Servers and OS:** Linux.\n*   **Containerization and "
        "Web Servers:** Docker and Nginx.\n*   **Security:** SSL. He published and "
        "maintained 5 projects on a Linux server, monitored logs, and documented "
        "decisions in ADRs."
    )
    assert detect_lang(answer) == "en"


def test_detect_lang_en_refusal():
    answer = "I don't know: that information is not in the documents about Kayky Souza."
    assert detect_lang(answer) == "en"


def test_detect_lang_pt_refusal():
    answer = "Não sei: essa informação não está nos documentos sobre o Kayky."
    assert detect_lang(answer) == "pt"


def test_detect_lang_pt_synthesis_answer():
    answer = (
        "Ele atua como desenvolvedor temporário na Deep Pessoas (Projeto Sabesp) "
        "desde 09/2026, com automação em Python que corrige formulários de agentes "
        "de campo antes do back office."
    )
    assert detect_lang(answer) == "pt"


def test_os_not_in_pt_stops():
    # "os" era o culpado no s06_en; deve estar fora do conjunto PT
    assert "os" not in _PT_STOPS


# --- run_case: unknown não é falha ---


def test_detect_lang_unknown_does_not_fail_run_case(tmp_path):
    """idioma desconhecido (None) não causa lang_fail no runner."""
    from app.rag import ContextItem, RagResult
    from app.schemas import Judge
    from evals.dataset import DatasetCase
    from evals.run import run_case

    dc = DatasetCase(
        id="x",
        category=Category.fact,
        question="MySQL?",  # muito curta, detect_lang retorna None
        expected="MySQL e Redis.",
        source="cv.md",
        expected_lang="en",
    )

    def fake_answer(_q):
        return RagResult(
            answer="MySQL?",  # curta, detect_lang → None → não falha por idioma
            contexts=[ContextItem(text="ctx", score=0.9)],
        )

    def fake_judge(**_kw):
        return Judge(
            correctness=True, faithfulness=True, relevance=True, refusal_ok=None, reason="ok"
        )

    case = run_case(dc, fake_answer, fake_judge)
    # não deve haver lang_fail; judge foi chamado normalmente
    assert case.judge is not None
    assert case.error is None


# --- answer_v4 prompt render ---


def test_answer_v4_file_exists():
    assert (PROMPTS_DIR / "answer_v4.md").is_file()


def test_answer_v4_renders_subject():
    rendered = system_prompt("answer_v4", subject="Kayky", no_answer="Não sei.")
    assert "Kayky" in rendered
    assert "{{subject}}" not in rendered


def test_answer_v4_renders_no_answer():
    rendered = system_prompt("answer_v4", subject="Kayky", no_answer="Não sei.")
    assert "Não sei." in rendered
    assert "{{NO_ANSWER}}" not in rendered


def test_answer_v4_contains_language_rule():
    rendered = system_prompt("answer_v4", subject="X", no_answer="N/A")
    assert "english" in rendered.lower() or "inglês" in rendered.lower()


def test_answer_v4_does_not_modify_v2():
    v2 = system_prompt("answer_v2", subject="X", no_answer="N/A")
    v4 = system_prompt("answer_v4", subject="X", no_answer="N/A")
    assert v2 != v4
    assert "english" not in v2.lower()


# --- answer_v5 prompt render ---


def test_answer_v5_file_exists():
    assert (PROMPTS_DIR / "answer_v5.md").is_file()


def test_answer_v5_renders_subject_en():
    rendered = system_prompt(
        "answer_v5", subject="Kayky Souza", no_answer="Não sei.", subject_en="Kayky Souza"
    )
    assert "{{subject_en}}" not in rendered
    assert "Kayky Souza" in rendered


def test_answer_v5_subject_en_fallback_to_subject():
    # sem subject_en explícito → usa subject como fallback
    rendered = system_prompt("answer_v5", subject="Kayky Souza", no_answer="Não sei.")
    assert "{{subject_en}}" not in rendered
    assert "Kayky Souza" in rendered


def test_answer_v5_contains_en_refusal_phrase():
    rendered = system_prompt("answer_v5", subject="X", no_answer="N/A", subject_en="X")
    assert "I don't know" in rendered


def test_answer_v5_contains_pt_refusal_placeholder_replaced():
    rendered = system_prompt("answer_v5", subject="X", no_answer="Não sei nada.", subject_en="X")
    assert "Não sei nada." in rendered
    assert "{{NO_ANSWER}}" not in rendered


def test_answer_v5_distinct_from_v4():
    v4 = system_prompt("answer_v4", subject="X", no_answer="N/A")
    v5 = system_prompt("answer_v5", subject="X", no_answer="N/A")
    assert v4 != v5


# --- answer_v7 equivalência byte-a-byte ---


def test_answer_v7_file_exists():
    assert (PROMPTS_DIR / "answer_v7.md").is_file()


def test_answer_v7_kayky_equals_v5_byte_for_byte():
    """sem regras → v7 idêntico ao v5 para o corpus kayky."""
    from app.config import get_corpus_meta

    meta = get_corpus_meta("kayky")
    assert meta is not None
    kwargs = dict(subject=meta.subject, no_answer=meta.no_answer, subject_en=meta.subject_en)
    v5 = system_prompt("answer_v5", **kwargs, rules=[])
    v7 = system_prompt("answer_v7", **kwargs, rules=meta.rules)
    assert v7 == v5


def test_answer_v7_empresa_equals_v6_byte_for_byte():
    """com regras de contrato → v7 idêntico ao v6 para o corpus empresa."""
    from app.config import get_corpus_meta

    meta = get_corpus_meta("empresa")
    assert meta is not None
    kwargs = dict(subject=meta.subject, no_answer=meta.no_answer, subject_en=meta.subject_en)
    v6 = system_prompt("answer_v6", **kwargs, rules=[])
    v7 = system_prompt("answer_v7", **kwargs, rules=meta.rules)
    assert v7 == v6


def test_answer_v7_subject_resolved_kayky():
    from app.config import get_corpus_meta

    meta = get_corpus_meta("kayky")
    assert meta is not None
    rendered = system_prompt(
        "answer_v7", subject=meta.subject, no_answer=meta.no_answer, subject_en=meta.subject_en
    )
    assert "{{subject}}" not in rendered
    assert meta.subject in rendered


def test_answer_v7_subject_resolved_empresa():
    from app.config import get_corpus_meta

    meta = get_corpus_meta("empresa")
    assert meta is not None
    rendered = system_prompt(
        "answer_v7",
        subject=meta.subject,
        no_answer=meta.no_answer,
        subject_en=meta.subject_en,
        rules=meta.rules,
    )
    assert "{{subject}}" not in rendered
    assert "{{regras_do_corpus}}" not in rendered


def test_answer_v7_no_rules_removes_placeholder_line():
    """placeholder inteiro removido; não deixa linha em branco nem {{regras_do_corpus}}."""
    rendered = system_prompt("answer_v7", subject="X", no_answer="N/A", rules=[])
    assert "{{regras_do_corpus}}" not in rendered
    assert "\n\n\n" not in rendered  # sem linha extra em branco


def test_answer_v7_with_rules_injects_lines():
    regras = ["Regra alpha.", "Regra beta."]
    rendered = system_prompt("answer_v7", subject="X", no_answer="N/A", rules=regras)
    assert "- Regra alpha." in rendered
    assert "- Regra beta." in rendered
    assert "{{regras_do_corpus}}" not in rendered
