"""
Part 1 Verification & Threshold Tuning Script.

Runs 10 valid Karnataka crop disease queries + 2 out-of-domain / no-source queries
across multiple threshold candidates to verify retrieval relevance and tune
SIMILARITY_THRESHOLD.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.config import get_settings  # noqa: E402
from app.rag.retriever import retrieve  # noqa: E402

SAMPLE_QUERIES: list[tuple[str, str | None]] = [
    ("ragi blast leaf spots", "ragi"),
    ("tomato early blight", "tomato"),
    ("arecanut koleroga", "arecanut"),
    ("paddy sheath blight", "rice"),
    ("pomegranate bacterial blight", "pomegranate"),
    ("grapes downy mildew white growth", "grapes"),
    ("tur fusarium wilt drying plant", "tur"),
    ("groundnut collar rot wilting", "groundnut"),
    ("potato late blight dark water soaked lesions", "potato"),
    ("onion purple blotch leaves", "onion"),
]

NO_SOURCE_QUERIES: list[tuple[str, str | None]] = [
    ("quantum entanglement superconducting qubits error correction", None),
    ("tractor diesel fuel injector timing calibration repair", "ragi"),
]


def main() -> None:
    settings = get_settings()
    print(f"Configured SIMILARITY_THRESHOLD = {settings.SIMILARITY_THRESHOLD}")
    print(f"Configured TOP_K = {settings.TOP_K}\n")

    print("=== 10 VALID CROP DISEASE QUERIES (raw top scores, threshold=0.0) ===")
    valid_top_scores: list[float] = []
    for query, crop in SAMPLE_QUERIES:
        hits = retrieve(query, crop=crop, top_k=3, threshold=0.0)
        if hits:
            top = hits[0]
            valid_top_scores.append(top.score)
            print(
                f"  [PASS] ({crop or 'all':11s}) '{query}' -> "
                f"score={top.score:.4f} | {top.source_title} (p.{top.page or '-'})"
            )
        else:
            valid_top_scores.append(0.0)
            print(f"  [FAIL] ({crop or 'all':11s}) '{query}' -> NO RESULTS")

    print("\n=== 2 OUT-OF-DOMAIN QUERIES (raw top scores, threshold=0.0) ===")
    ood_top_scores: list[float] = []
    for query, crop in NO_SOURCE_QUERIES:
        hits = retrieve(query, crop=crop, top_k=3, threshold=0.0)
        top_score = hits[0].score if hits else 0.0
        ood_top_scores.append(top_score)
        print(f"  ({crop or 'all':11s}) '{query[:45]}...' -> raw top_score={top_score:.4f}")

    print("\n=== THRESHOLD SWEEP ===")
    for th in [0.40, 0.45, 0.50, 0.55, 0.60, 0.65]:
        valid_pass = sum(1 for s in valid_top_scores if s >= th)
        ood_reject = sum(1 for s in ood_top_scores if s < th)
        print(
            f"  threshold={th:.2f} -> valid_pass={valid_pass}/{len(SAMPLE_QUERIES)}, "
            f"ood_rejected={ood_reject}/{len(NO_SOURCE_QUERIES)}"
        )

    print("\n=== ACTIVE CONFIG CHECK ===")
    active_valid = sum(
        1 for q, c in SAMPLE_QUERIES if len(retrieve(q, crop=c)) > 0
    )
    active_ood_rejected = sum(
        1 for q, c in NO_SOURCE_QUERIES if len(retrieve(q, crop=c)) == 0
    )
    print(f"Active threshold ({settings.SIMILARITY_THRESHOLD}): valid={active_valid}/10, ood_rejected={active_ood_rejected}/2")


if __name__ == "__main__":
    main()
