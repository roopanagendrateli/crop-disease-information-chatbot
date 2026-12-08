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

import asyncio
import json
import re
import time
import os
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from groq import BadRequestError, Groq, RateLimitError
from pydantic import ValidationError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings
from app.groq_client import create_groq_client, sanitize_groq_base_url
from app.rag.retriever import RetrievedChunk, _get_embedder, _get_index, retrieve
from app.safety.guard import check_layer1_fast, check_layer2_safeguard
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
from app.tools.weather import (
    TOOL_DEFINITIONS,
    execute_tool,
    fetch_district_weather_bundle,
)

settings = get_settings()
_groq_client: Groq | None = None
_CHAT_CACHE: OrderedDict[tuple[Any, ...], tuple[float, ChatResponse]] = OrderedDict()
_CHAT_CACHE_TTL_SECONDS = 3600
_CHAT_CACHE_MAX = 200


def _get_groq_client() -> Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = create_groq_client(settings)
    return _groq_client

# Per-IP rate limiter (slowapi)
limiter = Limiter(key_func=get_remote_address)

@asynccontextmanager
async def lifespan(app: FastAPI):
    print(
        f"[STARTUP] GROQ_BASE_URL={sanitize_groq_base_url(settings.GROQ_BASE_URL)} "
        f"GROQ_MODEL={settings.GROQ_MODEL} GROQ_FAST_MODEL={settings.GROQ_FAST_MODEL} "
        f"GROQ_SAFETY_MODEL={settings.GROQ_SAFETY_MODEL}"
    )
        if os.getenv("VERCEL"):
            yield
            return
    try:
        project_root = Path(__file__).resolve().parent.parent.parent
        await run_in_threadpool(_get_index, str(project_root / "data" / "index"))
        await run_in_threadpool(_get_embedder, settings.EMBEDDING_MODEL)
        await run_in_threadpool(lambda: next(_get_embedder(settings.EMBEDDING_MODEL).embed(["crop disease warmup"])))
        if settings.GROQ_API_KEY:
            await run_in_threadpool(lambda: _get_groq_client().chat.completions.create(
                model=settings.GROQ_FAST_MODEL,
                messages=[{"role": "user", "content": "Reply OK."}],
                max_completion_tokens=4,
                temperature=0,
            ))
    except Exception as exc:
        print(f"[WARMUP] startup warmup degraded: {exc}")
    yield


