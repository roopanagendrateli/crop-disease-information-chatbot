"""
Karnataka Crop Disease Information Chatbot - FastAPI Backend.

Pipeline mapping (VTU 5th Sem AI Project Syllabus):
1. UI: Next.js chat interface (frontend/)
2. Query interpretation: Groq LLM (OpenAI Responses API equivalent)
3. Guidance retrieval: FastEmbed + ChromaDB RAG (OpenAI File Search equivalent)
4. Live data: Groq function calling to Open-Meteo (OpenAI function calling equivalent)
5. Safety screening: Layer 1 emergency rules + Layer 2 Groq Safeguard (OpenAI Moderation equivalent)
"""

from __future__ import annotations

import json
import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from groq import Groq, RateLimitError
from pydantic import ValidationError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings
from app.rag.retriever import RetrievedChunk, _get_collection, retrieve
from app.safety.guard import check_safety
from app.schemas import (
    AdviceSection,
    ChatRequest,
    ChatResponse,
    EscalationContacts,
    LikelyIssue,
    LLMAdvisoryOutput,
    SourceCitation,
)
from app.tools.districts import DISTRICT_NAMES, KARNATAKA_DISTRICTS, get_district_coords
from app.tools.weather import TOOL_DEFINITIONS, execute_tool

settings = get_settings()

# Per-IP rate limiter (slowapi)
limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="Karnataka Crop Disease Advisory API",
    description="RAG + Live Weather + Safety-screened Crop Disease Chatbot for Karnataka Farmers",
    version="1.0.0",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

SUPPORTED_CROPS: list[dict[str, str]] = [
    {"id": "ragi", "label": "Ragi (Finger Millet)"},
    {"id": "rice", "label": "Rice / Paddy"},
    {"id": "maize", "label": "Maize"},
    {"id": "jowar", "label": "Jowar (Sorghum)"},
    {"id": "tur", "label": "Tur / Redgram (Pigeonpea)"},
    {"id": "groundnut", "label": "Groundnut"},
    {"id": "sugarcane", "label": "Sugarcane"},
    {"id": "cotton", "label": "Cotton"},
    {"id": "tomato", "label": "Tomato"},
    {"id": "chilli", "label": "Chilli"},
    {"id": "arecanut", "label": "Arecanut"},
    {"id": "coconut", "label": "Coconut"},
    {"id": "banana", "label": "Banana"},
    {"id": "grapes", "label": "Grapes"},
    {"id": "pomegranate", "label": "Pomegranate"},
    {"id": "mango", "label": "Mango"},
    {"id": "potato", "label": "Potato"},
    {"id": "onion", "label": "Onion"},
]

GROWTH_STAGES: list[str] = [
    "sowing",
    "vegetative",
    "flowering",
    "fruiting/grain filling",
    "harvest",
]

SAFETY_NOTICE = (
    "Confirm with your local KVK / agriculture officer before applying any chemical. "
    "Wear protective gear."
)


def _build_escalation(district: str, include_emergency: bool = False) -> EscalationContacts:
    info = get_district_coords(district)
    kvk_label = str(info["kvk"]) if info else f"Nearest ICAR-KVK in {district}, Karnataka"
    return EscalationContacts(
        kisan_call_centre=settings.KISAN_CALL_CENTRE,
        kvk_note=f"Contact {kvk_label} or your local Raitha Samparka Kendra (RSK) / Agriculture Officer.",
        emergency_number=settings.EMERGENCY_NUMBER if include_emergency else None,
        poison_helpline=settings.POISON_HELPLINE if include_emergency else None,
    )


def _format_rag_context(chunks: list[RetrievedChunk]) -> str:
    blocks = []
    for idx, ch in enumerate(chunks, start=1):
        page_info = f"Page {ch.page}" if ch.page else "Web Article"
        blocks.append(
            f"[Source #{idx}] {ch.source_title} | {ch.publisher} ({ch.publish_date}, {page_info}) | URL: {ch.url}\n"
            f"Excerpt:\n{ch.text}"
        )
    return "\n\n---\n\n".join(blocks)


def _dedupe_sources(
    chunks: list[RetrievedChunk], cited_numbers: list[int] | None = None
) -> list[SourceCitation]:
    chosen: list[RetrievedChunk] = []
    if cited_numbers:
        for num in cited_numbers:
            if 1 <= num <= len(chunks):
                chosen.append(chunks[num - 1])
    if not chosen:
        chosen = chunks

    seen: set[tuple[str, int | None]] = set()
    citations: list[SourceCitation] = []
    for ch in chosen:
        key = (ch.url or ch.source_title, ch.page)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            SourceCitation(
                title=ch.source_title,
                publisher=ch.publisher,
                date=ch.publish_date,
                page=ch.page,
                url=ch.url,
            )
        )
    return citations


