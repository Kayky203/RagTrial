"""http api. run: uv run uvicorn app.main:app --reload"""

from fastapi import FastAPI, HTTPException
from google.genai import errors
from pydantic import BaseModel, Field

from app import rag

app = FastAPI(title="project_evals")


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


@app.post("/chat", response_model=rag.RagResult)
def chat(req: ChatRequest) -> rag.RagResult:
    # sync def: fastapi runs it in a threadpool, llm calls are blocking
    try:
        return rag.answer(req.question.strip())
    except errors.APIError as e:
        raise HTTPException(status_code=502, detail=f"erro no modelo: {e.code}") from e
