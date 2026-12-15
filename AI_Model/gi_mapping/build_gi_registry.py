"""
Cleans gi_registry_raw.csv and produces the final gi_registry.json
used by the pricing engine's fair_price_adjuster to detect GI-tagged
products and apply the appropriate price premium.

Design decisions:
  - Only "Handicraft"-type GIs are kept by default.
  - Foreign-country GIs are excluded.
  - States are stored as a LIST per GI entry.
  - Known typos in state names are corrected.
  - Known government PDF omissions (missing state entries for famous
    GIs like Kolhapuri Chappal) are repaired via KNOWN_STATE_OVERRIDES.

Usage:
    python build_gi_registry.py

Inputs:
    AI_Model/gi_mapping/raw/gi_registry_raw.csv

Outputs:
    AI_Model/gi_mapping/gi_registry.json       (production file)
    AI_Model/gi_mapping/raw/excluded_non_handicraft.csv
    AI_Model/gi_mapping/raw/excluded_foreign.csv
    AI_Model/gi_mapping/raw/needs_review.csv
"""

import csv
import json
import re
from pathlib import Path
from collections import Counter

BASE_DIR = Path(__file__).resolve().parent
RAW_CSV = BASE_DIR / "raw" / "gi_registry_raw.csv"

OUTPUT_JSON = BASE_DIR / "gi_registry.json"
EXCLUDED_NON_HANDICRAFT_CSV = BASE_DIR / "raw" / "excluded_non_handicraft.csv"
EXCLUDED_FOREIGN_CSV = BASE_DIR / "raw" / "excluded_foreign.csv"
NEEDS_REVIEW_CSV = BASE_DIR / "raw" / "needs_review.csv"


# ──────────────────────────────────────────────────────────
# OVERRIDES FOR KNOWN OFFICIAL PDF OMISSIONS
#
# Certain famous GIs have blank state fields in official PDFs due
# to table printing glitches. We explicitly restore their true
# geographic origins here so they are not lost.
# ──────────────────────────────────────────────────────────
KNOWN_STATE_OVERRIDES = {
    "rajkot patola": ["Gujarat"],
    "pethapur printing blocks": ["Gujarat"],
    "kolhapuri chappal": ["Maharashtra", "Karnataka"],
    "thirubuvanam silk sarees": ["Tamil Nadu"],
    "himachali chulli oil": ["Himachal Pradesh"],
}


CATEGORY_NORMALIZATION_MAP = {
    "handicraft": "handicraft",
    "handicrafts": "handicraft",
    "agriculture": "agriculture",
    "agricultural": "agriculture",
    "food stuff": "food_stuff",
    "food stuf": "food_stuff",
    "manufactured": "manufactured",
    "natural": "natural",
    "natural goods": "natural",
}

RELEVANT_CATEGORIES = {"handicraft", "manufactured"}


STATE_TYPO_CORRECTIONS = {
    "uttar pradesh": "Uttar Pradesh",
    "uttar predesh": "Uttar Pradesh",
    "chattisgarh": "Chhattisgarh",
    "jammu & kashmir": "Jammu and Kashmir",
    "jammu and kashmir": "Jammu and Kashmir",
    "jammu & kashmir (ut)": "Jammu and Kashmir",
    "ladakh (ut)": "Ladakh",
    "pondicherry": "Puducherry",
}

FOREIGN_COUNTRIES = {
    "italy", "greece", "germany", "france", "portugal", "ireland",
    "czech republic", "peru", "united states of america",
    "united kingdom", "mexico", "thailand", "spain", "chile", "japan",
}

MULTI_STATE_PATTERN = re.compile(r"india\s*\((.+)\)", re.IGNORECASE)

SUSPICIOUS_GENERIC_NAMES = {
    "textile", "handicraft", "handicrafts", "agriculture",
    "food stuff", "manufactured", "natural",
}


def normalize_category(raw_category: str) -> str:
    key = raw_category.strip().lower()
    return CATEGORY_NORMALIZATION_MAP.get(key, "unknown")


def normalize_single_state(raw_state: str) -> str:
    key = raw_state.strip().lower()
    return STATE_TYPO_CORRECTIONS.get(key, raw_state.strip())


def split_multi_state_entry(raw_state: str) -> list[str]:
    match = MULTI_STATE_PATTERN.match(raw_state.strip())
    if not match:
        return [normalize_single_state(raw_state)]

    inner = match.group(1)
    parts = re.split(r"[,&/]", inner)
    states = [normalize_single_state(p) for p in parts if p.strip()]
    return states if states else [raw_state.strip()]


def is_foreign_entry(raw_state: str) -> bool:
    key = raw_state.strip().lower()
    return key in FOREIGN_COUNTRIES


def is_suspicious_header_row(row: dict) -> bool:
    serial_blank = not row["serial_no"].strip()
    name_is_generic = row["gi_name"].strip().lower() in SUSPICIOUS_GENERIC_NAMES
    return serial_blank and name_is_generic


def build_normalized_name(gi_name: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", gi_name.lower()).strip()


def load_raw_rows() -> list[dict]:
    with open(RAW_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    raw_rows = load_raw_rows()
    print(f"[load] {len(raw_rows)} raw rows loaded")

    fieldnames = list(raw_rows[0].keys())

    final_entries = []
    excluded_non_handicraft = []
    excluded_foreign = []
    needs_review = []

    category_tally = Counter()

    for row in raw_rows:
        if is_suspicious_header_row(row):
            needs_review.append(row)
            continue

        if is_foreign_entry(row["state"]):
            excluded_foreign.append(row)
            continue

        normalized_category = normalize_category(row["goods_category"])
        category_tally[normalized_category] += 1

        if normalized_category not in RELEVANT_CATEGORIES:
            excluded_non_handicraft.append(row)
            continue

        # Check for explicit state overrides first (repairing blank PDF cells)
        clean_name_key = row["gi_name"].strip().lower()
        if clean_name_key in KNOWN_STATE_OVERRIDES:
            states = KNOWN_STATE_OVERRIDES[clean_name_key]
        else:
            states = split_multi_state_entry(row["state"])
            states = [s for s in states if s]

        if not states:
            needs_review.append(row)
            continue

        final_entries.append({
            "gi_name": row["gi_name"].strip(),
            "normalized_name": build_normalized_name(row["gi_name"]),
            "category": normalized_category,
            "states": states,
            "application_no": row["application_no"].strip(),
            "status": row["status"].strip() or "unknown",
            "date_of_filing": row["date_of_filing"].strip() or None,
            "source_pdf": row["source_pdf"],
        })

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(final_entries, f, indent=2, ensure_ascii=False)

    write_csv(EXCLUDED_NON_HANDICRAFT_CSV, excluded_non_handicraft, fieldnames)
    write_csv(EXCLUDED_FOREIGN_CSV, excluded_foreign, fieldnames)
    write_csv(NEEDS_REVIEW_CSV, needs_review, fieldnames)

    print(f"\n[category breakdown] {dict(category_tally)}")
    print(f"\n[done] Final gi_registry.json: {len(final_entries)} entries")
    print(f"[done] Excluded (non-handicraft category): {len(excluded_non_handicraft)}")
    print(f"[done] Excluded (foreign country): {len(excluded_foreign)}")
    print(f"[done] Flagged for manual review: {len(needs_review)}")
    print(f"\nSaved final registry to: {OUTPUT_JSON}")


if __name__ == "__main__":
    main()