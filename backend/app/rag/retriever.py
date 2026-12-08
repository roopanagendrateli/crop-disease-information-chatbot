"""Lazy NumPy retrieval index for Vercel and local serverless-compatible runtime."""

from __future__ import annotations
import os
import shutil

os.environ.setdefault("HF_HUB_OFFLINE", "1")
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from fastembed import TextEmbedding

from app.config import get_settings

COLLECTION_NAME = "karnataka_crop_diseases"

CROP_ALIASES: dict[str, str] = {
    "paddy": "rice", "rice/paddy": "rice", "finger millet": "ragi",
    "fingermillet": "ragi", "sorghum": "jowar", "redgram": "tur",
    "red gram": "tur", "pigeonpea": "tur", "pigeon pea": "tur",
    "tur/redgram": "tur", "toor": "tur", "peanut": "groundnut",
    "grape": "grapes", "chillies": "chilli", "chili": "chilli",
    "areca": "arecanut", "areca nut": "arecanut",
}


@dataclass
class RetrievedChunk:
    text: str
    score: float
    source_title: str
    publisher: str
    publish_date: str
    url: str
    page: int | None
    crops: str


def normalize_crop(crop: str | None) -> str | None:
    if not crop:
        return None
    cleaned = crop.strip().lower()
    if not cleaned or cleaned in {"all", "any", "none"}:
        return None
    return CROP_ALIASES.get(cleaned, cleaned)


@lru_cache
def _get_embedder(model_name: str) -> TextEmbedding:
    settings = get_settings()
    cache_dir = settings.model_cache_dir
    if os.getenv("VERCEL"):
        tmp_dir = Path("/tmp/models_cache")
        if not tmp_dir.exists():
            shutil.copytree(cache_dir, tmp_dir)
        cache_dir = tmp_dir
    os.environ["FASTEMBED_CACHE_PATH"] = str(cache_dir)
    return TextEmbedding(
        model_name=model_name,
        cache_dir=str(cache_dir),
        local_files_only=True,
    )


@lru_cache
def _get_index(index_dir: str) -> tuple[np.ndarray, list[dict[str, Any]]]:
    root = Path(index_dir)
    embeddings = np.load(root / "embeddings.npy", mmap_mode="r", allow_pickle=False)
    chunks = json.loads((root / "chunks.json").read_text(encoding="utf-8"))
    if embeddings.shape[0] != len(chunks):
        raise RuntimeError("Embeddings and chunks are mismatched")
    return embeddings.astype(np.float32, copy=False), chunks


def retrieve(
    query: str,
    crop: str | None = None,
    top_k: int | None = None,
    threshold: float | None = None,
) -> list[RetrievedChunk]:
    settings = get_settings()
    k = top_k or settings.TOP_K
    min_score = settings.SIMILARITY_THRESHOLD if threshold is None else threshold

    project_root = Path(__file__).resolve().parent.parent.parent.parent
    index_dir = project_root / "data" / "index"
    embeddings, chunks = _get_index(str(index_dir))

    embedder = _get_embedder(settings.EMBEDDING_MODEL)
    query_vec = np.asarray(next(embedder.embed([query])), dtype=np.float32)
    norm = np.linalg.norm(query_vec)
    if norm > 0:
        query_vec = query_vec / norm

    canonical_crop = normalize_crop(crop)
    mask = np.ones(len(chunks), dtype=bool)
    if canonical_crop:
        mask = np.array([
            bool(chunk.get("crop_flags", {}).get(f"crop_{canonical_crop}", False))
            for chunk in chunks
        ], dtype=bool)

    candidates = np.flatnonzero(mask)
    if candidates.size == 0:
        mask = np.ones(len(chunks), dtype=bool)
        candidates = np.arange(len(chunks))

    scores = embeddings[candidates] @ query_vec
    ranked = candidates[np.argsort(-scores, kind="stable")[:k]]

    results: list[RetrievedChunk] = []
    candidate_positions = {int(candidate): position for position, candidate in enumerate(candidates)}
    for idx in ranked:
        score = round(float(scores[candidate_positions[int(idx)]]), 4)
        if score < min_score:
            continue
        chunk = chunks[int(idx)]
        page_value = chunk.get("page")
        results.append(RetrievedChunk(
            text=str(chunk.get("text", "")),
            score=score,
            source_title=str(chunk.get("source_title", "Unknown Source")),
            publisher=str(chunk.get("publisher", "Unknown Publisher")),
            publish_date=str(chunk.get("publish_date", "n.d.")),
            url=str(chunk.get("url", "")),
            page=int(page_value) if page_value else None,
            crops=str(chunk.get("crops", "")),
        ))

    return results
