# Kalakriti Image-to-Search Price Pipeline

The current in-app pricing flow identifies artisan products from an image and searches live wholesale and retail listings through configured search APIs. It supports crafts beyond sarees without training a separate static CSV estimator for every category. Search results can be cached for up to 24 hours, so the displayed references are not guaranteed real-time quotes.

## Setup

From PowerShell, move to `D:\Project.EXE\Kalakriti\AI_Model` and install the dependencies with `python -m pip install -r requirements.txt`.

The default pipeline is rules-only and does not make Groq calls. No Groq key is needed for the demo.

## Run

For the connected one-link demo from a clean clone, go to the repository root and run `.\start_demo.ps1 -SkipPipeline`. This uses the committed artifacts only for the legacy estimator, exports the Frontend web app, then starts FastAPI. Open `http://localhost:8000`, use **Quick demo login** in local debug mode, and select **Craft price search** from the dashboard. The normal app landing, authentication, tabs, and catalog remain available. Press Ctrl+C in the launcher terminal to stop it.

To refresh/retrain, run `.\start_demo.ps1` without `-SkipPipeline`. This requires a permitted local IndiaMART HTML cache at `pricing/scraper/html_cache/saree.html`; the raw page and raw listing data are intentionally not committed pending review of IndiaMART's redistribution terms.

## Image-to-search pricing (FastAPI)

The live pricing flow is `POST /api/v1/analyze-and-price`. It accepts multipart form data with an `image` (JPEG/PNG/WEBP), optional `description`, `labour_hours`, and `material_cost`. Gemini identifies the product and filters search matches; Serper is used for Google organic/Shopping results, with Tavily as a fallback provider. Search results are not fetched by scraping marketplace pages. Results include the source links and the actual parsed listing prices; when a price or provider is unavailable, the API returns an explicit partial/fallback status and the configured local median and labour/material floor.

Add these optional settings to `Backend/.env` (never commit real keys):

```dotenv
GEMINI_API_KEY=your-gemini-api-key
SERPER_API_KEY=your-serper-api-key
TAVILY_API_KEY=
```

`GEMINI_API_KEY` enables vision analysis and comparison filtering. Configure `SERPER_API_KEY` for Google Search/Shopping results, or `TAVILY_API_KEY` as the search fallback. If neither search key is set, the endpoint returns a structured fallback response identifying the missing setting. Search results are cached in memory for 24 hours per normalized query; cached observations are not guaranteed to be real-time. The recommendation is always at least the existing labour floor plus the supplied material cost, and is not a guaranteed market quote.

Speech-to-text uses `SARVAM_API_KEY` with `GROQ_API_KEYS` as fallback; Expo on-device speech handles TTS where available, with the backend Sarvam/Edge TTS route as fallback. The keys are configured in `Backend/.env.example`. Do not put provider keys in the Expo app or commit them.

For a model-only Streamlit preview, run `python run_pipeline.py --launch` from `AI_Model`. To open the Streamlit app without refreshing the pipeline, use `streamlit run demo\app.py`.

The Frontend's **Craft price search** screen calls `/api/v1/analyze-and-price`. The older saree endpoint and Streamlit demo remain as prototype paths and continue to use the saved IndiaMART snapshot; they are not the all-craft live-search flow.

**Data publishing note:** The cleaned demo dataset and model metadata are committed for the integrated estimator. IndiaMART HTML snapshots, raw listings, cached PDFs, and other generated data remain excluded until redistribution terms are reviewed. The committed artifacts support a demo-only launch; refreshing the pipeline requires an authorized local source cache. Do not enable live fetching or publish raw source data before reviewing the terms.

## How to use the app

1. Choose a saree style and material. Say: “I’m selecting the closest available attributes for this finished saree.”
2. Read the estimate, range, and similar-listing count. Say: “This is a wholesale reference from comparable IndiaMART listings, not a retail or MRP price.”
3. Check the GI status and any associated state shown. Say: “This is evidence in the current dataset; an unknown or missing state is not a claim about the artisan’s location.”
4. Enter the labour hours for one piece and review the labour-only floor. Say: “The floor uses ₹300 per hour and excludes materials and other costs; labour hours do not affect the estimator.”
5. Point out the held-out error, small-data warning, and cache status. Say: “The data is limited and cached, so this is a rough market signal—not a live quote or a guaranteed fair price.”

## Current data and baseline

- The legacy static estimator remains saree-only; the new image-to-search path does not require a craft-specific training dataset.
- Rules-only extraction kept 28 records. Cleaning retained 26 rows and removed 2 price outliers.
- The current group-median estimator has ₹379.7 held-out MAE and 38.0% MAPE. The global-median baseline has ₹399.0 MAE and 39.2% MAPE. The group median is selected.
- The app displays the selected group's median and 25th–75th percentile range. It falls back to broader groups when no specific group is available.
- Labour hours are an app input for the floor check only. They are not a model feature or a scraped/training value.
- The festival calendar is not connected to the estimator; the app explicitly labels this limitation.

## Known limitations

- This is a small dataset (26 cleaned rows), below the configured recommendation of 30. The displayed error is material; use the estimate only as an indicative wholesale market reference.
- Refresh reuses the saved page snapshot. It does not reflect current listings or provide a live market feed.
- State may be inferred from a GI registry match and can be uncertain, especially for crafts associated with multiple states. Seller city is not used as artisan origin.
- Missing listing attributes are accepted and can reduce how specific a comparison is. Some production-method values are recorded as `unknown`.
- The labour floor is only hours multiplied by the configured ₹300/hour placeholder rate. It excludes materials, overhead, and profit; confirm the rate before using the result outside the demo.
- Search results depend on provider coverage and sometimes lack parseable prices or reliable wholesale/retail classification.
- IndiaMART terms of use have not been verified for expanded collection. Review the terms before enabling live fetching, expanding scraping, or scaling this work.

## Data locations

- Raw listings: `pricing/data/raw/saree.json`
- Extracted/canonical rows: `pricing/data/canonical_dataset.csv`
- Cleaned rows and data-quality report: `pricing/data/cleaned_dataset.csv` and `pricing/data/cleaning_report.json`
- Trained estimator and evaluation: `pricing/artifacts/model_metadata.json`
- Cached page: `pricing/scraper/html_cache/saree.html`
