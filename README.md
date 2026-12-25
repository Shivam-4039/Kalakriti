# Kalakriti

Kalakriti is an artisan market-linkage and smart-cataloging platform designed to help marginalized Indian artisans price and sell handmade crafts directly—cutting out exploitative middlemen. Artisans can upload a product photo and record (or type) a description in their own language to receive **live wholesale vs. retail fair-price comparisons** backed by a **labour-and-material cost floor safety net**, GI keyword context, studio photo enhancement, QR craft stories, ONDC publishing hooks, and B2B buyer inquiries.

---

## Project Structure

```text
Kalakriti/
├── Backend/                  # FastAPI API, async SQLAlchemy ORM, Alembic, AI/voice/pricing services
│   ├── alembic/              # Database migrations (initial PostgreSQL schema)
│   ├── app/
│   │   ├── models/           # SQLAlchemy models: Artisan, Product, Conversation, B2BInquiry
│   │   ├── routers/          # auth, b2b, image, ondc, pricing (+ /analyze-and-price), products, qr, voice
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── services/         # market_pricing, pricing, stt, tts, llm, image, craft, ondc, supabase
│   │   ├── utils/            # Audio/image normalization and logging helpers
│   │   ├── config.py         # Settings loaded from Backend/.env
│   │   ├── database.py       # Async SQLAlchemy engine & session factory
│   │   └── main.py           # FastAPI entrypoint, CORS, and static SPA serving (Frontend/dist)
│   ├── .env.example          # Environment variable template (never commit real secrets)
│   ├── docker-compose.yml    # Optional local PostgreSQL 16 + backend container setup
│   ├── test_market_pricing.py      # Unit/security tests for live pricing, STT/TTS, storage, CORS
│   └── test_pricing_integration.py # Integration tests for legacy saree reference endpoints
├── Frontend/                 # Expo / React Native mobile & web application (TypeScript)
│   ├── app/                  # Expo Router screens: language picker, auth, tabs, listing flow, /pricing
│   ├── components/           # Reusable buttons, audio player, voice/TTS helpers, product cards
│   ├── constants/            # Supported Indian languages & translations
│   ├── hooks/                # Network, TTS, and translation hooks
│   ├── services/             # Axios API client, image-to-search pricing, audio, camera, speech
│   ├── stores/               # Zustand stores (auth, language, listing, SQLite/localStorage offline queue)
│   └── app.json              # Expo config, iOS/Android permissions, and plugins
├── AI_Model/                 # Experimental offline saree reference artifacts & helper scripts
│   ├── pricing/              # Committed cleaned_dataset.csv & model_metadata.json (fallback reference)
│   ├── gi_mapping/           # GI registry extraction scripts
│   ├── trends/               # Festival calendar script
│   └── demo/                 # Standalone Streamlit preview for the legacy saree prototype
└── start_demo.ps1            # Exports Frontend/dist and starts FastAPI serving app + API together
```

---

## How It Works (Architecture)

### 1. Image-to-Search Live Pricing (`POST /api/v1/analyze-and-price`)
Replaces the earlier static, saree-only CSV estimator with a craft-agnostic live pricing pipeline:
1. **Vision AI Analysis:** Sends the validated product photo and optional text/voice description to Gemini (`gemini-2.5-flash`, via `GEMINI_API_KEY`), which returns strict JSON (`product_name`, `craft_style`, `material`, `search_query_wholesale`, `search_query_retail`).
2. **Live Market Price Search (No HTML Scraping):** Calls **Serper** (`SERPER_API_KEY`, Google Search/Shopping) with **Tavily** (`TAVILY_API_KEY`) as fallback to gather wholesale (IndiaMART / TradeIndia / ExportersIndia) and retail listings. Results are cached in memory for **24 hours** per normalized query to conserve API credits.
3. **Price Synthesis & Safety Floor:** Filters comparable results via the LLM, validates HTTPS/B2B links, runs keyword-based GI context matching (`craft_service.py`), computes the artisan's **labour + material minimum cost floor** (using the configured `₹300/hour` placeholder rate when `labour_hours` is provided), and ensures `recommended_fair_price_inr` is never below that floor.
4. **Graceful Fallback:** If provider keys are unset or upstream APIs fail, the endpoint returns a structured `fallback`/`partial` response naming the missing env var(s) alongside the local fallback estimate and cost floor.

