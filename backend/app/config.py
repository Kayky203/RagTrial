"""settings from env / root .env. model names are never hardcoded."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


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

    chat_rpm: int = 30  # per-IP requests per minute for /chat; 0 = disabled
    chat_daily_cap: int = 0  # global daily cap for /chat; 0 = disabled


@lru_cache
def get_settings() -> Settings:
    return Settings()
