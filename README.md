# KrishiMitra - Karnataka Crop Disease Advisor

KrishiMitra is a mobile-first Karnataka crop health chatbot built with Next.js, FastAPI, FastEmbed, a NumPy retrieval index, Groq, and Open-Meteo.

## Architecture

```mermaid
flowchart LR
  U[Browser] --> P[/public static Next.js export/]
  U -->|/api/chat /api/chat/stream /health| F[/api/index.py FastAPI ASGI/]
  F --> S[Safety regex]
  F --> R[NumPy cosine retrieval]
  F --> W[Open-Meteo weather cache]
  F --> G[Groq structured response]
  R --> I[data/index embeddings.npy + chunks.json]
  F --> C[data/docs/sources.json]
```

One Vercel project serves static frontend assets from `public` and FastAPI serverless routes from `api/index.py`. Frontend API calls use relative `/api/...` URLs. Local Next.js uses `http://localhost:8000` fallback.

## Windows setup

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
pip install -r scripts\requirements.txt
```

Start backend:

```powershell
Remove-Item Env:GROQ_BASE_URL -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Start frontend development:

```powershell
cd frontend
npm ci
npm run dev
```

Build Vercel static assets:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_frontend.ps1
```

## Offline ingestion

```powershell
.\.venv\Scripts\python.exe scripts\ingest.py
.\.venv\Scripts\python.exe scripts\export_index.py
.\.venv\Scripts\python.exe scripts\test_retrieval.py
```

`ingest.py` rebuilds the offline Chroma index. `export_index.py` converts it to the serverless NumPy runtime index.

## Tests

```powershell
.\.venv\Scripts\python.exe scripts\test_retrieval.py
.\.venv\Scripts\python.exe scripts\test_chat.py --live http://127.0.0.1:8000
```

Verified live chat suite: 14/14 passed. Retrieval suite: 10/10 valid and 2/2 OOD checks passed.

## Vercel deployment

1. Push the repository to GitHub. Do not push `.env` or credentials.
2. In Vercel, select **Add New Project** and import the repository.
3. Leave framework preset unset or null; this repository uses `vercel.json`.
4. Set required environment variables in Vercel Project Settings.
5. Deploy. Static assets come from `public`; API and `health` routes go to `api/index.py`.

Required environment names: `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_FAST_MODEL`, `GROQ_SAFETY_MODEL`, `GROQ_BASE_URL`, `EMBEDDING_MODEL`, `TOP_K`, `SIMILARITY_THRESHOLD`, `WEATHER_API_BASE`, `GEOCODING_API_BASE`, `KISAN_CALL_CENTRE`, `EMERGENCY_NUMBER`, `POISON_HELPLINE`, `DEFAULT_STATE`, `RATE_LIMIT_PER_MIN`.

## Viva notes

1. **Why NumPy retrieval?** It removes ChromaDB and SQLite runtime dependencies from the serverless bundle.
2. **Why commit a prebuilt index?** It avoids re-embedding 3792 chunks during cold starts.
3. **Why FastEmbed?** It provides CPU-compatible quantized ONNX embeddings under the free-tier memory limit.
4. **Why cosine similarity?** Exported embeddings are L2-normalized, so dot products equal cosine similarity.
5. **Why no tools with JSON?** Groq/gpt-oss can fail when tool definitions and response-format JSON are combined.
6. **Why direct weather tools?** Python fetches and caches weather; the LLM only receives resolved context.
7. **Why two safety layers?** Emergency regex provides immediate deterministic escalation and bypasses the LLM.
8. **Why JSON schema recovery?** It preserves structured UI fields even when provider output needs a fallback parse.
9. **Why SSE plus fallback?** SSE exposes progress/context early; regular POST remains resilient on unsupported streaming.
10. **Why a 512 MB target?** Vercel/serverless memory and bundle limits favor lazy model loading and no offline ingestion packages.

## Verified timings

- Normal chat: 2.5s, 2.7s, 2.6s across live suite samples.
- Emergency chat: 0.0s.
- Initial live tomato request: 3.147s.
- Cold-start measurement requires serverless deployment and is not fabricated locally.

## Limitations

- Text-only symptoms, no field image diagnosis.
- Groq availability, weather API availability, and serverless cold starts affect latency.
- The knowledge base is grounded in the committed official sources and may not cover every crop condition.
- Vercel filesystem writes are prohibited at runtime; only committed read-only assets are used.

thank you
