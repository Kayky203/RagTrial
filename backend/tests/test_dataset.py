import json

import pytest

from evals.dataset import (
    DATASET_PATH,
    DATASET_VERSION,
    DatasetError,
    forbidden_terms,
    load,
    missing_terms,
    normalize,
    validate,
)
from evals.validate_dataset import main


def good(**kw):
    return {
        "id": "fact-1",
        "category": "fact",
        "question": "q",
        "expected": "joined in 2021 as engineer",
        "source": "cv.md",
        **kw,
    }


@pytest.fixture
def sources(tmp_path):
    d = tmp_path / "sources"
    d.mkdir()
    (d / "cv.md").write_text("x")
    return d


def write(tmp_path, *rows):
    p = tmp_path / "dataset.jsonl"
    p.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows) + "\n")
    return p


def test_valid_dataset(tmp_path, sources):
    p = write(tmp_path, good(must_include=["2021"]), "", good(id="na", category="no_answer"))
    cases, errors = validate(p, sources)
    assert errors == [] and len(cases) == 2


def test_invalid_json_and_schema_errors(tmp_path, sources):
    p = write(tmp_path, "{not json", good(category="opinion"), good(extra="x"), good(question=""))
    _, errors = validate(p, sources)
    assert [e.split(":")[0] for e in errors] == ["line 1", "line 2", "line 3", "line 4"]
    assert "category" in errors[1] and "extra" in errors[2] and "question" in errors[3]


def test_duplicate_ids(tmp_path, sources):
    _, errors = validate(write(tmp_path, good(), good()), sources)
    assert errors == ["line 2: duplicate id 'fact-1' (first on line 1)"]


def test_missing_source_file(tmp_path, sources):
    _, errors = validate(write(tmp_path, good(source="nope.md")), sources)
    assert "source 'nope.md' not found" in errors[0]


def test_source_outside_sources_dir_rejected(tmp_path, sources):
    (tmp_path / "secret.md").write_text("x")
    _, errors = validate(write(tmp_path, good(source="../secret.md")), sources)
    assert "not found" in errors[0]


def test_source_required_except_no_answer(tmp_path, sources):
    row = good()
    del row["source"]
    _, errors = validate(write(tmp_path, row), sources)
    assert "source is required" in errors[0]


def test_must_include_must_be_in_expected(tmp_path, sources):
    _, errors = validate(write(tmp_path, good(must_include=["2021", "2019"])), sources)
    assert errors == ["line 1: must_include '2019' not in expected"]


def test_load_raises_on_errors(tmp_path, sources):
    with pytest.raises(DatasetError):
        load(write(tmp_path, good(), good()), sources)


def test_missing_terms_str_backward_compat():
    assert missing_terms("Joined  ACME in\n2021", ["acme in 2021", "2019"]) == ["2019"]
    assert missing_terms("anything", []) == []


def test_normalize_accent_insensitive():
    assert normalize("março") == normalize("marco")
    assert normalize("intermediário") == normalize("intermediario")
    assert normalize("São Paulo") == normalize("Sao Paulo")


def test_normalize_case_insensitive():
    assert normalize("ACME") == normalize("acme")


def test_missing_terms_anyof_passes_on_first_alternative():
    result = missing_terms("the date is 03/2025", [["03/2025", "março de 2025", "mar/2025"]])
    assert result == []


def test_missing_terms_anyof_passes_on_second_alternative():
    result = missing_terms("em março de 2025 ele", [["03/2025", "março de 2025", "mar/2025"]])
    assert result == []


def test_missing_terms_anyof_fails_when_none_found():
    result = missing_terms("em 2025 ele começou", [["03/2025", "março de 2025", "mar/2025"]])
    assert result == [["03/2025", "março de 2025", "mar/2025"]]


def test_missing_terms_anyof_accent_insensitive():
    # "marco de 2025" (no accent) should match the alternative "março de 2025"
    result = missing_terms("em marco de 2025", [["03/2025", "março de 2025"]])
    assert result == []


def test_dataset_case_accepts_str_items():
    case = {
        "id": "x",
        "category": "fact",
        "question": "q",
        "expected": "e",
        "source": "cv.md",
        "must_include": ["MySQL"],
    }
    from evals.dataset import DatasetCase

    dc = DatasetCase.model_validate(case)
    assert dc.must_include == ["MySQL"]


def test_dataset_case_accepts_list_items():
    case = {
        "id": "x",
        "category": "fact",
        "question": "q",
        "expected": "e",
        "source": "cv.md",
        "must_include": [["03/2025", "março de 2025"]],
    }
    from evals.dataset import DatasetCase

    dc = DatasetCase.model_validate(case)
    assert dc.must_include == [["03/2025", "março de 2025"]]


