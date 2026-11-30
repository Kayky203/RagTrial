import json

import pytest

from evals.dataset import DATASET_PATH, DatasetError, load, missing_terms, validate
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
    assert errors == ["line 1: must_include term '2019' not in expected"]


def test_load_raises_on_errors(tmp_path, sources):
    with pytest.raises(DatasetError):
        load(write(tmp_path, good(), good()), sources)


def test_missing_terms_normalizes_case_and_whitespace():
    assert missing_terms("Joined  ACME in\n2021", ["acme in 2021", "2019"]) == ["2019"]
    assert missing_terms("anything", []) == []


def test_cli_reports_counts_and_exit_code(tmp_path, sources, capsys):
    p = write(tmp_path, good(), good(id="s", category="synthesis"))
    assert main([str(p), "--sources", str(sources)]) == 0
    assert "fact       1" in capsys.readouterr().out
    assert main([str(write(tmp_path, good(), good())), "--sources", str(sources)]) == 1


def test_repo_dataset_is_valid():
    _, errors = validate(DATASET_PATH)
    assert errors == []
