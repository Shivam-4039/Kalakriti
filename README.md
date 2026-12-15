# Kalakriti

Kalakriti is an AI-driven market linkage and smart cataloging platform designed to empower traditional Indian artisans. The platform simplifies product onboarding by enabling voice-first cataloging in vernacular languages, automated image background cleanup, fair pricing guidance, Geographical Indication (GI) mapping, and integration with digital commerce networks such as the Open Network for Digital Commerce (ONDC).

---

## Architecture Overview

The system consists of three primary layers:

- **Backend**: A FastAPI REST API with authentication, voice and image processing, product/catalog operations, pricing, QR codes, B2B inquiries, and ONDC integration routes. PostgreSQL/SQLAlchemy and external service settings support the full backend workflows.
- **Frontend**: A React Native and Expo application for mobile and web. It includes multilingual onboarding, authentication, an artisan dashboard, voice/text/photo listing, catalog management, offline request storage, and the integrated price estimator.
- **AI_Model**: Data scraping, attribute extraction, cleaning, and training pipelines. Its experimental saree estimator is used by the Backend pricing API and shown inside the Frontend.

## Run the integrated demo

The integrated demo keeps the normal Kalakriti app as its landing experience and adds the saree estimator to the artisan dashboard. On Windows PowerShell, from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r Backend\requirements.txt
python -m pip install -r AI_Model\requirements.txt
Push-Location Frontend
npm install
Pop-Location
.\start_demo.ps1 -SkipPipeline
```

Open `http://localhost:8000`, choose a language, select **Continue**, then use **Quick demo login** (local debug mode). From the dashboard, select **Saree price estimator**. The app screen is at `/pricing`; it requests options and estimates from the Backend, which reads the committed AI_Model metadata and cleaned listing data. `-SkipPipeline` uses those committed artifacts without scraping. To refresh and retrain from an authorized local IndiaMART cache, run `.\start_demo.ps1` without the switch. The launcher exports the Expo web build and starts FastAPI serving both UI and API. Press Ctrl+C in the launcher terminal to stop it.

The demo does not require a separate Streamlit window. Streamlit remains available as an AI_Model-only preview; see [AI_Model/README.md](./AI_Model/README.md). Local demo login is for development only. On a browser with no saved language choice, Hindi is the initial default; choose another language once and the app saves that preference for the same browser origin.

**Data publishing note:** The cleaned 26-row demo dataset and model metadata are committed to enable the estimator. Raw listing dumps, cached IndiaMART HTML, cached PDFs, and other generated source data remain excluded because redistribution terms have not been reviewed. A clean clone can run the demo with `-SkipPipeline`; refreshing/retraining requires a permitted local HTML cache. Do not enable live fetching or publish raw source data until the terms are reviewed.

---

## Features

### Frontend

- **Multilingual onboarding and UI**: language selection and localized screens for Hindi, Marathi, Gujarati, Bengali, Tamil, Telugu, Kannada, and English. The selected language is saved and reused across visits.
- **Authentication**: phone/OTP login and a local debug-only quick demo login.
- **Artisan dashboard**: product and ONDC status counts, listing shortcut, catalog shortcut, and access to the saree estimator.
- **Product listing**: guided multi-step voice and typed-text input, camera/gallery photo capture, image upload/background cleanup through the image-processing API, listing preview/editing, and submission result.
- **Voice assistance**: audio recording, speech processing, text-to-speech feedback, and playback UI, with native and browser handling.
- **Catalog management**: view products, manage active/unlisted products, publish/unpublish through the ONDC API flow, and display product QR codes.
- **Offline resilience**: local pending-operation storage using SQLite on native platforms and browser storage on web.
- **Saree price estimator**: an in-app screen for craft style, material, optional labour hours, estimate/range, similar-listing count, GI evidence, labour floor, evaluation metrics, and data caveats.

### Backend

- FastAPI endpoints for OTP authentication, artisan profiles, voice workflows, image processing, product CRUD, pricing, ONDC operations, B2B inquiries, and QR lookup.
- Async database access, application configuration, logging, and schema migrations.
- External integrations (such as Supabase, speech providers, and LLM services) are configuration-dependent; configure credentials locally and never commit them.
- `GET /health` reports API health. Debug API documentation is available at `/docs` when backend debug mode is enabled.

