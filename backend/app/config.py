"""settings from env / root .env. model names are never hardcoded."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    gemini_api_key: str
    answer_model: str
    judge_model: str
    embed_model: str

    llm_rpm: int = 10  # requests per minute, cache hits don't count
    llm_max_retries: int = 5
    llm_cache_dir: Path = ROOT / ".cache" / "llm"


@lru_cache
def get_settings() -> Settings:
    return Settings()
