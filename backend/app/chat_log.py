"""local chat log: append-only jsonl, on-demand judge, save-to-dataset."""

import json
import re
import secrets
import threading
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "evals" / "results"

CHAT_JUDGE_PROMPT_VERSION = "judge_chat_v1"
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


class LogContextItem(BaseModel):
    text: str
    score: float
    source: str = ""
    page: int | None = None


class ChatVerdict(BaseModel):
    faithfulness: bool
    relevance: bool
    correctness: bool | None = None  # null when no reference answer was given
    reason: str


class ChatLogEntry(BaseModel):
    id: str
    ts: datetime
    corpus: str
    question: str
    answer: str
    contexts: list[LogContextItem]
    model_used: str
    config: dict
    judge: ChatVerdict | None = None


# ids currently being judged — prevents duplicate concurrent judge calls
_judging: set[str] = set()
_judging_lock = threading.Lock()


def new_id() -> str:
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    return f"{ts}-{secrets.token_hex(2)}"


def _log_path(corpus: str) -> Path:
    return RESULTS_DIR / corpus / "chat-log.jsonl"


def _read_all(corpus: str) -> list[ChatLogEntry]:
    """read all entries; last write wins on duplicate id."""
    path = _log_path(corpus)
    if not path.exists():
        return []
    by_id: dict[str, ChatLogEntry] = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            entry = ChatLogEntry.model_validate_json(line)
            by_id[entry.id] = entry
        except Exception:
            pass
    return list(by_id.values())


def _rewrite(corpus: str, entries: list[ChatLogEntry]) -> None:
    path = _log_path(corpus)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(e.model_dump_json() for e in entries)
    path.write_text(text + "\n" if text else "")


def append(entry: ChatLogEntry) -> None:
    """fast path: append without rewriting the full file."""
    path = _log_path(entry.corpus)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(entry.model_dump_json() + "\n")


def list_recent(corpus: str, limit: int = 20) -> list[ChatLogEntry]:
    """returns up to `limit` entries, newest first."""
    all_entries = _read_all(corpus)
    return list(reversed(all_entries[-limit:]))


def get_entry(corpus: str, entry_id: str) -> ChatLogEntry | None:
    for e in _read_all(corpus):
        if e.id == entry_id:
            return e
    return None


def update_judge(corpus: str, entry_id: str, verdict: ChatVerdict) -> ChatLogEntry | None:
    entries = _read_all(corpus)
    for i, e in enumerate(entries):
        if e.id == entry_id:
            entries[i] = e.model_copy(update={"judge": verdict})
            _rewrite(corpus, entries)
            return entries[i]
    return None


def acquire_judge_lock(entry_id: str) -> bool:
    """returns True if the lock was acquired (not already in progress)."""
    with _judging_lock:
        if entry_id in _judging:
            return False
        _judging.add(entry_id)
        return True


def release_judge_lock(entry_id: str) -> None:
    with _judging_lock:
        _judging.discard(entry_id)


def parse_verdict(raw: str) -> ChatVerdict:
    """parse json from llm, raises ValueError on bad output."""
    cleaned = FENCE.sub("", raw.strip())
    data = json.loads(cleaned)
    return ChatVerdict.model_validate(data)


def judge_entry(
    entry: ChatLogEntry,
    *,
    expected: str | None = None,
    generate=None,
    model: str | None = None,
) -> ChatVerdict:
    """call the llm judge for a chat log entry; correctness only when expected is given."""
    from app import llm
    from app.config import get_settings

    generate = generate or llm.generate
    model = model or get_settings().judge_model

    from pathlib import Path

    prompt_path = Path(__file__).parent / "prompts" / f"{CHAT_JUDGE_PROMPT_VERSION}.md"
    system = prompt_path.read_text()

    payload = json.dumps(
        {
            "question": entry.question,
            "answer": entry.answer,
            "contexts": [c.text for c in entry.contexts],
            "expected": expected,
        },
        ensure_ascii=False,
        indent=2,
    )

    raw = generate(payload, system=system, temperature=0.0, model=model, json_mode=True)
    try:
        return parse_verdict(raw)
    except (ValueError, Exception) as e:
        retry = f"{payload}\n\nYour previous output was invalid ({e}). Return only the JSON."
        raw = generate(retry, system=system, temperature=0.0, model=model, json_mode=True)
        return parse_verdict(raw)


def next_chat_case_id(dataset_path: Path) -> str:
    """returns next id in the cNN series (c01, c02, ...)."""
    if not dataset_path.exists():
        return "c01"
    ids: list[int] = []
    for line in dataset_path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            cid = json.loads(line).get("id", "")
            if cid.startswith("c") and cid[1:].isdigit():
                ids.append(int(cid[1:]))
        except Exception:
            pass
    return f"c{max(ids, default=0) + 1:02d}"
