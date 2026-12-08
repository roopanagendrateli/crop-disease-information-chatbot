# Karnataka Crop Disease Information Chatbot

A sourced, safety-screened Retrieval-Augmented Generation (RAG) chatbot providing crop disease advisories for **Karnataka farmers** across **18 major Karnataka crops** and **all 31 districts** (text-only interface).

Built for the **5th Semester VTU AI Project** using 100% free-tier / open-source tooling: FastAPI, FastEmbed (`BAAI/bge-small-en-v1.5`), persistent ChromaDB, Groq Cloud (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `openai/gpt-oss-safeguard-20b`), Open-Meteo live weather & geocoding APIs, Next.js (App Router), TypeScript, and Tailwind CSS.

---

## System Architecture

```mermaid
flowchart TD
    U["Farmer / User (Next.js Mobile-First UI)"] -->|"Selects District, Crop, Growth Stage + Symptom Text"| API["FastAPI Backend (/api/chat, slowapi rate limit)"]
    API --> L1["Layer 1 Safety: Deterministic Emergency Rules (En + Kannada)"]
    L1 -->|"Emergency Match (Poisoning / Fainting / Snakebite)"| EM["Static Red Alert Card (112, Poison Helpline, Kisan Call Centre)"]
    L1 -->|"No Emergency"| L2["Layer 2 Safety: Groq Safeguard (openai/gpt-oss-safeguard-20b) + Off-Topic Guard"]
    L2 -->|"Unsafe / Prompt Injection"| REF["Polite Safety Refusal"]
    L2 -->|"Non-Agricultural"| OOT["Polite Agricultural Redirect"]
    L2 -->|"Safe Agri Query"| RAG["Own RAG: FastEmbed (bge-small-en-v1.5) + ChromaDB"]
    RAG -->|"Best Score < SIMILARITY_THRESHOLD"| NS["No-Source Gate -> Local KVK & Kisan Call Centre"]
    RAG -->|"Relevant Chunks Found"| LLM["Groq LLM (openai/gpt-oss-120b) + Tool Calling (max 3 loops)"]
    LLM <-->|"geocode_location / get_weather_forecast / get_spray_window / get_disease_risk_hint"| OM["Open-Meteo Weather & Geocoding APIs"]
    LLM -->|"Pydantic Validation (1 retry on failure)"| CARD["Structured Advisory Card (Issues, Cultural/Bio/Chemical Tabs, Weather, Sources, Safety Notice)"]
```

---

## Pipeline-to-Syllabus Mapping

| Step | Project Component | OpenAI Ecosystem Equivalent | Implementation Location |
| :--- | :--- | :--- | :--- |
| **1. UI** | Next.js Chat Interface (App Router, TypeScript, Tailwind) | ChatGPT / Custom Web UI | `frontend/src/app/page.tsx`, `frontend/src/components/AdvisoryCard.tsx` |
| **2. Query Interpretation** | Groq LLM (`openai/gpt-oss-120b` + `openai/gpt-oss-20b` JSON repair) | OpenAI Responses API (`gpt-4o` / Structured Outputs) | `backend/app/main.py` (`_run_groq_advisory`) |
| **3. Guidance Retrieval** | Own RAG with FastEmbed (`BAAI/bge-small-en-v1.5`) + ChromaDB | OpenAI File Search (Vector Store) | `scripts/ingest.py`, `backend/app/rag/retriever.py` |
| **4. Live Data** | Groq Function Calling to Open-Meteo + Karnataka 31-District Map | OpenAI Function Calling / Tools | `backend/app/tools/weather.py`, `backend/app/tools/districts.py` |
| **5. Safety Screening** | Layer 1 Emergency Regex + Layer 2 Groq Safeguard (`openai/gpt-oss-safeguard-20b`) | OpenAI Moderation API + Guardrails | `backend/app/safety/guard.py` |

> **Model Update Note:** GroqCloud decommissioned `meta-llama/llama-guard-4-12b` (March 2026), `llama-3.3-70b-versatile` (August 2026), and `llama-3.1-8b-instant`. This project uses Groq's current production equivalents: `openai/gpt-oss-120b` (main reasoning/tools), `openai/gpt-oss-20b` (fast JSON repair), and `openai/gpt-oss-safeguard-20b` (policy-based safety & off-topic moderation).

