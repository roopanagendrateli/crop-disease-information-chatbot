from __future__ import annotations

from groq import Groq

from app.config import Settings


def sanitize_groq_base_url(value: str | None) -> str:
    base = (value or "https://api.groq.com").strip().rstrip("/")
    if base.endswith("/openai/v1"):
        base = base[: -len("/openai/v1")]
    return base.rstrip("/")


def create_groq_client(settings: Settings) -> Groq:
    return Groq(api_key=settings.GROQ_API_KEY, base_url=sanitize_groq_base_url(settings.GROQ_BASE_URL))
