from pathlib import Path
import os

from fastembed import TextEmbedding


ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "models_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("FASTEMBED_CACHE_PATH", str(CACHE_DIR))

model = TextEmbedding(
    model_name="BAAI/bge-small-en-v1.5",
    cache_dir=str(CACHE_DIR),
)
next(model.embed(["warm up crop disease embedding model"]))
print(f"FastEmbed model ready at {CACHE_DIR}")
