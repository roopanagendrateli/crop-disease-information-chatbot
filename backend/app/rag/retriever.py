"""
Pipeline Step 3: Guidance Retrieval (Own RAG with fastembed + ChromaDB).

Equivalent of OpenAI File Search.
- Uses BAAI/bge-small-en-v1.5 via fastembed (local ONNX, low memory)
- Queries persistent ChromaDB collection (cosine similarity = 1 - distance)
- Supports crop-filtered retrieval with canonical crop alias normalization
- Returns empty list if the best similarity score falls below SIMILARITY_THRESHOLD
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import chromadb
from fastembed import TextEmbedding

from app.config import get_settings

COLLECTION_NAME = "karnataka_crop_diseases"

CROP_ALIASES: dict[str, str] = {
    "paddy": "rice",
    "rice/paddy": "rice",
    "finger millet": "ragi",
    "fingermillet": "ragi",
    "sorghum": "jowar",
    "redgram": "tur",
    "red gram": "tur",
    "pigeonpea": "tur",
    "pigeon pea": "tur",
    "tur/redgram": "tur",
    "toor": "tur",
    "peanut": "groundnut",
    "grape": "grapes",
    "chillies": "chilli",
    "chili": "chilli",
    "areca": "arecanut",
    "areca nut": "arecanut",
}


def normalize_crop(crop: str | None) -> str | None:
    """Map crop synonyms (paddy -> rice, redgram -> tur, etc.) to canonical keys."""
    if not crop:
        return None
    cleaned = crop.strip().lower()
    if not cleaned or cleaned in {"all", "any", "none"}:
        return None
    return CROP_ALIASES.get(cleaned, cleaned)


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


@lru_cache
def _get_embedder(model_name: str) -> TextEmbedding:
    return TextEmbedding(model_name=model_name)


@lru_cache
def _get_collection(db_path: str) -> chromadb.Collection:
    client = chromadb.PersistentClient(path=db_path)
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def retrieve(
    query: str,
    crop: str | None = None,
    top_k: int | None = None,
    threshold: float | None = None,
) -> list[RetrievedChunk]:
    """
    Embed the query with fastembed and retrieve top_k chunks from ChromaDB.
    If the highest similarity score is below SIMILARITY_THRESHOLD, return [].
    """
    settings = get_settings()
    k = top_k or settings.TOP_K
    min_score = settings.SIMILARITY_THRESHOLD if threshold is None else threshold

    collection = _get_collection(str(settings.vector_db_dir))
    if collection.count() == 0:
        return []

    embedder = _get_embedder(settings.EMBEDDING_MODEL)
    query_vec = next(embedder.embed([query])).tolist()

    canonical_crop = normalize_crop(crop)
    where_filter: dict[str, Any] | None = (
        {f"crop_{canonical_crop}": True} if canonical_crop else None
    )

    try:
        results = collection.query(
            query_embeddings=[query_vec],
            n_results=k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
    except Exception:
        # Fallback if filter matches zero documents in collection
        results = collection.query(
            query_embeddings=[query_vec],
            n_results=k,
            include=["documents", "metadatas", "distances"],
        )

    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    dists = (results.get("distances") or [[]])[0]

    if not docs:
        return []

    chunks: list[RetrievedChunk] = []
    for doc, meta, dist in zip(docs, metas, dists):
        score = round(1.0 - float(dist), 4)
        page_val = meta.get("page", 0)
        chunks.append(
            RetrievedChunk(
                text=doc,
                score=score,
                source_title=str(meta.get("source_title", "Unknown Source")),
                publisher=str(meta.get("publisher", "Unknown Publisher")),
                publish_date=str(meta.get("publish_date", "n.d.")),
                url=str(meta.get("url", "")),
                page=int(page_val) if page_val and int(page_val) > 0 else None,
                crops=str(meta.get("crops", "")),
            )
        )

    # Gate on best score: if best chunk is below SIMILARITY_THRESHOLD, return empty
    if not chunks or chunks[0].score < min_score:
        return []

    # Keep chunks reasonably close to threshold (allow slightly lower secondary context if best passed)
    return [c for c in chunks if c.score >= (min_score - 0.05)]
