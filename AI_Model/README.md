# Kalakriti Saree Wholesale Price Prototype

This prototype estimates a wholesale reference price per finished saree from IndiaMART listing data. It is an exploratory prototype, not an appraisal or guaranteed fair price. It uses a median-by-group estimator built from this project’s data, not a mentor-provided model or a general-purpose machine-learning model.

## Setup

From PowerShell, move to `D:\Project.EXE\Kalakriti\AI_Model` and install the dependencies with `python -m pip install -r requirements.txt`.

The default pipeline is rules-only and does not make Groq calls. No Groq key is needed for the demo.

## Run

For the connected one-link demo from a clean clone, go to the repository root and run `.\start_demo.ps1 -SkipPipeline`. This uses the committed cleaned dataset and model metadata, exports the Frontend web app, then starts FastAPI with the Frontend and pricing API served together. Open `http://localhost:8000`, choose a language, continue to login, use **Quick demo login** in local debug mode, then select **Saree price estimator** from the artisan dashboard. The estimator is part of the existing Frontend at `/pricing`; the normal app landing, authentication, tabs, and catalog remain available. Press Ctrl+C in the launcher terminal to stop it.

To refresh/retrain, run `.\start_demo.ps1` without `-SkipPipeline`. This requires a permitted local IndiaMART HTML cache at `pricing/scraper/html_cache/saree.html`; the raw page and raw listing data are intentionally not committed pending review of IndiaMART's redistribution terms.

For a model-only Streamlit preview, run `python run_pipeline.py --launch` from `AI_Model`. To open the Streamlit app without refreshing the pipeline, use `streamlit run demo\app.py`.

The integrated Frontend reads available styles/materials from `/api/v1/pricing/saree/options` and requests estimates from `/api/v1/pricing/saree/estimate`. The standalone Streamlit app's **Refresh market reference** button reruns the pipeline. Both use the saved IndiaMART HTML snapshot; neither fetches live pages by default. The welcome language picker saves the selected language; use the same host (`localhost` or `127.0.0.1`) consistently because browser preferences are origin-specific. Change the scraping settings in `pricing/config.py` only after reviewing IndiaMART's terms of use.

**Data publishing note:** The cleaned demo dataset and model metadata are committed for the integrated estimator. IndiaMART HTML snapshots, raw listings, cached PDFs, and other generated data remain excluded until redistribution terms are reviewed. The committed artifacts support a demo-only launch; refreshing the pipeline requires an authorized local source cache. Do not enable live fetching or publish raw source data before reviewing the terms.

## How to use the app

1. Choose a saree style and material. Say: “I’m selecting the closest available attributes for this finished saree.”
2. Read the estimate, range, and similar-listing count. Say: “This is a wholesale reference from comparable IndiaMART listings, not a retail or MRP price.”
3. Check the GI status and any associated state shown. Say: “This is evidence in the current dataset; an unknown or missing state is not a claim about the artisan’s location.”
4. Enter the labour hours for one piece and review the labour-only floor. Say: “The floor uses ₹300 per hour and excludes materials and other costs; labour hours do not affect the estimator.”
5. Point out the held-out error, small-data warning, and cache status. Say: “The data is limited and cached, so this is a rough market signal—not a live quote or a guaranteed fair price.”

## Current data and baseline

- The enabled category is saree only; the current saved IndiaMART page yields 28 listings.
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
- Other categories, raw products priced per meter, additional channels, LLM enrichment, and full ML models are out of scope. Consider model experimentation only after the dataset reaches at least 300 rows.
- IndiaMART terms of use have not been verified for expanded collection. Review the terms before enabling live fetching, expanding scraping, or scaling this work.

## Data locations

- Raw listings: `pricing/data/raw/saree.json`
- Extracted/canonical rows: `pricing/data/canonical_dataset.csv`
- Cleaned rows and data-quality report: `pricing/data/cleaned_dataset.csv` and `pricing/data/cleaning_report.json`
- Trained estimator and evaluation: `pricing/artifacts/model_metadata.json`
- Cached page: `pricing/scraper/html_cache/saree.html`