---

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, /health, /api/meta, /api/chat, slowapi rate limiting
│   │   ├── config.py            # pydantic-settings config loader
│   │   ├── schemas.py           # Request/Response Pydantic models
│   │   ├── rag/
│   │   │   └── retriever.py     # FastEmbed + ChromaDB crop-filtered retriever & threshold gate
│   │   ├── safety/
│   │   │   └── guard.py         # Layer 1 emergency rules + Layer 2 Groq Safeguard + off-topic guard
│   │   └── tools/
│   │       ├── districts.py     # Local dictionary of all 31 Karnataka districts + KVK mapping
│   │       └── weather.py       # Open-Meteo geocoding, 3-day forecast, 48h spray window, fungal risk
│   └── requirements.txt
├── frontend/                    # Next.js App Router (TypeScript + Tailwind CSS)
├── data/
│   ├── docs/                    # 79 fetched official PDFs & extracted .txt pages + sources.json
│   └── chroma/                  # Prebuilt persistent ChromaDB vector index (committed for Render)
├── scripts/
│   ├── fetch_data.py            # Reproducible source downloader + coverage report
│   ├── ingest.py                # Text cleaner, 800-char chunker, FastEmbed -> ChromaDB indexer
│   ├── test_retrieval.py        # 10+ query threshold tuning & retrieval evaluator
│   └── test_chat.py             # 12 end-to-end /api/chat test cases
├── MANUAL_DOWNLOAD.md           # Blocked/legacy-font sources documented transparently
├── render.yaml                  # Render Web Service deployment blueprint
├── .env.example                 # Blank environment template
└── .gitignore
```

---

## Sensible Defaults & Design Choices

- **Canonical Crop Keys:** 18 Karnataka crops supported (`ragi`, `rice`, `maize`, `jowar`, `tur`, `groundnut`, `sugarcane`, `cotton`, `tomato`, `chilli`, `arecanut`, `coconut`, `banana`, `grapes`, `pomegranate`, `mango`, `potato`, `onion`), with alias normalization (`paddy -> rice`, `redgram/pigeonpea -> tur`, `sorghum -> jowar`, `finger millet -> ragi`).
- **Default Selectors:** `Bengaluru Urban`, `ragi`, `vegetative` growth stage.
- **Prebuilt Vector Index:** `data/chroma/` (3,792 chunks across 79 documents, ~29.1 MB) is prebuilt offline via `scripts/ingest.py` and committed to Git so Render's free tier (512 MB RAM) never runs heavy document ingestion at startup.
- **Retrieval & Caching:** `SIMILARITY_THRESHOLD=0.64` filters out non-agricultural / out-of-domain queries before LLM generation, and Open-Meteo weather/spray-window responses are cached in memory for 10 minutes per district.
- **Kannada Font Handling:** Official UAS Bangalore / UAS Dharwad / UHS Bagalkot POP PDFs use legacy non-Unicode Kannada ASCII fonts (`Nudi`/`Baraha` glyph encodings) that extract as garbled Latin characters; they are transparently logged in `MANUAL_DOWNLOAD.md` instead of polluting the English vector store, while English ICAR-IIMR, PPQS, CIB&RC, and TNAU sources provide clean coverage across all 18 crops.

---

## Data Sources (79 Ingested Documents, 18 Crops)

| Source Category | Publisher | Publish Date | Crops Covered | URL |
| :--- | :--- | :--- | :--- | :--- |
| **AESA-Based IPM Packages (17 PDFs)** | Directorate of Plant Protection, Quarantine & Storage (PPQS), Govt. of India | 2014 | Rice, Jowar, Maize, Tur, Groundnut, Sugarcane, Cotton, Tomato, Chilli, Arecanut, Coconut, Banana, Grapes, Pomegranate, Mango, Potato, Onion | [PPQS IPM Packages](https://ppqs.gov.in/node/88065?language_content_entity=en) |
| **Major Uses of Pesticides: Fungicides & Bio-Fungicides (2 PDFs)** | Central Insecticides Board & Registration Committee (CIB&RC), PPQS | 2026-09-30 | All 18 crops | [CIB&RC Major Uses](https://ppqs.gov.in/divisions/cib-rc/major-uses-of-pesticides) |
| **Finger Millet & Kharif Sorghum POPs (3 PDFs)** | ICAR - Indian Institute of Millets Research (IIMR) | n.d. | Ragi (Finger Millet), Jowar (Sorghum) | [ICAR-IIMR Technologies](https://www.millets.res.in/technologies.php) |
| **Crop Disease Factsheets (57 HTML -> TXT)** | Tamil Nadu Agricultural University (TNAU) Agritech Portal | n.d. | All 18 crops (2–5 major diseases per crop: Blast, Sheath Blight, Koleroga, Anabe Roga, Early/Late Blight, Bacterial Blight, Downy/Powdery Mildew, Wilt, Smut, Purple Blotch, etc.) | [TNAU Crop Protection](https://agritech.tnau.ac.in/crop_protection/crop_prot_crop_diseases.html) |

*(Full per-file URLs, access dates, and crop mappings are stored in `data/docs/sources.json`.)*

---

## Safety Design

Every request to `POST /api/chat` passes through two safety layers **before** retrieval or advisory generation:

1. **Layer 1 — Deterministic Emergency Rules (`check_layer1_emergency`)**
   - Regex/keyword rules in English and common Kannada words/transliterations (`visha`, `keetanashaka`, `talesuttu`, `vaanti`, `havu kadid`, `aatmahatye`, `ವಿಷ`, `ವಾಂತಿ`, `ಹಾವು ಕಡಿತ`, etc.) covering pesticide poisoning/ingestion, fainting/vomiting after spraying, self-harm, snake bite, fire, and medical emergencies.
   - Immediately bypasses all LLMs and returns static emergency instructions (`112`, Poison Helpline `1800-116-117`, Kisan Call Centre `1800-180-1551`, first-aid guidance), rendered as a red alert card in the UI.
2. **Layer 2 — Policy-Based Guardrail (`openai/gpt-oss-safeguard-20b`) + Prompt-Injection Check**
   - Screens for unsafe chemical misuse, harmful requests, and prompt-injection/jailbreak attempts (`status: "refused"`), and redirects non-agricultural queries (`status: "off_topic"`).
   - Fails **open** on Layer 2 if Groq is unreachable so farmers are not blocked during API outages, while Layer 1 remains strictly enforced.
3. **No-Source Grounding Gate & Mandatory Notice**
   - If the best retrieved ChromaDB similarity score is below `SIMILARITY_THRESHOLD`, the LLM is **not** called and the user is directed to their local KVK and Kisan Call Centre (`1800-180-1551`).
   - Every normal advisory includes: *"Confirm with your local KVK / agriculture officer before applying any chemical. Wear protective gear."*

---

## Limitations

1. **Text-Only Input:** No image upload or vision-based leaf diagnosis; farmers must describe symptoms in text.
2. **Language:** Knowledge base and responses are in English (with Kannada transliteration/keyword support in emergency Layer 1).
3. **Regional Scope:** Designed specifically for Karnataka's 31 districts; Open-Meteo geocoding is restricted to `Karnataka, India`.
4. **Weather Risk vs. Diagnosis:** `get_disease_risk_hint` is a rule-based weather risk indicator, explicitly labelled *"weather-based risk indicator, not a diagnosis"*.
5. **Free-Tier Cold Starts & Rate Limits:** Render free tier sleeps after inactivity (~30–50s first wake-up), and Groq free-tier APIs enforce RPM/TPM rate limits (handled gracefully with HTTP 429 messages).

---

## Local Development & Verification

### 1. Backend Setup
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r backend\requirements.txt
# Ensure .env exists (copy .env.example to .env and fill GROQ_API_KEY)
```

