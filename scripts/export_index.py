from __future__ import annotations

import json
import sys
from pathlib import Path

import chromadb
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

COLLECTION_NAME = "karnataka_crop_diseases"


def main() -> None:
    chroma_path = ROOT / "data" / "chroma"
    output_dir = ROOT / "data" / "index"
    output_dir.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_collection(COLLECTION_NAME)
    result = collection.get(include=["documents", "metadatas", "embeddings"])

    documents = list(result.get("documents") or [])
    metadatas = list(result.get("metadatas") or [])
    raw_embeddings = result.get("embeddings")
    embeddings = np.asarray([] if raw_embeddings is None else raw_embeddings, dtype=np.float32)
    if embeddings.ndim != 2 or embeddings.shape[0] != len(documents):
        raise RuntimeError("Chroma export returned mismatched documents and embeddings")

    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    embeddings = np.divide(embeddings, np.maximum(norms, 1e-12), dtype=np.float32)

    chunks = []
    for document, meta in zip(documents, metadatas):
        crops = str(meta.get("crops", ""))
        page_value = meta.get("page", 0)
        chunks.append({
            "text": document,
            "source_title": str(meta.get("source_title", "Unknown Source")),
            "publisher": str(meta.get("publisher", "Unknown Publisher")),
            "publish_date": str(meta.get("publish_date", "n.d.")),
            "url": str(meta.get("url", "")),
            "page": int(page_value) if page_value and int(page_value) > 0 else None,
            "crops": crops,
            "crop_flags": {key: bool(value) for key, value in meta.items() if key.startswith("crop_")},
        })

    np.save(output_dir / "embeddings.npy", embeddings.astype(np.float32, copy=False))
    (output_dir / "chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Exported {len(chunks)} chunks: embeddings={embeddings.shape}, dtype={embeddings.dtype}")


if __name__ == "__main__":
    main()
