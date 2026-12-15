"""
Cleaning step for the finished-product dataset.

Reads:  data/canonical_dataset.csv   (written by llm_attribute_extractor.py)
Writes: data/cleaned_dataset.csv     columns in OUTPUT_SCHEMA order
        data/cleaning_report.json    drops, outliers, vocabulary checks, null and constant profile

Steps:
1. Coerce types by schema role (text, numeric, integer-like).
2. Normalize text: trim, collapse spaces, lowercase controlled vocabularies.
3. Drop rows with invalid price, duplicate listing_id, duplicate source_url.
4. Report values outside the config vocabularies. Values are kept, not blanked.
5. Remove price outliers per craft_category (IQR in log-price space).
6. Profile nulls and constant columns. No imputation here. features.py imputes
   on the training split only.

Run from AI_Model:
    python pricing/cleaning.py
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


# Outlier settings. Move to config.py when that file is next edited.
OUTLIER_IQR_FACTOR = 3.0
OUTLIER_MIN_GROUP_SIZE = 8
OUTLIER_GROUP_COLUMN = "craft_category"

ALL_ROLES = ["id", "audit", "categorical", "binary", "ordinal", "numeric", "cyclical", "app_input", "target"]
TEXT_ROLES = ["id", "audit", "categorical"]
NUMERIC_ROLES = ["numeric", "app_input", "target"]
INTEGER_ROLES = ["binary", "ordinal", "cyclical"]

# Controlled vocabularies from config. Checked case-insensitively, reported, never blanked.
VOCABULARIES = {
    "product_type": cfg.VALID_PRODUCT_TYPES,
    "channel": cfg.VALID_CHANNELS,
    "seller_type": cfg.VALID_SELLER_TYPES,
    "production_method": cfg.VALID_PRODUCTION_METHODS,
    "craft_category": cfg.VALID_CRAFT_CATEGORIES,
}
LOWERCASE_COLUMNS = ["product_type", "channel", "seller_type", "production_method"]


# ---------------------------------------------------------------------------
# Type and text normalization
# ---------------------------------------------------------------------------

def clean_text_value(value):
    text = " ".join(str(value or "").split())
    return text or None


def coerce_types(df):
    for col in cfg.columns_with_role(*TEXT_ROLES):
        if col in df:
            df[col] = df[col].map(clean_text_value).astype(object)
    for col in cfg.columns_with_role(*NUMERIC_ROLES):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in cfg.columns_with_role(*INTEGER_ROLES):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")
    return df


def normalize_text(df):
    for col in LOWERCASE_COLUMNS:
        if col in df:
            df[col] = df[col].map(lambda v: v.lower() if v else None)
    return df


# ---------------------------------------------------------------------------
# Row filters
# ---------------------------------------------------------------------------

def drop_by_mask(df, keep_mask, reason, report):
    dropped = int((~keep_mask).sum())
    if dropped:
        report["dropped"][reason] = report["dropped"].get(reason, 0) + dropped
    return df[keep_mask].copy()


def remove_price_outliers(df, report):
    target = cfg.TARGET_COLUMN
    log_price = np.log(df[target])
    keep = pd.Series(True, index=df.index)

    for group, index in df.groupby(OUTLIER_GROUP_COLUMN).groups.items():
        if len(index) < OUTLIER_MIN_GROUP_SIZE:
            continue
        values = log_price.loc[index]
        q1, q3 = values.quantile(0.25), values.quantile(0.75)
        iqr = q3 - q1
        low = q1 - OUTLIER_IQR_FACTOR * iqr
        high = q3 + OUTLIER_IQR_FACTOR * iqr
        outside = values[(values < low) | (values > high)].index
        for row_index in outside:
            report["outliers"].append({
                "listing_id": df.at[row_index, "listing_id"],
                "group": str(group),
                "price_inr": float(df.at[row_index, target]),
                "allowed_inr": [
                    round(float(np.exp(low)), 0),
                    round(float(np.exp(high)), 0),
                ],
            })
        keep.loc[outside] = False

    return drop_by_mask(df, keep, "price_outlier", report)


# ---------------------------------------------------------------------------
# Checks and profile
# ---------------------------------------------------------------------------

def check_vocabularies(df, report):
    unknown = {}
    for col, valid in VOCABULARIES.items():
        if col not in df:
            continue
        valid_set = {str(v).lower() for v in valid}
        values = df[col].dropna()
        bad = values[~values.str.lower().isin(valid_set)]
        if len(bad):
            unknown[col] = {str(k): int(v) for k, v in bad.value_counts().items()}
    report["unknown_vocabulary_values"] = unknown


def profile_columns(df):
    total = len(df)
    roles = {col: role for role in ALL_ROLES for col in cfg.columns_with_role(role)}
    profile = {}
    for col in cfg.canonical_schema_columns():
        series = df[col]
        nulls = int(series.isna().sum())
        distinct = int(series.dropna().nunique())
        if total and nulls == total:
            status = "all_null"
        elif distinct <= 1:
            status = "constant"
        else:
            status = "ok"
        profile[col] = {
            "role": roles.get(col),
            "nulls": nulls,
            "null_rate": round(nulls / total, 3) if total else None,
            "distinct": distinct,
            "status": status,
        }
    return profile


# ---------------------------------------------------------------------------
# Outputs and main
# ---------------------------------------------------------------------------

def write_outputs(df, report):
    cleaned = df.reindex(columns=cfg.canonical_schema_columns())
    cfg.CLEANED_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(cfg.CLEANED_DATA_PATH, index=False)
    report["profile"] = profile_columns(cleaned)
    cfg.CLEANING_REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main():
    if not cfg.CANONICAL_DATA_PATH.exists():
        raise SystemExit(
            f"[error] {cfg.CANONICAL_DATA_PATH} not found. Run llm_attribute_extractor.py first."
        )

    raw = pd.read_csv(cfg.CANONICAL_DATA_PATH, dtype=str, keep_default_na=False)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_rows": len(raw),
        "dropped": {},
        "outliers": [],
    }

    df = coerce_types(raw)
    df = normalize_text(df)
    df = drop_by_mask(
        df,
        df[cfg.TARGET_COLUMN].between(cfg.MIN_VALID_PRICE, cfg.MAX_VALID_PRICE),
        "invalid_price",
        report,
    )
    df = drop_by_mask(df, ~df["listing_id"].duplicated(keep="first"), "duplicate_listing_id", report)
    url = df["source_url"]
    df = drop_by_mask(
        df,
        url.isna() | ~url.duplicated(keep="first"),
        "duplicate_source_url",
        report,
    )

    check_vocabularies(df, report)
    df = remove_price_outliers(df, report)
    report["kept_rows"] = len(df)
    write_outputs(df, report)

    print(f"[summary] input={report['input_rows']} kept={report['kept_rows']} dropped={report['dropped']}")
    for col, counts in report["unknown_vocabulary_values"].items():
        print(f"[vocab] {col}: {counts}")
    for col, info in report["profile"].items():
        if info["status"] != "ok" or info["nulls"]:
            print(f"[profile] {col}: {info['status']} nulls={info['nulls']} rate={info['null_rate']}")
    print(f"[done] cleaned -> {cfg.CLEANED_DATA_PATH}")
    print(f"[done] report  -> {cfg.CLEANING_REPORT_PATH}")


if __name__ == "__main__":
    main()