app = FastAPI(
    title="Karnataka Crop Disease Advisory API",
    description="RAG + Live Weather + Safety-screened Crop Disease Chatbot for Karnataka Farmers",
    version="1.0.0",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(GZipMiddleware, minimum_size=800)

@app.middleware("http")
async def response_time_header(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Response-Time"] = f"{(time.perf_counter() - started) * 1000:.1f}ms"
    if request.url.path.startswith("/_next/static/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response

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
    for idx, ch in enumerate(chunks[:4], start=1):
        page_info = f"Page {ch.page}" if ch.page else "Web Article"
        excerpt = ch.text[:700].strip()
        blocks.append(
            f"[Source #{idx}] {ch.source_title} | {ch.publisher} ({ch.publish_date}, {page_info})\n"
            f"Excerpt: {excerpt}"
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
    """Strip reasoning/fences and keep text from first '{' to last '}'."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def _extract_failed_generation(exc: BadRequestError) -> str | None:
    """Extract Groq error.failed_generation string if present on a 400 error."""
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict) and err.get("failed_generation"):
            return str(err["failed_generation"])
    msg = str(exc)
    if "failed_generation" in msg:
        m = re.search(r"'failed_generation':\s*(['\"])(.*?)\1", msg, re.DOTALL)
        if m:
            return m.group(2)
    return None


ADVISORY_JSON_SCHEMA: dict[str, Any] = {
    "name": "advisory",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "likely_issues": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                        "why": {"type": "string"},
                    },
                    "required": ["name", "confidence", "why"],
                    "additionalProperties": False,
                },
            },
            "advice": {
                "type": "object",
                "properties": {
                    "cultural": {"type": "array", "items": {"type": "string"}},
                    "biological": {"type": "array", "items": {"type": "string"}},
                    "chemical": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["cultural", "biological", "chemical"],
                "additionalProperties": False,
            },
            "follow_up_question": {"type": ["string", "null"]},
            "weather_note": {"type": "string"},
            "cited_source_numbers": {"type": "array", "items": {"type": "integer"}},
        },
        "required": [
            "likely_issues",
            "advice",
            "follow_up_question",
            "weather_note",
            "cited_source_numbers",
        ],
        "additionalProperties": False,
    },
}


def _call_structured_advisory(
    client: Groq,
    messages: list[dict[str, Any]],
) -> tuple[LLMAdvisoryOutput | None, str]:
    """
    Single structured-output LLM call (NO tools parameter).
    Uses json_schema strict mode first, checks error.failed_generation on 400,
    falls back to json_object + one fast retry if needed.
    """
    assistant_text = ""
    try:
        comp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=messages,
            temperature=0.2,
            max_completion_tokens=1200,
            reasoning_effort="low",
            response_format={"type": "json_schema", "json_schema": ADVISORY_JSON_SCHEMA},
        )
        assistant_text = comp.choices[0].message.content or ""
    except BadRequestError as exc:
        fg = _extract_failed_generation(exc)
        if fg:
            try:
                validated = LLMAdvisoryOutput.model_validate_json(_extract_json_object(fg))
                return validated, fg
            except Exception:
                assistant_text = fg
        if not assistant_text:
            comp = client.chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=messages,
                temperature=0.2,
                max_completion_tokens=1200,
                reasoning_effort="low",
                response_format={"type": "json_object"},
            )
            assistant_text = comp.choices[0].message.content or ""

    for attempt in range(2):
        try:
            json_str = _extract_json_object(assistant_text)
            validated = LLMAdvisoryOutput.model_validate_json(json_str)
            return validated, assistant_text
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
                                "Respond with a JSON object only."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Validation error: {err}\n\nDraft:\n{assistant_text}",
                        },
                    ],
                    temperature=0.0,
                    max_completion_tokens=1000,
                    reasoning_effort="low",
                    response_format={"type": "json_object"},
                )
                assistant_text = repair_comp.choices[0].message.content or assistant_text

    return None, assistant_text


def _run_groq_advisory(
    req: ChatRequest,
    chunks: list[RetrievedChunk],
    weather_bundle: dict[str, Any] | None = None,
) -> tuple[LLMAdvisoryOutput | None, str, dict[str, Any] | None, dict[str, Any] | None]:
    """
    Pipeline Steps 2 & 4:
    Never sends tools and response_format in the same request.
    By default (USE_LLM_TOOL_CALLING=false), uses pre-fetched LIVE WEATHER DATA
    and makes ONE structured-output Groq call.
    """
    client = _get_groq_client()
    top_chunks = chunks[:4]
    rag_context = _format_rag_context(top_chunks)

    district_info = get_district_coords(req.district) or {
        "name": req.district,
        "lat": 12.9716,
        "lon": 77.5946,
    }

    spray_window_data: dict[str, Any] | None = (
        weather_bundle.get("spray_window") if weather_bundle else None
    )
    disease_risk_data: dict[str, Any] | None = (
        weather_bundle.get("disease_risk") if weather_bundle else None
    )

    weather_block = ""
    if weather_bundle and not settings.USE_LLM_TOOL_CALLING:
        weather_block = (
            "\n\nLIVE WEATHER DATA (Open-Meteo + Rule-Based Risk Indicator):\n"
            + json.dumps(
                {
                    "district": weather_bundle.get("district"),
                    "forecast": weather_bundle.get("forecast"),
                    "spray_window": spray_window_data,
                    "disease_risk": disease_risk_data,
                },
                ensure_ascii=False,
            )
        )

    system_prompt = (
        "You are a helpful crop disease advisory assistant for Karnataka farmers.\n"
        "STRICT RULES:\n"
        "1. Answer ONLY using facts from the RETRIEVED OFFICIAL SOURCES and LIVE WEATHER DATA below.\n"
        "2. NEVER invent pesticide names, chemical dosages, or disease facts not present in the retrieved sources.\n"
        "3. Cite source numbers inline (e.g. [Source #1]) in your explanations and advice items.\n"
        "4. Use simple, clear English suitable for farmers.\n"
        "5. If the symptom description is brief or ambiguous, include ONE clear follow_up_question; otherwise null.\n"
        "6. Summarize live weather, safe spraying window, and weather-based risk indicator (not a diagnosis) in weather_note.\n"
        "7. Respond with a JSON object only matching the required schema.\n"
        + ("8. Write all advice fields, likely issue names, reasons, and weather_note in simple Kannada. "
           "Keep crop/disease names also in English in brackets, and keep numbers and units unchanged.\n"
           if req.language == "kn" else
           "8. Write all advice fields, likely issue names, reasons, and weather_note in clear English.\n")
        + "9. Keep emergency and safety messages separate and static; never invent diagnosis or pesticide dosages."
    )

    user_prompt = (
        f"Farmer Context:\n"
        f"- State: {settings.DEFAULT_STATE}\n"
        f"- District: {req.district} (lat={district_info['lat']}, lon={district_info['lon']})\n"
        f"- Crop: {req.crop}\n"
        f"- Growth Stage: {req.growth_stage}\n\n"
        f"Farmer Message: {req.message}\n\n"
        f"RETRIEVED OFFICIAL SOURCES:\n{rag_context}"
        f"{weather_block}"
    )

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for h in req.history[-4:]:
        messages.append({"role": h.role, "content": h.content})
    messages.append({"role": "user", "content": user_prompt})

    # Optional syllabus demonstration mode: separate tool-calling pass (NO response_format)
    if settings.USE_LLM_TOOL_CALLING:
        tool_messages = list(messages)
        tool_comp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=tool_messages,
            tools=TOOL_DEFINITIONS,
            tool_choice="auto",
            temperature=0.2,
            max_completion_tokens=800,
            reasoning_effort="low",
        )
        t_msg = tool_comp.choices[0].message
        tool_calls = getattr(t_msg, "tool_calls", None) or []
        if tool_calls:
            tool_results: list[dict[str, Any]] = []
            for tc in tool_calls:
                result_str = execute_tool(tc.function.name, tc.function.arguments)
                tool_results.append({"tool": tc.function.name, "result": json.loads(result_str)})
                if tc.function.name == "get_spray_window":
                    spray_window_data = tool_results[-1]["result"]
                elif tc.function.name == "get_disease_risk_hint":
                    disease_risk_data = tool_results[-1]["result"]
            messages[-1]["content"] += "\n\nLIVE WEATHER TOOL RESULTS:\n" + json.dumps(
                tool_results, ensure_ascii=False
            )

    validated, raw_text = _call_structured_advisory(client, messages)
    return validated, raw_text, spray_window_data, disease_risk_data


@app.get("/health")
def health() -> dict[str, Any]:
    """Fast health check; does not touch Groq or load the embedding model."""
    try:
        _, chunks = _get_index(str(Path(__file__).resolve().parent.parent.parent / "data" / "index"))
        count = len(chunks)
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
        "districts_kn": {name: name for name in DISTRICT_NAMES},
        "crops": SUPPORTED_CROPS,
        "crops_kn": {
            "ragi": "ರಾಗಿ", "rice": "ಭತ್ತ", "maize": "ಜೋಳ", "jowar": "ಜೋಲ", "tur": "ತೊಗರಿ",
            "groundnut": "ಕಡಲೆಕಾಯಿ", "sugarcane": "ಕಬ್ಬು", "cotton": "ಹತ್ತಿ", "tomato": "ಟೊಮೆಟೊ",
            "chilli": "ಮೆಣಸಿನಕಾಯಿ", "arecanut": "ಅಡಿಕೆ", "coconut": "ತೆಂಗಿನಕಾಯಿ", "banana": "ಬಾಳೆ",
            "grapes": "ದ್ರಾಕ್ಷಿ", "pomegranate": "ದಾಳಿಂಬೆ", "mango": "ಮಾವು", "potato": "ಆಲೂಗಡ್ಡೆ",
            "onion": "ಈರುಳ್ಳಿ",
        },
        "growth_stages": GROWTH_STAGES,
        "growth_stages_kn": {
            "sowing": "ಬಿತ್ತನೆ", "vegetative": "ಸಸ್ಯ ಬೆಳವಣಿಗೆ", "flowering": "ಹೂಬಿಡುವ ಹಂತ",
            "fruiting/grain filling": "ಕಾಯಿ/ಧಾನ್ಯ ತುಂಬುವ ಹಂತ", "harvest": "ಕೊಯ್ಲು",
        },
        "contacts": {
            "kisan_call_centre": settings.KISAN_CALL_CENTRE,
            "emergency": settings.EMERGENCY_NUMBER,
            "poison_helpline": settings.POISON_HELPLINE,
        },
    }


@app.get("/api/weather/{district}")
async def get_weather(district: str, crop: str = "ragi"):
    bundle = await run_in_threadpool(fetch_district_weather_bundle, district, crop)
    return bundle


@app.get("/api/sources")
def get_sources() -> dict[str, Any]:
    sources_path = settings.docs_dir / "sources.json"
    if not sources_path.exists():
        return {"sources": [], "grouped_by_crop": {}}
    data = json.loads(sources_path.read_text(encoding="utf-8"))
    grouped: dict[str, list[dict[str, Any]]] = {}
    summary: list[dict[str, Any]] = []
    for item in data:
        source = {
            "title": item.get("title", ""),
            "publisher": item.get("publisher", ""),
            "date": item.get("publish_date", "n.d."),
            "crops": item.get("crops", []),
            "url": item.get("url", ""),
        }
        summary.append(source)
        for crop in source["crops"]:
            grouped.setdefault(str(crop), []).append(source)
    return {"sources": summary, "grouped_by_crop": grouped}


async def _chat_impl(request: Request, body: ChatRequest) -> ChatResponse | JSONResponse:
    """
    Main chat pipeline:
    1. Sync Layer 1 emergency/injection rules (immediate return on hit)
    2. Parallel retrieval + weather fetch (+ fast safeguard check if no strong match)
    3. No-source gate
    4. ONE structured-output Groq call (no tools+JSON mixed)
    """
    t_start = time.perf_counter()
    escalation = _build_escalation(body.district, include_emergency=False)

    # 1. Synchronous Layer 1 emergency & prompt-injection check
    t0 = time.perf_counter()
    l1 = check_layer1_fast(body.message)
    t_l1 = time.perf_counter() - t0
    if l1 is not None:
        print(
            f"[TIMING] crop={body.crop} district={body.district} status={l1.action} | "
            f"safety_l1={t_l1:.3f}s total={time.perf_counter() - t_start:.3f}s"
        )
        if l1.action == "emergency":
            return ChatResponse(
                status="emergency",
                plain_text=l1.message,
                safety_notice="EMERGENCY: Seek immediate medical/emergency help. Do not wait.",
                escalation=_build_escalation(body.district, include_emergency=True),
            )
        return ChatResponse(
            status="refused",
            plain_text=l1.message,
            safety_notice=SAFETY_NOTICE,
            escalation=escalation,
        )

    # 2. RAG retrieval + parallel live weather fetch (+ safeguard check if no strong match)
    msg_clean = body.message.strip()
    retrieval_query = msg_clean if len(msg_clean.split()) >= 3 else f"{body.crop} {msg_clean}".strip()

    ts_ret = time.perf_counter()
    chunks = await run_in_threadpool(retrieve, retrieval_query, body.crop, 4)
    t_ret = time.perf_counter() - ts_ret

    async def _timed_weather() -> tuple[dict[str, Any] | None, float]:
        if settings.USE_LLM_TOOL_CALLING:
            return None, 0.0
        ts = time.perf_counter()
        res = await run_in_threadpool(fetch_district_weather_bundle, body.district, body.crop)
        return res, time.perf_counter() - ts

    async def _timed_l2() -> tuple[Any, float]:
        ts = time.perf_counter()
        res = await run_in_threadpool(check_layer2_safeguard, body.message)
        return res, time.perf_counter() - ts

    strong_match = bool(chunks) and chunks[0].score >= (settings.SIMILARITY_THRESHOLD + 0.04)
    if strong_match:
        weather_bundle, t_wx = await _timed_weather()
        l2 = None
        t_l2 = 0.0
    else:
        (weather_bundle, t_wx), (l2, t_l2) = await asyncio.gather(_timed_weather(), _timed_l2())

    if l2 is not None:
        if l2.action == "refused":
            print(
                f"[TIMING] crop={body.crop} district={body.district} status=refused | "
                f"safety_l1={t_l1:.3f}s retrieval={t_ret:.3f}s weather={t_wx:.3f}s "
                f"safety_l2={t_l2:.3f}s total={time.perf_counter() - t_start:.3f}s"
            )
            return ChatResponse(
                status="refused",
                plain_text=l2.message,
                safety_notice=SAFETY_NOTICE,
                escalation=escalation,
            )
        if l2.action == "off_topic":
            print(
                f"[TIMING] crop={body.crop} district={body.district} status=off_topic | "
                f"safety_l1={t_l1:.3f}s retrieval={t_ret:.3f}s weather={t_wx:.3f}s "
                f"safety_l2={t_l2:.3f}s total={time.perf_counter() - t_start:.3f}s"
            )
            return ChatResponse(
                status="off_topic",
                plain_text=l2.message,
                safety_notice=SAFETY_NOTICE,
                escalation=escalation,
            )

    # 3. No-source gate
    if not chunks:
        print(
            f"[TIMING] crop={body.crop} district={body.district} status=no_source | "
            f"safety_l1={t_l1:.3f}s retrieval={t_ret:.3f}s weather={t_wx:.3f}s "
            f"safety_l2={t_l2:.3f}s total={time.perf_counter() - t_start:.3f}s"
        )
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

    # 4. ONE final structured-output Groq LLM call
    if not settings.GROQ_API_KEY:
        return JSONResponse(
            status_code=503,
            content={"detail": "GROQ_API_KEY is not configured on the server."},
        )

    t_llm_start = time.perf_counter()
    try:
        structured, raw_text, spray_window, disease_risk = await run_in_threadpool(
            _run_groq_advisory, body, chunks, weather_bundle
        )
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
    t_llm = time.perf_counter() - t_llm_start
    t_total = time.perf_counter() - t_start

    if structured is not None:
        print(
            f"[TIMING] crop={body.crop} district={body.district} status=advisory | "
            f"safety_l1={t_l1:.3f}s retrieval={t_ret:.3f}s weather={t_wx:.3f}s "
            f"safety_l2={t_l2:.3f}s llm={t_llm:.3f}s total={t_total:.3f}s"
        )
        sources = _dedupe_sources(chunks[:4], structured.cited_source_numbers)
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

    print(
        f"[TIMING] crop={body.crop} district={body.district} status=fallback_text | "
        f"safety_l1={t_l1:.3f}s retrieval={t_ret:.3f}s weather={t_wx:.3f}s "
        f"safety_l2={t_l2:.3f}s llm={t_llm:.3f}s total={t_total:.3f}s"
    )
    # Graceful fallback to plain text if JSON validation failed twice
    return ChatResponse(
        status="fallback_text",
        likely_issues=[],
        advice=AdviceSection(),
        weather_note="",
        spray_window=spray_window,
        disease_risk=disease_risk,
        sources=_dedupe_sources(chunks[:4]),
        safety_notice=SAFETY_NOTICE,
        escalation=escalation,
                plain_text=raw_text or "Unable to format structured advisory. Please contact your nearest KVK.",
    )


@app.post("/api/chat", response_model=ChatResponse)
@limiter.limit(f"{settings.RATE_LIMIT_PER_MIN}/minute")
async def chat(request: Request, body: ChatRequest) -> ChatResponse | JSONResponse:
    body.message = body.message.strip()
    if not body.message:
        return JSONResponse(status_code=400, content={"detail": "Please describe your crop symptoms."})
    key = (body.message.lower(), body.crop.lower(), body.district.lower(), body.growth_stage.lower(), body.language)
    now = time.monotonic()
    cached = _CHAT_CACHE.get(key)
    if cached and now - cached[0] < _CHAT_CACHE_TTL_SECONDS:
        _CHAT_CACHE.move_to_end(key)
        return cached[1].model_copy(deep=True)
    result = await _chat_impl(request, body)
    if isinstance(result, ChatResponse):
        _CHAT_CACHE[key] = (now, result.model_copy(deep=True))
        while len(_CHAT_CACHE) > _CHAT_CACHE_MAX:
            _CHAT_CACHE.popitem(last=False)
    return result


@app.post("/api/chat/stream")
@limiter.limit(f"{settings.RATE_LIMIT_PER_MIN}/minute")
async def chat_stream(request: Request, body: ChatRequest):
    async def events():
        yield "event: status\ndata: " + json.dumps({"step": "Checking safety"}, ensure_ascii=False) + "\n\n"
        yield "event: status\ndata: " + json.dumps({"step": "Searching guidelines"}, ensure_ascii=False) + "\n\n"
        l1 = check_layer1_fast(body.message)
        if l1 is not None:
            result = await chat(request, body)
        else:
            yield "event: status\ndata: " + json.dumps({"step": "Fetching weather"}, ensure_ascii=False) + "\n\n"
            yield "event: status\ndata: " + json.dumps({"step": "Writing advice"}, ensure_ascii=False) + "\n\n"
            result = await chat(request, body)
        if isinstance(result, JSONResponse):
            yield "event: error\ndata: " + json.dumps(json.loads(result.body), ensure_ascii=False) + "\n\n"
        else:
            payload = result.model_dump()
            yield "event: context\ndata: " + json.dumps({
                "sources": payload.get("sources", []),
                "weather_note": payload.get("weather_note", ""),
                "spray_window": payload.get("spray_window"),
                "disease_risk": payload.get("disease_risk"),
            }, ensure_ascii=False) + "\n\n"
            yield "event: answer\ndata: " + json.dumps(payload, ensure_ascii=False) + "\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = PROJECT_ROOT / "public"
if not STATIC_DIR.exists():
    STATIC_DIR = PROJECT_ROOT / "backend" / "static"
if not os.getenv("VERCEL") and STATIC_DIR.exists():
    app.mount("/", app=StaticFiles(directory=str(STATIC_DIR), html=True), name="frontend")