> Note: Search results are cached up to 24 hours in process memory (cleared on server restart) and are market references, not guaranteed quotes. Legacy saree reference endpoints (`GET /api/v1/pricing/saree/options`, `POST /api/v1/pricing/saree/estimate`) remain available as a fallback baseline.

### 2. Speech-to-Text (STT) & Text-to-Speech (TTS)
- **TTS:** Uses on-device `expo-speech` first (`en-IN` / `hi-IN` and regional Indian locale matching with safe fallbacks). Stopping or cancelling speech does **not** trigger unwanted backend synthesis; genuine local errors fall back to `POST /api/v1/voice/synthesize` (Sarvam `bulbul:v1` primary, Edge TTS fallback).
- **STT:** Records `.m4a` (AAC) on iOS/Android and `audio/webm` on web via `expo-av`, uploading via multipart `FormData` to `POST /api/v1/voice/transcribe` (or `/voice/process`). The backend normalizes audio when `ffmpeg` is available, preserves original filename/MIME type otherwise, and calls **Sarvam `saaras:v1`** (primary) with **Groq Whisper `whisper-large-v3`** fallback across supported Indian languages (including `hi`, `bn`, `kn`, `ml`, `mr`, `or`, `pa`, `ta`, `te`, `gu`, `en`).
- **Explicit errors:** Removed silent dummy-WAV and fabricated-transcript fallbacks; unavailable providers return HTTP `503` with clear guidance.

### 3. Database & Storage
- **PostgreSQL (Supabase):** Accessed via async SQLAlchemy (`postgresql+asyncpg`, PgBouncer-compatible `statement_cache_size=0`) and Alembic migrations (`alembic/versions/2026_10_05_1903-7b6a6a257ca6_initial_schema.py`). Stores `artisans`, `products`, `conversations` (voice logs + JSONB `extracted_fields`), and `b2b_inquiries`.
- **Supabase Auth & Storage:** Phone OTP authentication, JWT verification, and binary uploads (studio-enhanced images, thumbnails, TTS readback audio) stored in `SUPABASE_STORAGE_BUCKET` (`kalakriti-media`).
- **Client Offline Queue:** Pending mutations are persisted in Expo SQLite (`kalakriti_offline.db`) on mobile and `localStorage` (`kalakriti_pending_requests`) on web. Auth tokens use `SecureStore` (mobile) / `sessionStorage` (web).
- **Read-only local artifacts:** `AI_Model/pricing/artifacts/model_metadata.json` and `AI_Model/pricing/data/cleaned_dataset.csv` back the fallback saree reference.

---

## Setup & Running Locally

### Prerequisites
- Python 3.11+ (with `Backend\venv` virtual environment)
- Node.js 18+ and npm
- PostgreSQL 16 (Supabase project or local Docker via `Backend/docker-compose.yml`)
- Optional: `ffmpeg` on `PATH` for server-side audio resampling

### 1. Backend Setup
```powershell
Set-Location Backend
copy .env.example .env   # Fill in your real values; never commit .env

# Create/activate venv if not already present:
# python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# Apply database migrations (requires a reachable PostgreSQL DATABASE_URL):
.\venv\Scripts\python.exe -m alembic upgrade head

# Start the FastAPI server:
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

*(Optional local Postgres without Supabase: `docker compose up -d db` inside `Backend/`.)*

### 2. Frontend Setup (Expo)
```powershell
Set-Location Frontend
npm install
npx expo start
```

### 3. Combined Single-URL Web Demo
To export the Expo web app into `Frontend/dist` and serve both UI and API from `http://localhost:8000`:
```powershell
.\start_demo.ps1 -SkipPipeline
```
Open `http://localhost:8000` (API docs at `http://localhost:8000/docs`, health check at `http://localhost:8000/health`, craft price search at `http://localhost:8000/pricing`).

---

## Environment Variables (`Backend/.env`)

Copy [Backend/.env.example](Backend/.env.example) to `Backend/.env` and configure the keys you need. Never commit real credentials or place backend keys in the Expo frontend.

