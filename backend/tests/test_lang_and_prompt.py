"""testes para detect_lang e renderização do prompt answer_v4."""

from app.rag import PROMPTS_DIR, system_prompt
from evals.run import detect_lang

# --- detect_lang ---


def test_detect_lang_english_question():
    assert detect_lang("What databases has Kayky used?") == "en"


def test_detect_lang_english_with_name():
    assert detect_lang("What is his English level?") == "en"


def test_detect_lang_portuguese_question():
    assert detect_lang("Quais bancos de dados o Kayky já usou?") == "pt"


def test_detect_lang_portuguese_question_no_accent():
    assert detect_lang("qual e o nivel de ingles dele") == "pt"


def test_detect_lang_mixed_is_portuguese():
    # mixed en+pt → portuguese
    assert detect_lang("What é a stack dele?") == "pt"


def test_detect_lang_very_short_is_portuguese():
    # very short / ambiguous → portuguese
    assert detect_lang("MySQL?") == "pt"


def test_detect_lang_english_synthesis():
    assert detect_lang("Which contracts do not have automatic renewal?") == "en"


def test_detect_lang_english_no_answer():
    assert detect_lang("What is the financial director's salary?") == "en"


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
    # v4 adds the language rule; they are not identical
    assert v2 != v4
    # v2 must NOT contain the language rule
    assert "english" not in v2.lower()
