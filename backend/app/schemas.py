"""Pydantic request and structured response schemas for the chat API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    district: str = Field(default="Bengaluru Urban", max_length=100)
    crop: str = Field(default="ragi", max_length=80)
    growth_stage: str = Field(default="vegetative", max_length=80)
    language: Literal["en", "kn"] = "en"
    history: list[HistoryMessage] = Field(default_factory=list, max_length=6)


class LikelyIssue(BaseModel):
    name: str
    confidence: Literal["high", "medium", "low"]
    why: str


class AdviceSection(BaseModel):
    cultural: list[str] = Field(default_factory=list)
    biological: list[str] = Field(default_factory=list)
    chemical: list[str] = Field(default_factory=list)


class SourceCitation(BaseModel):
    title: str
    publisher: str
    date: str
    page: int | str | None = None
    url: str


class EscalationContacts(BaseModel):
    kisan_call_centre: str
    kvk_note: str
    emergency_number: str | None = None
    poison_helpline: str | None = None


class LLMAdvisoryOutput(BaseModel):
    """Schema enforced on Groq LLM JSON output."""

    likely_issues: list[LikelyIssue] = Field(default_factory=list)
    advice: AdviceSection = Field(default_factory=AdviceSection)
    follow_up_question: str | None = None
    weather_note: str = ""
    cited_source_numbers: list[int] = Field(default_factory=list)


class ChatResponse(BaseModel):
    status: Literal[
        "advisory",
        "no_source",
        "emergency",
        "refused",
        "off_topic",
        "fallback_text",
    ] = "advisory"
    likely_issues: list[LikelyIssue] = Field(default_factory=list)
    advice: AdviceSection = Field(default_factory=AdviceSection)
    follow_up_question: str | None = None
    weather_note: str = ""
    spray_window: dict[str, Any] | None = None
    disease_risk: dict[str, Any] | None = None
    sources: list[SourceCitation] = Field(default_factory=list)
    safety_notice: str = (
        "Confirm with your local KVK / agriculture officer before applying any chemical. "
        "Wear protective gear."
    )
    escalation: EscalationContacts
    plain_text: str | None = None
