"""eval dataset schema (one DatasetCase per line of dataset.jsonl) + validation."""

import unicodedata
from collections import Counter
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.schemas import Category

ROOT = Path(__file__).resolve().parents[1]
DATASETS_DIR = ROOT / "evals" / "datasets"
CORPORA_DIR = ROOT / "backend" / "data"
DEFAULT_CORPUS = "kayky"
DATASET_VERSION = "v6"

# default paths for the kayky corpus (backward compat)
DATASET_PATH = DATASETS_DIR / f"{DEFAULT_CORPUS}.jsonl"
SOURCES_DIR = CORPORA_DIR / DEFAULT_CORPUS / "sources"


def corpus_dataset_path(corpus_id: str) -> Path:
    return DATASETS_DIR / f"{corpus_id}.jsonl"


def corpus_sources_dir(corpus_id: str) -> Path:
    return CORPORA_DIR / corpus_id / "sources"


# a must_include item is either a plain string or a list of alternatives (any-of)
_MustIncludeStr = Annotated[str, Field(min_length=1)]
MustIncludeItem = _MustIncludeStr | Annotated[list[_MustIncludeStr], Field(min_length=1)]


class DatasetCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    category: Category
    question: str = Field(min_length=1)
    expected: str = Field(min_length=1)
    source: str | None = None  # file name in backend/data/sources/, none for no_answer
    # key facts/dates the answer must contain; checked before the judge.
    # each item is a string (literal) or a list of alternatives (any-of).
    must_include: list[MustIncludeItem] = []
    # termos proibidos na resposta: qualquer hit = falha determinística antes do juiz
    must_not_include: list[str] = []
    # expected language of the answer; none = not checked
    expected_lang: Literal["en", "pt"] | None = None

    @model_validator(mode="after")
    def _source_required(self):
        if self.category != Category.no_answer and not self.source:
            raise ValueError("source is required for fact/synthesis cases")
        return self


class DatasetError(Exception):
    pass


def normalize(text: str) -> str:
    """lowercase, strip accents (NFKD), collapse whitespace."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in nfkd if not unicodedata.combining(c)).split())


def missing_terms(text: str, terms: list[MustIncludeItem]) -> list[MustIncludeItem]:
    """items not satisfied in text (case/accent-insensitive substring match).

    for str items: the term must appear in text.
    for list items: at least one alternative must appear in text (any-of).
    """
    haystack = normalize(text)
    missing = []
    for item in terms:
        if isinstance(item, list):
            if not any(normalize(alt) in haystack for alt in item):
                missing.append(item)
        else:
            if normalize(item) not in haystack:
                missing.append(item)
    return missing


def forbidden_terms(text: str, terms: list[str]) -> list[str]:
    """termos de terms que aparecem em text (case/accent-insensitive).
    qualquer hit = falha determinística.
    """
    haystack = normalize(text)
    return [t for t in terms if normalize(t) in haystack]


def _fmt(e: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, err['loc'])) or 'case'}: {err['msg']}" for err in e.errors()
    )


def validate(
    path: Path = DATASET_PATH, sources_dir: Path = SOURCES_DIR
) -> tuple[list[DatasetCase], list[str]]:
    """returns (valid cases, error messages). blank lines are skipped."""
    cases: list[DatasetCase] = []
    errors: list[str] = []
    first_line: dict[str, int] = {}
    sources_root = sources_dir.resolve()

    for n, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            case = DatasetCase.model_validate_json(line)
        except ValidationError as e:
            errors.append(f"line {n}: {_fmt(e)}")
            continue

        if case.id in first_line:
            errors.append(
                f"line {n}: duplicate id {case.id!r} (first on line {first_line[case.id]})"
            )
        else:
            first_line[case.id] = n

        if case.source is not None:
            src = (sources_dir / case.source).resolve()
            if not src.is_relative_to(sources_root) or not src.is_file():
                errors.append(f"line {n}: source {case.source!r} not found in {sources_dir}")

        for item in missing_terms(case.expected, case.must_include):
            label = "[" + " | ".join(item) + "]" if isinstance(item, list) else item
            errors.append(f"line {n}: must_include {label!r} not in expected")

        for term in forbidden_terms(case.expected, case.must_not_include):
            errors.append(f"line {n}: must_not_include {term!r} found in expected")

        cases.append(case)

    return cases, errors


def load(path: Path = DATASET_PATH, sources_dir: Path = SOURCES_DIR) -> list[DatasetCase]:
    cases, errors = validate(path, sources_dir)
    if errors:
        raise DatasetError("invalid dataset:\n" + "\n".join(errors))
    return cases


def category_counts(cases: list[DatasetCase]) -> dict[Category, int]:
    counts = Counter(c.category for c in cases)
    return {cat: counts.get(cat, 0) for cat in Category}
