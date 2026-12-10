"""settings from env / root .env. model names are never hardcoded."""

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
CORPORA_DIR = ROOT / "backend" / "data"


@dataclass(frozen=True)
class CorpusMeta:
    id: str
    name: str
    description: str
    subject: str
    subject_en: str  # nome do sujeito em inglês (fallback: subject)
    no_answer: str
    rules: list[str] = field(default_factory=list)  # regras específicas do corpus
    suggested_questions: list[str] = field(default_factory=list)
    sugestoes: list[dict] = field(default_factory=list)
    rodape: str = ""
    nome_curto: str = ""


_REQUIRED_CORPUS_FIELDS = {"id", "name", "description", "subject", "suggested_questions"}


def get_corpora() -> list[str]:
    """returns sorted list of discovered corpus ids."""
    if not CORPORA_DIR.is_dir():
        return []
    return sorted(
        p.name for p in CORPORA_DIR.iterdir() if p.is_dir() and (p / "corpus.json").exists()
    )


def get_corpus_meta(corpus_id: str) -> CorpusMeta | None:
    path = CORPORA_DIR / corpus_id / "corpus.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    missing = _REQUIRED_CORPUS_FIELDS - data.keys()
    if missing:
        raise ValueError(
            f"corpus {corpus_id!r}: corpus.json missing required fields: {sorted(missing)}"
        )
    subject = data["subject"]
    subject_en = data.get("subject_en", subject)
    no_answer = data.get(
        "no_answer",
        f"Não sei: essa informação não está nos documentos sobre {subject}.",
    )
    return CorpusMeta(
        id=data["id"],
        name=data["name"],
        description=data["description"],
        subject=subject,
        subject_en=subject_en,
        no_answer=no_answer,
        rules=data.get("regras", []),
        suggested_questions=data["suggested_questions"],
        sugestoes=data.get("sugestoes", []),
        rodape=data.get("rodape", ""),
        nome_curto=data.get("nome_curto", ""),
    )


def _parse_cors_raw(raw: str) -> list[str]:
    v = raw.strip()
    if not v:
        return []
    if v.startswith("["):
        return json.loads(v)
    return [o.strip() for o in v.split(",") if o.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # required and non-empty: an empty value in .env fails fast instead of at the api
    gemini_api_key: str = Field(min_length=1)
    answer_model: str = Field(min_length=1)
    judge_model: str = Field(min_length=1)
    embed_model: str = Field(min_length=1)

    llm_rpm: int = 10  # requests per minute, cache hits don't count
    llm_max_retries: int = 5
    llm_cache_dir: Path = ROOT / ".cache" / "llm"
    gemini_timeout_s: int = 20  # timeout por chamada à api (s)
    gemini_max_retries: int = 3  # tentativas antes de retornar 503

    # fallback: se GEMINI_FALLBACK_MODELS não for definido, sem fallback
    gemini_fallback_models_raw: str = Field(
        default="",
        validation_alias="gemini_fallback_models",
    )
    gemini_fallback_after: int = 2  # tentativas no modelo primário antes de trocar
    gemini_total_budget_s: float = 50.0  # orçamento total de tempo na cadeia de fallback

    @field_validator("gemini_fallback_models_raw", mode="before")
    @classmethod
    def _coerce_fallback_models(cls, v: object) -> str:
        if isinstance(v, list):
            return ",".join(str(x) for x in v)
        return str(v) if v is not None else ""

    @property
    def gemini_fallback_models(self) -> list[str]:
        return [m.strip() for m in self.gemini_fallback_models_raw.split(",") if m.strip()]

    rag_top_k: int = 12  # chunks retrieved for /chat and default eval runs
    rag_prompt_version: str = "answer_v7"  # answer prompt for /chat and default eval runs
    default_corpus: str = "kayky"  # corpus used by /chat when none is specified

    chat_rpm: int = 30  # per-IP requests per minute for /chat; 0 = disabled
    chat_daily_cap: int = 0  # global daily cap for /chat; 0 = disabled

    # public mode: activates per-day rate limits and uses public_cors_origins
    public_mode: bool = False
    rate_limit_per_ip: int = 5  # max daily questions per ip (public mode only)
    rate_limit_global: int = 100  # max daily questions globally (public mode only)
    max_question_chars: int = 300
    max_output_tokens: int = 1024

    # cors origins: comma-separated string or JSON list in env/CORS_ORIGINS.
    # stored as str to avoid pydantic-settings' automatic JSON parsing for list fields.
    # access via .cors_origins property which returns list[str].
    # dev defaults apply when CORS_ORIGINS is absent from env and .env.
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        validation_alias="cors_origins",
    )

    @field_validator("cors_origins_raw", mode="before")
    @classmethod
    def _coerce_cors(cls, v: object) -> str:
        # accept list[str] when passed programmatically (e.g. in tests)
        if isinstance(v, list):
            return ",".join(str(x) for x in v)
        return str(v) if v is not None else ""

    @property
    def cors_origins(self) -> list[str]:
        return _parse_cors_raw(self.cors_origins_raw)

    # public cors origins: used when public_mode=true
    public_cors_origins_raw: str = Field(
        default="",
        validation_alias="public_cors_origins",
    )

    @field_validator("public_cors_origins_raw", mode="before")
    @classmethod
    def _coerce_public_cors(cls, v: object) -> str:
        if isinstance(v, list):
            return ",".join(str(x) for x in v)
        return str(v) if v is not None else ""

    @property
    def public_cors_origins(self) -> list[str]:
        return _parse_cors_raw(self.public_cors_origins_raw)

    @property
    def active_cors_origins(self) -> list[str]:
        """returns public_cors_origins when public_mode; otherwise cors_origins."""
        return self.public_cors_origins if self.public_mode else self.cors_origins


@lru_cache
def get_settings() -> Settings:
    return Settings()


class StartupConfig(NamedTuple):
    cors_origins: list[str]
    public_mode: bool
    rate_limit_per_ip: int
    rate_limit_global: int
    max_question_chars: int
    max_output_tokens: int


def get_startup_config() -> StartupConfig:
    """read startup-relevant settings without requiring gemini_api_key."""

    class _C(BaseSettings):
        model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
        public_mode: bool = False
        rate_limit_per_ip: int = 5
        rate_limit_global: int = 100
        max_question_chars: int = 300
        max_output_tokens: int = 1024
        cors_origins_raw: str = Field(
            default="http://localhost:5173,http://127.0.0.1:5173",
            validation_alias="cors_origins",
        )
        public_cors_origins_raw: str = Field(default="", validation_alias="public_cors_origins")

        @field_validator("cors_origins_raw", "public_cors_origins_raw", mode="before")
        @classmethod
        def _coerce(cls, v: object) -> str:
            if isinstance(v, list):
                return ",".join(str(x) for x in v)
            return str(v) if v is not None else ""

    c = _C()
    cors = _parse_cors_raw(c.public_cors_origins_raw if c.public_mode else c.cors_origins_raw)
    return StartupConfig(
        cors_origins=cors,
        public_mode=c.public_mode,
        rate_limit_per_ip=c.rate_limit_per_ip,
        rate_limit_global=c.rate_limit_global,
        max_question_chars=c.max_question_chars,
        max_output_tokens=c.max_output_tokens,
    )


def get_cors_origins_at_startup() -> list[str]:
    """backward-compat wrapper around get_startup_config."""
    return get_startup_config().cors_origins
