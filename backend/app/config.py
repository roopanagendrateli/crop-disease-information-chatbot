"""
Application configuration loaded from environment variables via pydantic-settings.

Resolves relative data paths against the project root so the backend works
consistently whether started from the repository root or from backend/.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Groq LLM & Safety
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_FAST_MODEL: str = "openai/gpt-oss-20b"
    GROQ_SAFETY_MODEL: str = "openai/gpt-oss-safeguard-20b"
    GROQ_BASE_URL: str = "https://api.groq.com"

    @property
    def groq_base_url(self) -> str:
        base = (self.GROQ_BASE_URL or "https://api.groq.com").strip().rstrip("/")
        if base.endswith("/openai/v1"):
            base = base[: -len("/openai/v1")]
        return base.rstrip("/")
    USE_LLM_TOOL_CALLING: bool = False

    # RAG / Embeddings
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    VECTOR_DB_PATH: str = "./data/chroma"
    DOCS_PATH: str = "./data/docs"
    TOP_K: int = 5
    SIMILARITY_THRESHOLD: float = 0.64

    # Open-Meteo Live Weather & Geocoding (Function Calling)
    WEATHER_API_BASE: str = "https://api.open-meteo.com/v1"
    GEOCODING_API_BASE: str = "https://geocoding-api.open-meteo.com/v1"

    # Escalation contacts
    KISAN_CALL_CENTRE: str = "1800-180-1551"
    EMERGENCY_NUMBER: str = "112"
    POISON_HELPLINE: str = "1800-116-117"
    DEFAULT_STATE: str = "Karnataka"

    # Server / Security
    APP_ENV: str = "development"
    PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:3000"
    ALLOWED_ORIGINS: str = "http://localhost:3000"
    RATE_LIMIT_PER_MIN: int = 20
    FASTEMBED_CACHE_PATH: str = "./models_cache"

    @property
    def model_cache_dir(self) -> Path:
        path = Path(self.FASTEMBED_CACHE_PATH)
        return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()

    @property
    def vector_db_dir(self) -> Path:
        path = Path(self.VECTOR_DB_PATH)
        return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()

    @property
    def docs_dir(self) -> Path:
        path = Path(self.DOCS_PATH)
        return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