### AI_Model and pricing

- **Refresh pipeline**: cached IndiaMART saree page → rule-based attribute extraction → dataset cleaning → group-median training/evaluation.
- **Estimator**: prototype median-by-craft-style/material using the project's own scraped/cleaned data; not a mentor-provided model or a general ML regressor.
- **Pricing API**: `GET /api/v1/pricing/saree/options` and `POST /api/v1/pricing/saree/estimate` serve the in-app estimator. The older `POST /api/v1/pricing/estimate` route is separate.
- **GI context**: the estimate includes GI-tagged listing evidence and associated registry state when available; missing evidence is shown as missing, not inferred from seller city.
- **Labour floor**: optional labour hours are multiplied by the configured ₹300/hour placeholder for a floor check only; labour hours are not a model feature.
- **Standalone preview**: `AI_Model/demo/app.py` can be launched with Streamlit independently of the integrated app.

## Pricing demo data and limitations

- Saree is the only enabled category. Brass, pottery, woodwork, and painting are disabled.
- The default scraper uses a saved HTML snapshot, not live or real-time IndiaMART data. Review IndiaMART terms before enabling live fetching or expanding collection.
- Latest baseline: 28 listings extracted, 26 cleaned (2 price outliers removed). Group median MAE is ₹379.7 and MAPE is 38.0%; global median MAE is ₹399.0 and MAPE is 39.2%.
- The 26-row dataset is small and below the configured 30-row minimum; displayed prices are rough wholesale references, not retail/MRP, guaranteed artisan prices, or live quotes.
- The estimator matches on craft style and material. Sparse matches may use broader fallback groups; the app displays the comparison count and range.
- The labour floor excludes materials, overhead, and profit; ₹300/hour is a placeholder, not a recommended wage.
- The festival calendar is not connected to the integrated estimate. State evidence can be incomplete or uncertain for crafts associated with multiple states.
- LLM enrichment, other categories/product types/channels, and larger ML models are deferred. The project plans to evaluate those models only after obtaining at least 300 rows.

---

## Repository Structure

```text
Kalakriti/
├── AI_Model/
│   ├── pricing/
│   │   ├── scraper/         # Cached IndiaMART collection and attribute extraction
│   │   ├── cleaning.py      # Canonicalization, validation, and cleaning reports
│   │   ├── train.py         # Median estimator and evaluation metadata
│   │   └── data/             # Raw, canonical, and cleaned demo datasets
│   ├── demo/app.py           # Standalone Streamlit preview
│   ├── run_pipeline.py       # Scrape → extract → clean → train
│   └── README.md             # Model setup, limits, and demo script
├── Backend/
│   ├── alembic/              # Database migration scripts
│   ├── app/
│   │   ├── models/           # SQLAlchemy database models
│   │   ├── routers/          # FastAPI API route controllers
│   │   ├── schemas/          # Pydantic data validation schemas
│   │   ├── services/         # Business logic and external service integrations
│   │   ├── utils/            # Shared utilities for audio, image, and logging
│   │   ├── config.py         # Application configuration and environment parsing
│   │   ├── database.py       # Async database session management
│   │   └── main.py           # FastAPI application entrypoint
│   ├── .env.example          # Sample environment configuration for backend
│   ├── alembic.ini           # Alembic configuration
│   ├── docker-compose.yml    # Docker services orchestration
│   ├── dockerfile            # Backend container specification
│   └── requirements.txt      # Python dependencies
├── Frontend/
│   ├── app/                  # Expo Router file-based application screens
│   │   ├── (auth)/           # Authentication screens (Login, OTP)
│   │   ├── (tabs)/           # Core application tabs (Dashboard, Catalog, Profile)
│   │   ├── listing/          # Multi-step product listing workflow
│   │   └── pricing.tsx       # In-app saree estimate screen
│   ├── assets/               # Static assets, fonts, and icons
│   ├── components/           # Reusable UI components and voice widgets
│   ├── constants/            # Application constants and locale mappings
│   ├── hooks/                # Custom React hooks
│   ├── services/             # HTTP client and API integration services
│   ├── stores/                # Zustand state management stores
│   ├── theme/                # UI styling and design tokens
│   ├── app.json              # Expo application manifest
│   ├── package.json          # Node.js dependencies and scripts
│   └── tsconfig.json         # TypeScript compiler configuration
├── start_demo.ps1            # Builds the pipeline/frontend and starts FastAPI
└── README.md
```

