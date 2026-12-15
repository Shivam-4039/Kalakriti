"""Streamlit demo for the IndiaMART wholesale saree price reference."""

import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

AI_MODEL_DIR = Path(__file__).resolve().parents[1]
if str(AI_MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(AI_MODEL_DIR))

from pricing import config as cfg  # noqa: E402
from pricing.train import estimate_price, load_model  # noqa: E402


st.set_page_config(page_title="Kalakriti Saree Price Reference", page_icon="🧵")


@st.cache_data
def load_cleaned_data() -> pd.DataFrame:
    if not cfg.CLEANED_DATA_PATH.exists():
        raise FileNotFoundError(
            f"{cfg.CLEANED_DATA_PATH} is missing. Run the pricing pipeline first."
        )
    return pd.read_csv(cfg.CLEANED_DATA_PATH)


@st.cache_data
def load_estimator() -> dict:
    if not cfg.METADATA_PATH.exists():
        raise FileNotFoundError(
            f"{cfg.METADATA_PATH} is missing. Run pricing/train.py first."
        )
    return load_model()


def available_values(data: pd.DataFrame, column: str) -> list[str]:
    values = data[column].dropna().astype(str).str.strip()
    return sorted(value for value in values.unique() if value)


def run_refresh() -> None:
    pipeline_path = cfg.AI_MODEL_DIR / "run_pipeline.py"
    if not pipeline_path.exists():
        st.error(f"Refresh is not available: {pipeline_path} has not been created yet.")
        return

    with st.spinner("Refreshing cached market data and rebuilding the estimate..."):
        result = subprocess.run(
            [sys.executable, str(pipeline_path)],
            cwd=cfg.AI_MODEL_DIR,
            capture_output=True,
            text=True,
            check=False,
        )

    if result.returncode != 0:
        st.error("Refresh failed. Review the pipeline output below.")
        st.code(result.stdout + result.stderr)
        return

    load_cleaned_data.clear()
    load_estimator.clear()
    st.session_state["refresh_completed"] = True
    st.rerun()


st.title("Saree wholesale price reference")
st.caption(
    "A reference from IndiaMART wholesale listings, not a retail or MRP price."
)
st.caption(
    "Data comes from the saved IndiaMART page snapshot; no live market feed is used."
)
if st.session_state.pop("refresh_completed", False):
    st.success("Market reference refreshed from the configured cached source.")

try:
    cleaned = load_cleaned_data()
    model = load_estimator()
except (FileNotFoundError, OSError, ValueError) as error:
    st.error(f"Could not load the pricing data: {error}")
    st.stop()

required_columns = {
    "craft_style",
    "material",
    "gi_tagged",
    "state",
    cfg.TARGET_COLUMN,
}
missing_columns = required_columns.difference(cleaned.columns)
if missing_columns:
    st.error(f"Cleaned dataset is missing required columns: {', '.join(sorted(missing_columns))}")
    st.stop()

if model.get("low_data_warning"):
    st.warning(
        f"Only {model['rows']} cleaned listings are available; "
        f"{model['min_rows_recommended']} or more are recommended."
    )

style_options = available_values(cleaned, "craft_style")
material_options = available_values(cleaned, "material")
if not style_options or not material_options:
    st.error("The cleaned dataset has no craft styles or materials to estimate.")
    st.stop()

left, right = st.columns(2)
with left:
    craft_style = st.selectbox("Saree style", style_options)
with right:
    material = st.selectbox("Material", material_options)

estimate = estimate_price(model, {"craft_style": craft_style, "material": material})

price_col, range_col, count_col = st.columns(3)
price_col.metric("Wholesale reference per piece", f"₹{estimate['median']:,.0f}")
range_col.metric(
    "Typical listing range",
    f"₹{estimate['p25']:,.0f}–₹{estimate['p75']:,.0f}",
)
count_col.metric("Similar listings", estimate["n"])
st.caption(f"Estimate group: {estimate['source']} ({estimate['key']})")

style_rows = cleaned.loc[cleaned["craft_style"].astype(str).eq(craft_style)].copy()
gi_matches = style_rows.loc[
    pd.to_numeric(style_rows["gi_tagged"], errors="coerce").fillna(0).eq(1)
]
if gi_matches.empty:
    st.info(f"GI check: no GI-tagged listing found for {craft_style} in this dataset.")
else:
    states = sorted(
        state
        for state in gi_matches["state"].dropna().astype(str).str.strip().unique()
        if state and state.lower() != "unknown"
    )
    state_text = ", ".join(states) if states else "State not established"
    st.info(
        f"GI check: {len(gi_matches)} GI-tagged listing(s) found for "
        f"{craft_style}; associated state(s): {state_text}."
    )

st.subheader("Labour floor check")
labour_hours = st.number_input(
    "Labour hours for one piece",
    min_value=0.0,
    value=0.0,
    step=1.0,
)
labour_floor = labour_hours * cfg.LABOUR_RATE_INR_PER_HOUR
st.caption(
    f"Configured labour reference: ₹{cfg.LABOUR_RATE_INR_PER_HOUR:,.0f} per hour."
)
if labour_hours > 0:
    st.metric("Labour-only floor", f"₹{labour_floor:,.0f}")
    if estimate["median"] < labour_floor:
        st.warning(
            "The wholesale reference is below the labour-only floor. "
            "Materials and other costs are not included."
        )
    else:
        st.success(
            "The wholesale reference is at or above the labour-only floor. "
            "Materials and other costs are not included."
        )
else:
    st.caption("Enter labour hours to compare the wholesale reference with the labour-only floor.")

st.subheader("Held-out evaluation")
evaluation = model["evaluation"]
group_result = evaluation["group_median"]
global_result = evaluation["global_median"]
mae_left, mae_right, mape_col = st.columns(3)
mae_left.metric("Group median MAE", f"₹{group_result['mae_inr']:,.1f}")
mae_right.metric("Global median MAE", f"₹{global_result['mae_inr']:,.1f}")
mape_col.metric("Group median typical error", f"{group_result['mape_pct']:.1f}%")
st.caption(
    f"Evaluation: {evaluation['method'].replace('_', ' ')} over "
    f"{group_result['n']} cleaned listings."
)

st.info(
    "Festival effects are not included. The calendar is not connected to this estimator."
)
st.caption(
    f"Based on {model['rows']} cleaned IndiaMART listings. This is a small-data "
    "wholesale reference, not a guaranteed fair price, retail price, or MRP."
)

if st.button("Refresh market reference"):
    run_refresh()