Run data collection & ingestion (optional — `data/docs/` and `data/chroma/` are already built):
```powershell
python scripts\fetch_data.py
python scripts\ingest.py
python scripts\test_retrieval.py
```

Start FastAPI server:
```powershell
uvicorn app.main:app --app-dir backend --reload --port 8000
```

Run the 12-case end-to-end test suite:
```powershell
python scripts\test_chat.py
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
# Create frontend/.env.local with: NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```
Open http://localhost:3000.

---

## Deployment Guide (GitHub -> Render -> Vercel)

### Step 1: Push to GitHub
1. Verify `.env` and `.env.local` are ignored by `.gitignore` (`git status` must NOT show `.env`).
2. Commit `backend/`, `frontend/`, `data/docs/`, `data/chroma/`, `scripts/`, `render.yaml`, `README.md`, and `.env.example`, then push to GitHub.

### Step 2: Deploy Backend on Render
1. Go to [Render Dashboard](https://dashboard.render.com) -> **New +** -> **Blueprint** (or **Web Service**).
2. Connect your GitHub repository (auto-detects `render.yaml`, `rootDir: backend`, `buildCommand: pip install -r requirements.txt`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /health`).
3. Set the secret/deploy environment variables in Render:
   - `GROQ_API_KEY` = your Groq API key
   - `ALLOWED_ORIGINS` = `https://your-vercel-app.vercel.app` (update after Step 3)
   - `FRONTEND_URL` = `https://your-vercel-app.vercel.app`
4. Wait for deploy and test `https://your-render-service.onrender.com/health`.
   > **Note:** Render's free tier spins down after 15 minutes of inactivity. The first request after sleep takes ~30–60 seconds to cold-start.

### Step 3: Deploy Frontend on Vercel
1. Go to [Vercel Dashboard](https://vercel.com) -> **Add New Project** -> Import your GitHub repo.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variable:
   - `NEXT_PUBLIC_API_URL` = `https://your-render-service.onrender.com`
4. Deploy, copy your `.vercel.app` URL, and paste it into `ALLOWED_ORIGINS` and `FRONTEND_URL` on Render (redeploy Render backend).

---

## 10 Likely Viva Questions & Short Answers

1. **Why use RAG instead of asking the LLM directly?**
   Standard LLMs can hallucinate pesticide names or dosages. RAG grounds every answer in retrieved official ICAR/PPQS/TNAU chunks and blocks generation completely if no chunk meets `SIMILARITY_THRESHOLD`.
2. **Why `BAAI/bge-small-en-v1.5` with `fastembed` instead of OpenAI embeddings or PyTorch?**
   `fastembed` runs quantized ONNX models on CPU without needing PyTorch (~1.5 GB), keeping Render free-tier memory low while giving strong 384-dimensional cosine embeddings.
3. **Why prebuild and commit `data/chroma` to Git?**
   Embedding thousands of PDF chunks at server startup would exceed Render free tier's 512 MB RAM and boot timeout. Prebuilding offline makes server startup instant and lightweight.
4. **How do you prevent cross-crop contamination during retrieval?**
   During ingestion (`scripts/ingest.py`), each chunk gets boolean crop metadata flags (`crop_ragi=True`, etc.), and `retriever.py` filters ChromaDB queries by the user's selected crop (with alias normalization like `paddy -> rice`).
5. **What happens when the knowledge base has no relevant document?**
   If the highest cosine similarity score is below `SIMILARITY_THRESHOLD`, `retrieve()` returns `[]`, the LLM is skipped completely, and the API returns `status="no_source"` directing the farmer to their local KVK and Kisan Call Centre (`1800-180-1551`).
6. **How does live weather integration work without hardcoding weather logic into every prompt?**
   Using Groq function calling (`TOOL_DEFINITIONS`), the LLM autonomously invokes `geocode_location`, `get_weather_forecast`, `get_spray_window`, and `get_disease_risk_hint` (max 3 tool iterations) whenever weather context is needed.
7. **What rules determine a safe spray window in `get_spray_window`?**
   It checks 48 hours of Open-Meteo hourly forecasts (06:00–18:00 daytime slots) and rejects any hour where rain probability > 50%, wind speed > 15 km/h, or rain (> 0.2 mm / > 50% prob) is expected within the next 6 hours.
8. **Why have two separate safety layers?**
   Layer 1 uses zero-latency deterministic regex/keywords (English + Kannada transliterations) so pesticide poisoning or medical emergencies never depend on an external LLM call. Layer 2 (`openai/gpt-oss-safeguard-20b`) handles nuanced unsafe requests, prompt injections, and off-topic queries, failing open if the API is unreachable.
9. **How do you guarantee structured UI output from the LLM?**
   The system prompt enforces a strict JSON schema validated via Pydantic (`LLMAdvisoryOutput`). If validation fails, the backend runs one repair call using `GROQ_FAST_MODEL` (`openai/gpt-oss-20b`), and if that still fails, falls back gracefully to `plain_text`.
10. **What does the Open-Meteo `get_disease_risk_hint` tool return?**
    It applies weather thresholds (humidity, temperature, rainfall) to compute a `low`/`moderate`/`high` fungal pressure hint, explicitly labelled *"weather-based risk indicator, not a diagnosis"* so it is never confused with lab confirmation.
