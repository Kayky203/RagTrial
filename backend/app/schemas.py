"""eval results schema. single source of truth for backend, json schema and ts types."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Rate = Annotated[float, Field(ge=0, le=1)]
ChunkStrategy = Literal["section", "size"]


class Category(StrEnum):
    fact = "fact"
    synthesis = "synthesis"
    no_answer = "no_answer"


class Strict(BaseModel):
    # defaults are always serialized, so mark them required in the exported schema
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class RunConfig(Strict):
    answer_model: str
    judge_model: str
    prompt_version: str  # answer prompt
    judge_prompt_version: str
    chunk_strategy: ChunkStrategy
    chunk_size: int = Field(gt=0)  # max chars per chunk
    top_k: int = Field(gt=0)
    corpus_id: str = "kayky"  # which corpus was used; "kayky" = default/legacy
    corpus_hash: str = ""  # sha-256[:16] of sources + chunk strategy; "" = unknown (old runs)
    pdf_extract_mode: str = "layout"  # pypdf extraction_mode for pdf sources
    dataset_version: str = ""  # dataset schema version; "" = unknown (old runs)


class Judge(Strict):
    # true = pass, false = fail, null = not evaluated / not applicable
    correctness: bool
    faithfulness: bool | None
    relevance: bool | None
    refusal_ok: bool | None  # only set for no_answer cases
    reason: str


class Case(Strict):
    id: str
    category: Category
    question: str
    expected: str
    answer: str = ""
    contexts: list[str] = []
    # deterministic checks; judge skipped if either is non-empty
    must_include_missing: list[str | list[str]] = []
    must_not_include_found: list[str] = []
    judge: Judge | None = None  # null when the case errored
    latency_ms: float | None = Field(default=None, ge=0)  # null when rag errored
    cached: bool = False  # true when the answer was served from the llm disk cache
    error: str | None = None
    model_used: str | None = None  # set when a fallback model answered instead of the primary


class PassRate(Strict):
    # over non-errored cases only; null when no case applies (e.g. no no_answer cases)
    correctness: Rate | None
    faithfulness: Rate | None
    relevance: Rate | None
    refusal_ok: Rate | None


class Stats(Strict):
    n_cases: int = Field(ge=0)
    n_errors: int = Field(ge=0)  # no verdict (rag/judge crashed, quota); excluded from rates
    n_judged: int = Field(ge=0)  # n_cases - n_errors; pass-rate denominator upper bound
    pass_rate: PassRate
    avg_latency_ms: float | None = Field(ge=0)


class Summary(Stats):
    by_category: dict[Category, Stats]


class Run(Strict):
    id: str
    timestamp: datetime
    config: RunConfig
    cases: list[Case]
    summary: Summary


class RunIndexEntry(Strict):
    id: str
    timestamp: datetime
    config: RunConfig
    summary: Summary


class RunIndex(Strict):
    runs: list[RunIndexEntry]  # newest first


CRITERIA = ("correctness", "faithfulness", "relevance", "refusal_ok")


def _applies(case: Case, criterion: str) -> bool:
    if criterion == "refusal_ok" and case.category != Category.no_answer:
        return False
    if case.error is not None:
        return False  # no verdict: not a failure, reported in n_errors
    return case.judge is not None and getattr(case.judge, criterion) is not None


def _passed(case: Case, criterion: str) -> bool:
    return case.error is None and case.judge is not None and getattr(case.judge, criterion) is True


def stats(cases: list[Case]) -> Stats:
    rates = {}
    for c in CRITERIA:
        applicable = [case for case in cases if _applies(case, c)]
        passed = sum(_passed(case, c) for case in applicable)
        rates[c] = round(passed / len(applicable), 4) if applicable else None

    # cached calls are near-instant disk reads; excluding them gives true api latency.
    # null when every non-errored case was cached (or when there are no non-errored cases).
    latencies = [c.latency_ms for c in cases if c.latency_ms is not None and not c.cached]
    n_errors = sum(c.error is not None for c in cases)
    return Stats(
        n_cases=len(cases),
        n_errors=n_errors,
        n_judged=len(cases) - n_errors,
        pass_rate=PassRate(**rates),
        avg_latency_ms=round(sum(latencies) / len(latencies), 1) if latencies else None,
    )


def summarize(cases: list[Case]) -> Summary:
    by_category = {
        cat: stats([c for c in cases if c.category == cat])
        for cat in Category
        if any(c.category == cat for c in cases)
    }
    return Summary(**stats(cases).model_dump(), by_category=by_category)