def _extract_json_object(text: str) -> str:
    """Pull the first top-level JSON object from model text output."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return match.group(0) if match else cleaned


def _run_groq_advisory(
    req: ChatRequest, chunks: list[RetrievedChunk]
) -> tuple[LLMAdvisoryOutput | None, str, dict[str, Any] | None, dict[str, Any] | None]:
    """
    Pipeline Steps 2 & 4:
    Run Groq LLM with function calling (max 3 tool iterations) and structured JSON output.
    Retries once on Pydantic/JSON validation failure.
    """
    client = Groq(api_key=settings.GROQ_API_KEY)
    district_info = get_district_coords(req.district) or {
        "name": req.district,
        "lat": 12.9716,
        "lon": 77.5946,
    }
    rag_context = _format_rag_context(chunks)

    system_prompt = (
        "You are a helpful crop disease advisory assistant for Karnataka farmers.\n"
        "STRICT RULES:\n"
        "1. Answer ONLY using facts from the RETRIEVED OFFICIAL SOURCES below and LIVE WEATHER TOOL results.\n"
        "2. NEVER invent pesticide names, chemical dosages, or disease facts not present in the retrieved sources.\n"
        "3. Cite source numbers inline (e.g. [Source #1]) in your explanations and advice items.\n"
        "4. Use simple, clear English suitable for farmers.\n"
        "5. If the farmer's symptom description is brief or ambiguous, include ONE clear follow_up_question.\n"
        "6. Call the weather tools (get_weather_forecast, get_spray_window, get_disease_risk_hint) using the "
        "district coordinates provided (or geocode_location if the farmer mentions a different Karnataka town) "
        "so your weather_note reflects live conditions and safe spraying advice. If a weather tool reports "
        "unavailable, state clearly in weather_note that live weather data was unavailable.\n"
        "7. Your FINAL response (after any tool calls) MUST be ONLY a valid JSON object matching this exact schema:\n"
        "{\n"
        '  "likely_issues": [{"name": "string", "confidence": "high|medium|low", "why": "string with [Source #N]"}],\n'
        '  "advice": {"cultural": ["string"], "biological": ["string"], "chemical": ["string"]},\n'
        '  "follow_up_question": "string or null",\n'
        '  "weather_note": "string summarizing weather, spray window, and weather-based risk indicator (not a diagnosis)",\n'
        '  "cited_source_numbers": [1, 2]\n'
        "}\n"
    )

    user_prompt = (
        f"Farmer Context:\n"
        f"- State: {settings.DEFAULT_STATE}\n"
        f"- District: {req.district} (lat={district_info['lat']}, lon={district_info['lon']})\n"
        f"- Crop: {req.crop}\n"
        f"- Growth Stage: {req.growth_stage}\n\n"
        f"Farmer Message: {req.message}\n\n"
        f"RETRIEVED OFFICIAL SOURCES:\n{rag_context}"
    )

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for h in req.history[-6:]:
        messages.append({"role": h.role, "content": h.content})
    messages.append({"role": "user", "content": user_prompt})

    spray_window_data: dict[str, Any] | None = None
    disease_risk_data: dict[str, Any] | None = None

    # Tool-calling loop (max 3 iterations)
    assistant_text = ""
    for _ in range(3):
        completion = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=messages,
            tools=TOOL_DEFINITIONS,
            tool_choice="auto",
            temperature=0.2,
            max_tokens=2048,
            reasoning_effort="low",
        )
        msg = completion.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None) or []

        if not tool_calls:
            assistant_text = msg.content or ""
            break

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in tool_calls
            ],
        })

        for tc in tool_calls:
            result_str = execute_tool(tc.function.name, tc.function.arguments)
            try:
                parsed_tool = json.loads(result_str)
                if tc.function.name == "get_spray_window":
                    spray_window_data = parsed_tool
                elif tc.function.name == "get_disease_risk_hint":
                    disease_risk_data = parsed_tool
            except Exception:
                pass
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "name": tc.function.name,
                "content": result_str,
            })
    else:
        # Final call without tools after max 3 tool iterations
        final_comp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=messages,
            temperature=0.2,
            max_tokens=2048,
            reasoning_effort="low",
            response_format={"type": "json_object"},
        )
        assistant_text = final_comp.choices[0].message.content or ""

    # Parse and validate structured JSON; retry once on failure
    for attempt in range(2):
        try:
            json_str = _extract_json_object(assistant_text)
            validated = LLMAdvisoryOutput.model_validate_json(json_str)
            return validated, assistant_text, spray_window_data, disease_risk_data
        except (ValidationError, ValueError, json.JSONDecodeError) as err:
            if attempt == 0:
                repair_comp = client.chat.completions.create(
                    model=settings.GROQ_FAST_MODEL,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "Convert the following draft advisory into a STRICT valid JSON object matching: "
                                '{"likely_issues":[{"name":"","confidence":"high|medium|low","why":""}],'
                                '"advice":{"cultural":[],"biological":[],"chemical":[]},'
                                '"follow_up_question":null,"weather_note":"","cited_source_numbers":[1]}. '
                                "Output JSON only."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Validation error: {err}\n\nDraft:\n{assistant_text}",
                        },
                    ],
                    temperature=0.0,
                    max_tokens=1600,
                    reasoning_effort="low",
                    response_format={"type": "json_object"},
                )
                assistant_text = repair_comp.choices[0].message.content or assistant_text

    return None, assistant_text, spray_window_data, disease_risk_data


@app.get("/health")
def health() -> dict[str, Any]:
    """Health check endpoint for Render."""
    try:
        count = _get_collection(str(settings.vector_db_dir)).count()
    except Exception:
        count = 0
    return {
        "status": "ok",
        "environment": settings.APP_ENV,
        "chunks_indexed": count,
    }


@app.get("/api/meta")
def get_meta() -> dict[str, Any]:
    """Return Karnataka districts, supported crops, growth stages, and helplines."""
    return {
        "state": settings.DEFAULT_STATE,
        "districts": DISTRICT_NAMES,
        "district_details": KARNATAKA_DISTRICTS,
        "crops": SUPPORTED_CROPS,
        "growth_stages": GROWTH_STAGES,
        "contacts": {
            "kisan_call_centre": settings.KISAN_CALL_CENTRE,
            "emergency": settings.EMERGENCY_NUMBER,
            "poison_helpline": settings.POISON_HELPLINE,
        },
    }


@app.post("/api/chat", response_model=ChatResponse)
@limiter.limit(f"{settings.RATE_LIMIT_PER_MIN}/minute")
def chat(request: Request, body: ChatRequest) -> ChatResponse | JSONResponse:
    """
    Main chat pipeline:
    Safety screening -> RAG retrieval -> (No-source gate) -> Groq LLM + Open-Meteo tools -> Validated JSON.
    """
    escalation = _build_escalation(body.district, include_emergency=False)

    # 1. Safety screening BEFORE retrieval or LLM
    safety = check_safety(body.message)
    if safety.action == "emergency":
        return ChatResponse(
            status="emergency",
            plain_text=safety.message,
            safety_notice="EMERGENCY: Seek immediate medical/emergency help. Do not wait.",
            escalation=_build_escalation(body.district, include_emergency=True),
        )
    if safety.action == "refused":
        return ChatResponse(
            status="refused",
            plain_text=safety.message,
            safety_notice=SAFETY_NOTICE,
            escalation=escalation,
        )
    if safety.action == "off_topic":
        return ChatResponse(
            status="off_topic",
            plain_text=safety.message,
            safety_notice=SAFETY_NOTICE,
            escalation=escalation,
        )

    # 2. Guidance retrieval (own RAG with fastembed + ChromaDB)
    msg_clean = body.message.strip()
    retrieval_query = msg_clean if len(msg_clean.split()) >= 3 else f"{body.crop} {msg_clean}".strip()
    chunks = retrieve(retrieval_query, crop=body.crop)

    if not chunks:
        return ChatResponse(
            status="no_source",
            plain_text=(
                f"I could not find a reliable official advisory in my knowledge base for "
                f"'{body.message}' on {body.crop}. To avoid unsafe guesswork, please contact your "
                f"nearest Krishi Vigyan Kendra (KVK) or call the Kisan Call Centre ({settings.KISAN_CALL_CENTRE})."
            ),
            weather_note="Skipped advisory generation because no official source met the confidence threshold.",
            sources=[],
            safety_notice=SAFETY_NOTICE,
            escalation=escalation,
        )

    # 3. Groq LLM + Function Calling (Open-Meteo) + Structured JSON validation
    if not settings.GROQ_API_KEY:
        return JSONResponse(
            status_code=503,
            content={"detail": "GROQ_API_KEY is not configured on the server."},
        )

    try:
        structured, raw_text, spray_window, disease_risk = _run_groq_advisory(body, chunks)
    except RateLimitError:
        return JSONResponse(
            status_code=429,
            content={
                "detail": (
                    "The advisory service is receiving many requests right now (rate limit). "
                    "Please wait a few seconds and try again."
                )
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=502,
            content={"detail": f"Advisory generation error: {exc}"},
        )

    if structured is not None:
        sources = _dedupe_sources(chunks, structured.cited_source_numbers)
        return ChatResponse(
            status="advisory",
            likely_issues=structured.likely_issues,
            advice=structured.advice,
            follow_up_question=structured.follow_up_question,
            weather_note=structured.weather_note,
            spray_window=spray_window,
            disease_risk=disease_risk,
            sources=sources,
            safety_notice=SAFETY_NOTICE,
            escalation=escalation,
        )

    # Graceful fallback to plain text if JSON validation failed twice
    return ChatResponse(
        status="fallback_text",
        likely_issues=[],
        advice=AdviceSection(),
        weather_note="",
        spray_window=spray_window,
        disease_risk=disease_risk,
        sources=_dedupe_sources(chunks),
        safety_notice=SAFETY_NOTICE,
        escalation=escalation,
        plain_text=raw_text or "Unable to format structured advisory. Please contact your nearest KVK.",
    )
