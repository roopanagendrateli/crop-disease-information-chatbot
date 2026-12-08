"""
Part 1: Document Ingestion & Embedding Pipeline.

Reads sources listed in data/docs/sources.json (.pdf via pypdf, .txt, .html via
BeautifulSoup), cleans text, splits into ~800-char chunks with 150-char overlap
(preserving PDF page numbers), skips chunks under 50 chars, embeds with fastembed
(BAAI/bge-small-en-v1.5), and persists into ChromaDB at VECTOR_DB_PATH.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import chromadb
from bs4 import BeautifulSoup
from fastembed import TextEmbedding
from pypdf import PdfReader

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.config import get_settings  # noqa: E402
from app.rag.retriever import COLLECTION_NAME  # noqa: E402

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
MIN_CHUNK_LEN = 50
BATCH_SIZE = 128


def clean_text(text: str) -> str:
    """Normalize whitespace and strip non-printable control characters."""
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into overlapping character chunks (~800 chars, 150 overlap)."""
    cleaned = clean_text(text)
    if len(cleaned) < MIN_CHUNK_LEN:
        return []

    chunks: list[str] = []
    start = 0
    length = len(cleaned)

    while start < length:
        end = min(start + chunk_size, length)
        # Prefer breaking at a newline or space near the end
        if end < length:
            split_at = max(
                cleaned.rfind("\n", start + chunk_size // 2, end),
                cleaned.rfind(". ", start + chunk_size // 2, end),
                cleaned.rfind(" ", start + chunk_size // 2, end),
            )
            if split_at > start:
                end = split_at + 1

        piece = cleaned[start:end].strip()
        if len(piece) >= MIN_CHUNK_LEN:
            chunks.append(piece)

        if end >= length:
            break
        start = max(end - overlap, start + 1)

    return chunks


def extract_document_segments(file_path: Path) -> list[tuple[int, str]]:
    """Return list of (page_number, text) segments. page_number=0 for non-PDF files."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        segments: list[tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            try:
                txt = page.extract_text() or ""
            except Exception:
                txt = ""
            if len(clean_text(txt)) >= MIN_CHUNK_LEN:
                segments.append((idx, txt))
        return segments

    if suffix in {".html", ".htm"}:
        raw_html = file_path.read_text(encoding="utf-8", errors="ignore")
        soup = BeautifulSoup(raw_html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return [(0, soup.get_text("\n"))]

    if suffix == ".txt":
        return [(0, file_path.read_text(encoding="utf-8", errors="ignore"))]

    return []


def main() -> None:
    settings = get_settings()
    docs_dir = settings.docs_dir
    db_dir = settings.vector_db_dir
    sources_path = docs_dir / "sources.json"

    if not sources_path.exists():
        raise FileNotFoundError(f"sources.json not found at {sources_path}. Run scripts/fetch_data.py first.")

    sources: list[dict[str, Any]] = json.loads(sources_path.read_text(encoding="utf-8"))

    # Rebuild ChromaDB cleanly so re-ingestion stays idempotent and compact
    if db_dir.exists():
        shutil.rmtree(db_dir)
    db_dir.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(path=str(db_dir))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )
    embedder = TextEmbedding(model_name=settings.EMBEDDING_MODEL)

    all_ids: list[str] = []
    all_texts: list[str] = []
    all_metas: list[dict[str, Any]] = []
    chunks_per_crop: dict[str, int] = {}
    doc_count = 0

    for entry in sources:
        file_path = docs_dir / entry["file"]
        if not file_path.exists():
            print(f"SKIP missing file: {file_path.name}")
            continue

        segments = extract_document_segments(file_path)
        doc_chunks = 0
        crops: list[str] = entry.get("crops", [])
        crop_flags = {f"crop_{c}": True for c in crops}

        for page_num, seg_text in segments:
            pieces = chunk_text(seg_text)
            for chunk_idx, piece in enumerate(pieces):
                chunk_id = f"{file_path.stem}__p{page_num}_c{chunk_idx}"
                meta: dict[str, Any] = {
                    "source_title": entry["title"],
                    "publisher": entry["publisher"],
                    "publish_date": entry.get("publish_date", "n.d."),
                    "url": entry["url"],
                    "page": page_num,
                    "crops": ", ".join(crops),
                    **crop_flags,
                }
                all_ids.append(chunk_id)
                all_texts.append(piece)
                all_metas.append(meta)
                doc_chunks += 1
                for c in crops:
                    chunks_per_crop[c] = chunks_per_crop.get(c, 0) + 1

        if doc_chunks > 0:
            doc_count += 1
        print(f"Parsed {file_path.name:42s} -> {doc_chunks:4d} chunks")

    print(f"\nEmbedding {len(all_texts)} chunks with {settings.EMBEDDING_MODEL}...")
    for start in range(0, len(all_texts), BATCH_SIZE):
        end = min(start + BATCH_SIZE, len(all_texts))
        batch_texts = all_texts[start:end]
        embeddings = [vec.tolist() for vec in embedder.embed(batch_texts)]
        collection.add(
            ids=all_ids[start:end],
            documents=batch_texts,
            metadatas=all_metas[start:end],
            embeddings=embeddings,
        )
        print(f"  Indexed {end}/{len(all_texts)} chunks")

    print("\n=== INGESTION SUMMARY ===")
    print(f"Documents indexed : {doc_count}")
    print(f"Total chunks      : {collection.count()}")
    print(f"Vector DB path    : {db_dir}")
    print("Chunks per crop:")
    for crop in sorted(chunks_per_crop):
        print(f"  {crop:14s}: {chunks_per_crop[crop]:5d} chunks")


if __name__ == "__main__":
    main()
