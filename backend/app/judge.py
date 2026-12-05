"""llm-as-judge: grades one answer against expected + contexts, pass/fail per criterion."""

import json
import re
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from app import llm
from app.config import get_settings
from app.schemas import Category, Judge

JUDGE_PROMPT_VERSION = "judge_v1"
PROMPTS_DIR = Path(__file__).parent / "prompts"

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


class JudgeError(Exception):
    pass


class JudgeOutput(BaseModel):
    # what the llm must return; extra keys are ignored
    correctness: bool
    faithfulness: bool
    relevance: bool
    refusal_ok: bool | None = None
    reason: str


def load_rubric(version: str = JUDGE_PROMPT_VERSION, subject: str = "") -> str:
    return (PROMPTS_DIR / f"{version}.md").read_text().replace("{{subject}}", subject)


def parse(raw: str, category: Category) -> Judge:
    """raises ValueError on invalid output."""
    out = JudgeOutput.model_validate_json(FENCE.sub("", raw.strip()))
    if category == Category.no_answer:
        if out.refusal_ok is None:
            raise ValueError("refusal_ok must be true/false for no_answer cases")
        refusal_ok = out.refusal_ok
    else:
        refusal_ok = None  # not applicable, ignore whatever the model said
    return Judge(
        correctness=out.correctness,
        faithfulness=out.faithfulness,
        relevance=out.relevance,
        refusal_ok=refusal_ok,
        reason=out.reason,
    )


def judge(
    question: str,
    expected: str,
    answer: str,
    contexts: list[str],
    category: Category,
    *,
    generate: Callable[..., str] | None = None,
    model: str | None = None,
    prompt_version: str = JUDGE_PROMPT_VERSION,
    subject: str = "",
) -> Judge:
    generate = generate or llm.generate
    model = model or get_settings().judge_model
    category = Category(category)
    system = load_rubric(prompt_version, subject=subject)
    case = json.dumps(
        {
            "category": category.value,
            "question": question,
            "expected": expected,
            "answer": answer,
            "contexts": contexts,
        },
        ensure_ascii=False,
        indent=2,
    )

    raw = generate(case, system=system, temperature=0.0, model=model, json_mode=True)
    try:
        return parse(raw, category)
    except ValueError as e:
        # retry once with feedback; the changed prompt also bypasses the cached bad output
        retry = f"{case}\n\nYour previous output was invalid ({e}). Return only the JSON object."
        raw = generate(retry, system=system, temperature=0.0, model=model, json_mode=True)
        try:
            return parse(raw, category)
        except ValueError as e2:
            raise JudgeError(f"invalid judge output after retry: {e2}") from e2
