"""
Prototype price estimator for finished sarees.

Method: median selling price of listings in the most specific group with enough rows.
  1. (craft_style, material)
  2. craft_style
  3. all rows
Range: 25th to 75th percentile of the same group.

Evaluation: leave-one-out over all rows. Each row is predicted from the others and
compared with its real price. The group method is kept only if it beats a single
overall median on MAE. Otherwise the overall median is saved as the estimator.

Writes: artifacts/model_metadata.json (estimator tables, metrics, dataset info)

Run from AI_Model:
    python pricing/train.py

The app imports build_model, estimate_price, and load_model from this file.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

AI_MODEL_DIR = Path(__file__).resolve().parents[1]
if str(AI_MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(AI_MODEL_DIR))

from pricing import config as cfg  # noqa: E402


MIN_GROUP_SIZE = 3
LEVEL_SETS = [("craft_style", "material"), ("craft_style",)]
GROUP_METHOD = "group_median"
GLOBAL_METHOD = "global_median"


def summarize(prices):
    return {
        "n": int(len(prices)),
        "median": round(float(prices.median()), 0),
        "p25": round(float(prices.quantile(0.25)), 0),
        "p75": round(float(prices.quantile(0.75)), 0),
    }


def build_model(df):
    """Build group tables from the rows in df. Used for training and for each leave-one-out split."""
    target = cfg.TARGET_COLUMN
    tables, order = {}, []
    for levels in LEVEL_SETS:
        name = "|".join(levels)
        groups = {}
        for key, prices in df.groupby(list(levels))[target]:
            if len(prices) < MIN_GROUP_SIZE:
                continue
            parts = key if isinstance(key, tuple) else (key,)
            groups["|".join(str(p) for p in parts)] = summarize(prices)
        tables[name] = {"levels": list(levels), "groups": groups}
        order.append(name)
    return {"order": order, "tables": tables, "all_rows": summarize(df[target])}


def estimate_price(model, record):
    """Return the median, p25, p75, n, and which group produced the estimate."""
    all_rows = {**model["all_rows"], "source": "all_rows", "key": "all"}
    if model.get("selected") == GLOBAL_METHOD:
        return all_rows
    for name in model["order"]:
        table = model["tables"][name]
        key = "|".join(str(record.get(col, "")) for col in table["levels"])
        group = table["groups"].get(key)
        if group:
            return {**group, "source": name, "key": key}
    return all_rows


def leave_one_out(df, use_groups):
    target = cfg.TARGET_COLUMN
    abs_err, pct_err = [], []
    for idx in df.index:
        model = build_model(df.drop(index=idx))
        if use_groups:
            estimate = estimate_price(model, df.loc[idx])["median"]
        else:
            estimate = model["all_rows"]["median"]
        actual = float(df.at[idx, target])
        abs_err.append(abs(estimate - actual))
        pct_err.append(abs(estimate - actual) / actual)
    return {
        "n": len(abs_err),
        "mae_inr": round(float(np.mean(abs_err)), 1),
        "mape_pct": round(float(np.mean(pct_err)) * 100, 1),
    }


def load_model():
    """Load the saved estimator for the app."""
    return json.loads(Path(cfg.METADATA_PATH).read_text(encoding="utf-8"))


def main():
    if not cfg.CLEANED_DATA_PATH.exists():
        raise SystemExit(f"[error] {cfg.CLEANED_DATA_PATH} not found. Run cleaning.py first.")

    target = cfg.TARGET_COLUMN
    df = pd.read_csv(cfg.CLEANED_DATA_PATH, dtype={"craft_style": str, "material": str})
    df = df.dropna(subset=["craft_style", "material", target]).reset_index(drop=True)
    if df.empty:
        raise SystemExit("[error] no usable rows after dropping blanks.")

    low_data = len(df) < cfg.MIN_ROWS_REQUIRED_TO_TRAIN
    print(f"[train] rows={len(df)} low_data={low_data} (recommended minimum {cfg.MIN_ROWS_REQUIRED_TO_TRAIN})")

    group_eval = leave_one_out(df, use_groups=True)
    global_eval = leave_one_out(df, use_groups=False)
    print(f"[eval] {GROUP_METHOD:<14} MAE INR {group_eval['mae_inr']}  MAPE {group_eval['mape_pct']}%")
    print(f"[eval] {GLOBAL_METHOD:<14} MAE INR {global_eval['mae_inr']}  MAPE {global_eval['mape_pct']}%")

    selected = GROUP_METHOD if group_eval["mae_inr"] < global_eval["mae_inr"] else GLOBAL_METHOD
    model = build_model(df)
    model["selected"] = selected
    print(f"[selected] {selected}")

    enabled_sources = {
        category["source"] for category in cfg.enabled_categories().values()
    }
    metadata = {
        "model_type": "prototype_median_estimator",
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "target": target,
        "source_file": cfg.CLEANED_DATA_PATH.name,
        "source_labels": {
            source: cfg.SOURCES[source].get("display_name", source)
            for source in enabled_sources
        },
        "rows": len(df),
        "low_data_warning": low_data,
        "min_rows_recommended": cfg.MIN_ROWS_REQUIRED_TO_TRAIN,
        "min_group_size": MIN_GROUP_SIZE,
        "labour_rate_inr_per_hour": cfg.LABOUR_RATE_INR_PER_HOUR,
        "live_fetch_enabled": cfg.SCRAPER_ALLOW_LIVE_FETCH,
        "evaluation": {
            "method": "leave_one_out",
            GROUP_METHOD: group_eval,
            GLOBAL_METHOD: global_eval,
        },
        **model,
    }
    cfg.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    cfg.METADATA_PATH.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] metadata -> {cfg.METADATA_PATH}")


if __name__ == "__main__":
    main()