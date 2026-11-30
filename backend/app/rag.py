"""rag pipeline. stub: only the interface the eval runner depends on."""

from pydantic import BaseModel

PROMPT_VERSION = "answer_v1"
CHUNK_SIZE = 500
TOP_K = 4


class RagResult(BaseModel):
    answer: str
    contexts: list[str]


def answer(question: str) -> RagResult:
    raise NotImplementedError("rag.answer not implemented yet")