---

## Prerequisites

Ensure the following runtimes and tools are installed on your machine before setting up the project:

- **Python**: Version 3.11 or later
- **Node.js**: Version 18 LTS or 20 LTS
- **Package Manager**: npm (bundled with Node.js)
- **Database**: PostgreSQL 16 (or access to a running PostgreSQL instance / Docker) for full persistence and backend workflows
- **Media Utilities**: FFmpeg (required for backend audio processing and normalization)
- **Mobile Development**: Expo Go mobile application (on Android/iOS), or Android Studio / Xcode emulators

---

## Backend Setup

### 1. Navigate to the Backend Directory

- PowerShell: `Set-Location Backend`
- Bash: `cd Backend`

### 2. Create and Activate a Virtual Environment

On Windows (PowerShell):

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

On macOS / Linux:

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the `Backend` directory by copying the example template:

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

Open `.env` and configure the required settings:

- `DATABASE_URL`: PostgreSQL connection string with asyncpg (for example, `postgresql+asyncpg://postgres:postgres@localhost:5432/kalakriti`).
- `SUPABASE_URL`: Supabase project endpoint.
- `SUPABASE_SERVICE_ROLE_KEY`: Supabase service role secret key for storage and auth.
- `SARVAM_API_KEY`: API key for voice recognition and synthesis.
- `GROQ_API_KEYS`: API keys for speech fallback and text processing.

Keep `.env` local and never paste keys into source files, logs, or documentation. External provider credentials are only needed for integrations that use them; the local pricing demo runs with rules-only extraction and the debug demo login.

### 5. Run Database Migrations

Apply database migrations to set up the schema:

```bash
alembic upgrade head
```

### 6. Start the Backend Server

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Once running, the interactive API documentation will be accessible at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Alternative: Run Backend via Docker

If Docker and Docker Compose are installed:

```bash
docker compose up --build
```

---

## Frontend Setup

### 1. Navigate to the Frontend Directory

```bash
cd Frontend
```

### 2. Install Dependencies

```bash
npm install
```

### 3. Configure Environment Variables

Create a `.env` file in the `Frontend` directory:

```bash
# For Android Studio Emulator:
EXPO_PUBLIC_API_URL=http://10.0.2.2:8000/api/v1

# For physical devices running Expo Go (replace with your machine's local IP address):
# EXPO_PUBLIC_API_URL=http://192.168.1.100:8000/api/v1

# For Web / iOS Simulator:
# EXPO_PUBLIC_API_URL=http://localhost:8000/api/v1
```

### 4. Start the Development Server

```bash
npm start
```

You can then run the application on your target platform:

- Press `a` in the terminal to launch on a connected Android device or emulator.
- Press `i` to launch on the iOS simulator.
- Scan the displayed QR code using the Expo Go mobile application on your physical device.

For web development, set `EXPO_PUBLIC_API_URL` to the reachable Backend URL before starting Expo. The one-link local web demo is built and served by `start_demo.ps1`.

---

## Verification

To confirm both layers are functioning properly:

1. Send a request to the backend health endpoint:
   ```bash
   curl http://localhost:8000/health
   ```
2. Check pricing options at `http://localhost:8000/api/v1/pricing/saree/options`.
3. Use the app flow to open the dashboard and select **Saree price estimator**. The browser build also supports direct access to `http://localhost:8000/pricing`.
4. Run focused code checks:
   ```powershell
   Set-Location Frontend
   npx tsc --noEmit
   npm run lint
   Set-Location ..\Backend
   python -m unittest test_pricing_integration
   ```