| Variable | Required for | Notes |
| :--- | :--- | :--- |
| `ENVIRONMENT`, `DEBUG`, `API_V1_PREFIX` | App runtime | Use `ENVIRONMENT=production` and `DEBUG=false` in prod. |
| `DATABASE_URL` | PostgreSQL persistence | Must start with `postgresql+asyncpg://`. |
| `SUPABASE_URL` | Auth & Storage | Your Supabase project URL (`https://<ref>.supabase.co`). |
| `SUPABASE_SERVICE_ROLE_KEY` | Auth & Storage | Backend-only secret key (never expose to Frontend). |
| `SUPABASE_STORAGE_BUCKET` | Media & TTS audio | Defaults to `kalakriti-media` (used by both image and TTS routes). |
| `GEMINI_API_KEY` | Live image-to-search pricing | Vision analysis & comparable-listing filtering. |
| `SERPER_API_KEY` | Live market search (primary) | Google Search / Shopping API for India. |
| `TAVILY_API_KEY` | Live market search (fallback) | Used if `SERPER_API_KEY` is unset or returns empty/fails. |
| `MARKET_SEARCH_TIMEOUT_SECONDS` | Live pricing timeout | Optional; defaults to `20.0`. |
| `SARVAM_API_KEY` | Indian-language STT & TTS | Primary provider (`saaras:v1` / `bulbul:v1`). |
| `GROQ_API_KEYS` | Whisper STT fallback & LLM | Comma-separated key(s) rotated per request. |
| `CORS_ORIGINS` | Browser access | Comma-separated origins; wildcards/localhost forbidden in `production`. |
| `MAX_IMAGE_UPLOAD_BYTES` | Upload validation | Defaults to `3000000` (3 MB). |
| `MAX_AUDIO_UPLOAD_BYTES` | Upload validation | Defaults to `10000000` (10 MB). |
| `PRICING_MIN_INR`, `PRICING_MAX_INR` | Legacy fallback bounds | Defaults to `50`–`50000`. |
| `ONDC_MOCK_MODE` | ONDC publishing | Defaults to `true` (simulated publication). |

---

## Testing & Verification

```powershell
# Backend unit & integration tests (uses Backend\venv)
Set-Location Backend
.\venv\Scripts\python.exe -m unittest -v test_market_pricing test_pricing_integration

# Python syntax check
Set-Location ..
.\Backend\venv\Scripts\python.exe -m py_compile Backend\app\main.py Backend\app\routers\pricing.py Backend\app\routers\voice.py Backend\app\routers\image.py Backend\app\routers\b2b.py Backend\app\services\market_pricing_service.py Backend\app\services\stt_service.py Backend\app\services\tts_service.py Backend\app\services\supabase_service.py

# Frontend TypeScript & ESLint
Set-Location Frontend
npx tsc --noEmit
npx eslint app\pricing.tsx services\api.ts services\pricing.ts services\speech.ts services\audio.ts components\AudioPlayer.tsx stores\listingStore.ts

# Whitespace check
Set-Location ..
git diff --check
```

---

## Security & Validation Notes

- **Dev auth bypass gated:** `dev_bypass_token_` in `supabase_service.py` is accepted **only** when `DEBUG=true` **and** the phone number is in `DEV_BYPASS_PHONES`.
- **Tenant isolation:** `PUT`/`DELETE`/`GET` product and inquiry routes filter by `artisan_id`, and `POST /api/v1/voice/process` validates UUID format and scopes existing `conversation_id` lookups to the authenticated artisan.
- **Upload & URL validation:** Image endpoints enforce `MAX_IMAGE_UPLOAD_BYTES`, MIME/format/dimension checks (on `/analyze-and-price`), and safe HTTPS/B2B domain filtering on comparison links. Audio routes enforce `MAX_AUDIO_UPLOAD_BYTES`.
- **Explicit storage errors:** Failed Supabase Storage uploads return `None` (causing HTTP `502`) rather than fake placeholder URLs, and all image/audio routes share `SUPABASE_STORAGE_BUCKET`.
- **Parameterized queries:** All backend database operations use SQLAlchemy 2.0 ORM queries (no raw string SQL).
- **CORS:** Uses `settings.cors_origin_list` and automatically disables `allow_credentials` when `"*"` is present.
- **No frontend secrets:** Backend credentials, database URLs, and AI/search API keys stay strictly inside `Backend/.env`.

---

## Known Limitations

- The `/analyze-and-price` 24-hour search cache is in-memory and resets on server restart.
- `model.pkl` for the legacy `/api/v1/pricing/estimate` route is not committed; that path falls back to built-in category medians and the committed saree reference artifacts.
- `POST /api/v1/analyze-and-price` returns a fallback/cost-floor result until `GEMINI_API_KEY` and `SERPER_API_KEY` (or `TAVILY_API_KEY`) are configured.
- The festival calendar and GI keyword map are not verified certifications; possible GI matches are informational hints only.