def test_dataset_case_accepts_mixed_items():
    case = {
        "id": "x",
        "category": "fact",
        "question": "q",
        "expected": "03/2025 click jobs",
        "source": "cv.md",
        "must_include": ["click jobs", ["03/2025", "março de 2025"]],
    }
    from evals.dataset import DatasetCase

    dc = DatasetCase.model_validate(case)
    assert len(dc.must_include) == 2
    assert dc.must_include[0] == "click jobs"
    assert dc.must_include[1] == ["03/2025", "março de 2025"]


def test_validator_accepts_anyof_when_one_alternative_in_expected(tmp_path, sources):
    # expected contains "03/2025" — one alternative matches; no error expected
    row = good(
        expected="joined in 03/2025 and left in 2026",
        must_include=[["03/2025", "março de 2025"]],
    )
    _, errors = validate(write(tmp_path, row), sources)
    assert errors == []


def test_validator_rejects_anyof_when_no_alternative_in_expected(tmp_path, sources):
    row = good(must_include=[["2019", "jan/2019"]])
    _, errors = validate(write(tmp_path, row), sources)
    assert len(errors) == 1
    assert "[2019 | jan/2019]" in errors[0]


def test_dataset_version_constant():
    assert DATASET_VERSION == "v6"


def test_cli_reports_counts_and_exit_code(tmp_path, sources, capsys):
    p = write(tmp_path, good(), good(id="s", category="synthesis"))
    assert main([str(p), "--sources", str(sources)]) == 0
    assert "fact       1" in capsys.readouterr().out
    assert main([str(write(tmp_path, good(), good())), "--sources", str(sources)]) == 1


def test_expected_lang_accepted(tmp_path, sources):
    row = good(expected="joined in 2021", expected_lang="en")
    _, errors = validate(write(tmp_path, row), sources)
    assert errors == []


def test_expected_lang_pt_accepted(tmp_path, sources):
    row = good(expected_lang="pt")
    _, errors = validate(write(tmp_path, row), sources)
    assert errors == []


def test_expected_lang_invalid_rejected(tmp_path, sources):
    row = good(expected_lang="fr")
    _, errors = validate(write(tmp_path, row), sources)
    assert any("expected_lang" in e for e in errors)


def test_expected_lang_none_by_default():
    from evals.dataset import DatasetCase

    dc = DatasetCase.model_validate(
        {"id": "x", "category": "fact", "question": "q", "expected": "e", "source": "cv.md"}
    )
    assert dc.expected_lang is None


def test_repo_dataset_is_valid():
    _, errors = validate(DATASET_PATH)
    assert errors == []


# --- forbidden_terms / must_not_include ---


def test_forbidden_terms_hit():
    assert forbidden_terms("He used NestJS and Docker.", ["NestJS"]) == ["NestJS"]


def test_forbidden_terms_no_hit():
    assert forbidden_terms("He used Node.js and Docker.", ["NestJS", "Kubernetes"]) == []


def test_forbidden_terms_case_insensitive():
    assert forbidden_terms("He used nestjs here.", ["NestJS"]) == ["NestJS"]


def test_forbidden_terms_accent_insensitive():
    # "não" normaliza para "nao"
    assert forbidden_terms("Ele não usa Django.", ["Django"]) == ["Django"]
    assert forbidden_terms("nao tem experiencia", ["não"]) == ["não"]


def test_forbidden_terms_empty_list():
    assert forbidden_terms("qualquer texto", []) == []


def test_forbidden_terms_empty_text():
    assert forbidden_terms("", ["NestJS"]) == []


def test_must_not_include_accepted(tmp_path, sources):
    row = good(must_not_include=["Kubernetes"])
    _, errors = validate(write(tmp_path, row), sources)
    assert errors == []


def test_must_not_include_found_in_expected_rejected(tmp_path, sources):
    # expected contém termo proibido → erro de validação
    row = good(
        expected="joined in 2021 as engineer using Kubernetes",
        must_not_include=["Kubernetes"],
    )
    _, errors = validate(write(tmp_path, row), sources)
    assert any("must_not_include" in e and "Kubernetes" in e for e in errors)


def test_must_not_include_default_empty():
    from evals.dataset import DatasetCase

    dc = DatasetCase.model_validate(
        {"id": "x", "category": "fact", "question": "q", "expected": "e", "source": "cv.md"}
    )
    assert dc.must_not_include == []
