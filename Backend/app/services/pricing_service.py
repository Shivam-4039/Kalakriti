"""Pricing service — GradientBoostingRegressor with category-median fallback."""

import asyncio
import csv
import json
import pickle
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from app.config import settings
from app.schemas.pricing import (
    PricingRequest,
    PricingResponse,
    SareePricingOptionsResponse,
    SareePricingRequest,
    SareePricingResponse,
)
from app.utils.logger import logger

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------
_model = None
_MODEL_PATH = Path(__file__).resolve().parents[3] / "AI_Model" / "pricing" / "model.pkl"
_saree_model: dict[str, Any] | None = None
_saree_rows: list[dict[str, str]] = []

# Fixed encoding maps — MUST stay in sync with AI_Model/pricing/train.py
CRAFT_ENCODING = {
    "pottery": 0, "handloom": 1, "woodwork": 2, "metalwork": 3,
    "jewelry": 4, "painting": 5, "basketry": 6, "embroidery": 7,
    "stone_carving": 8, "lacquerware": 9,
}

MATERIAL_ENCODING = {
    "clay": 0, "cotton": 1, "silk": 2, "wood": 3, "brass": 4,
    "silver": 5, "gold": 6, "bamboo": 7, "stone": 8, "lac": 9,
    "wool": 10, "jute": 11, "iron": 12, "copper": 13, "other": 14,
}

# Fallback median prices (INR) when model.pkl is unavailable
FALLBACK_MEDIANS: dict[str, float] = {
    "pottery": 300, "handloom": 800, "woodwork": 1200, "metalwork": 1500,
    "jewelry": 2000, "painting": 1000, "basketry": 250, "embroidery": 600,
    "stone_carving": 2500, "lacquerware": 500,
}
DEFAULT_MEDIAN = 500.0


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------
def init_pricing_model() -> None:
    """Load legacy and saree pricing artifacts once from FastAPI lifespan."""
    global _model
    if _MODEL_PATH.exists():
        try:
            with open(_MODEL_PATH, "rb") as fh:
                _model = pickle.load(fh)
            logger.info("Pricing model loaded ({})", _MODEL_PATH)
        except Exception as exc:
            logger.error("Failed to deserialize model.pkl: {}", exc)
            _model = None
    else:
        logger.warning("model.pkl not found at {} — using fallback medians", _MODEL_PATH)
        _model = None

    _load_saree_reference()


def _load_saree_reference() -> None:
    """Load the AI_Model median metadata and cleaned rows for public saree estimates."""
    global _saree_model, _saree_rows
    try:
        metadata = json.loads(
            settings.saree_pricing_metadata_path.read_text(encoding="utf-8")
        )
        with settings.saree_pricing_dataset_path.open(
            "r", encoding="utf-8-sig", newline=""
        ) as dataset_file:
            rows = list(csv.DictReader(dataset_file))

        if not metadata.get("tables") or not metadata.get("all_rows") or not rows:
            raise ValueError("Saree pricing metadata or cleaned dataset is empty.")
        if "labour_rate_inr_per_hour" not in metadata:
            raise ValueError("Saree metadata is missing the configured labour rate.")

        _saree_model = metadata
        _saree_rows = rows
        logger.info(
            "Saree price reference loaded: {} cleaned listings from {}",
            metadata.get("rows", len(rows)),
            settings.saree_pricing_metadata_path,
        )
    except (OSError, ValueError, csv.Error) as exc:
        logger.error("Saree price reference unavailable: {}", exc)
        _saree_model = None
        _saree_rows = []


def _require_saree_reference() -> tuple[dict[str, Any], list[dict[str, str]]]:
    if _saree_model is None or not _saree_rows:
        raise RuntimeError(
            "Saree pricing data is unavailable. Run the AI_Model pipeline and restart the API."
        )
    return _saree_model, _saree_rows


def _saree_source_label(metadata: dict[str, Any], rows: list[dict[str, str]]) -> str:
    source_key = rows[0].get("source", "market")
    source = metadata.get("source_labels", {}).get(
        source_key, source_key.replace("_", " ").title()
    )
    channel = rows[0].get("channel", "wholesale").replace("_", " ").title()
    snapshot = "saved snapshot" if not metadata.get("live_fetch_enabled", False) else "market page"
    return f"{channel} reference from {source} ({snapshot})"


def _saree_wholesale_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        row
        for row in rows
        if row.get("craft_category", "").strip().lower() == "saree"
        and row.get("channel", "").strip().lower() == "wholesale"
    ]


def _latest_observation_at(rows: list[dict[str, str]]) -> str | None:
    observations = []
    for row in rows:
        value = row.get("scraped_at", "").strip()
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
            observations.append((parsed, value))
        except ValueError:
            continue
    return max(observations, key=lambda item: item[0])[1] if observations else None


def get_saree_pricing_options() -> SareePricingOptionsResponse:
    """Return available style/material values and model evaluation for the UI."""
    metadata, all_rows = _require_saree_reference()
    rows = _saree_wholesale_rows(all_rows)
    if not rows:
        raise RuntimeError("No saree wholesale observations are available.")
    craft_styles = sorted(
        {row["craft_style"].strip() for row in rows if row.get("craft_style", "").strip()}
    )
    materials = sorted(
        {row["material"].strip() for row in rows if row.get("material", "").strip()}
    )
    if not craft_styles or not materials:
        raise RuntimeError("The cleaned saree dataset has no valid style/material values.")

    default_style, default_material = craft_styles[0], materials[0]
    for table_name in metadata.get("order", []):
        table = metadata.get("tables", {}).get(table_name, {})
        levels = table.get("levels", [])
        groups = table.get("groups", {})
        if len(levels) == 2 and groups:
            first_group = next(iter(groups))
            style, separator, material = first_group.partition("|")
            if separator:
                default_style, default_material = style, material
                break

    evaluation = metadata["evaluation"]
    group_eval = evaluation["group_median"]
    global_eval = evaluation["global_median"]
    return SareePricingOptionsResponse(
        craft_styles=craft_styles,
        materials=materials,
        default_craft_style=default_style,
        default_material=default_material,
        dataset_rows=int(metadata["rows"]),
        min_rows_recommended=int(metadata["min_rows_recommended"]),
        low_data_warning=bool(metadata["low_data_warning"]),
        labour_rate_inr_per_hour=float(metadata["labour_rate_inr_per_hour"]),
        selected_method=str(metadata["selected"]),
        group_median_mae_inr=float(group_eval["mae_inr"]),
        group_median_mape_pct=float(group_eval["mape_pct"]),
        global_median_mae_inr=float(global_eval["mae_inr"]),
        global_median_mape_pct=float(global_eval["mape_pct"]),
        source_label=_saree_source_label(metadata, rows),
    )


def _estimate_saree_group(
    metadata: dict[str, Any], craft_style: str, material: str
) -> tuple[dict[str, Any], str]:
    all_rows = metadata["all_rows"]
    if metadata.get("selected") != "global_median":
        for table_name in metadata.get("order", []):
            table = metadata.get("tables", {}).get(table_name, {})
            levels = table.get("levels", [])
            group_key = "|".join(
                {"craft_style": craft_style, "material": material}.get(level, "")
                for level in levels
            )
            group = table.get("groups", {}).get(group_key)
            if group:
                return group, f"{table_name.replace('|', ' / ')}: {group_key}"
    return all_rows, "all listings"


def _is_gi_tagged(row: dict[str, str]) -> bool:
    try:
        return float(row.get("gi_tagged", "0") or 0) == 1
    except ValueError:
        return False


def get_saree_price_reference(
    payload: SareePricingRequest,
) -> SareePricingResponse:
    """Estimate a wholesale reference from the trained AI_Model metadata."""
    metadata, all_rows = _require_saree_reference()
    rows = _saree_wholesale_rows(all_rows)
    if not rows:
        raise RuntimeError("No saree wholesale observations are available.")
    craft_style = payload.craft_style.strip()
    material = payload.material.strip()
    estimate, matched_group = _estimate_saree_group(metadata, craft_style, material)

    matching_gi_rows = [
        row
        for row in rows
        if row.get("craft_style", "").strip() == craft_style and _is_gi_tagged(row)
    ]
    gi_states = sorted(
        {
            row.get("state", "").strip()
            for row in matching_gi_rows
            if row.get("state", "").strip()
            and row.get("state", "").strip().lower() != "unknown"
        }
    )

    labour_rate = float(metadata["labour_rate_inr_per_hour"])
    labour_floor = (
        round(payload.labour_hours * labour_rate, 2)
        if payload.labour_hours is not None
        else None
    )
    evaluation = metadata["evaluation"]
    group_eval = evaluation["group_median"]
    global_eval = evaluation["global_median"]
    estimate_price = float(estimate["median"])

    return SareePricingResponse(
        estimated_price_inr=estimate_price,
        price_min_inr=float(estimate["p25"]),
        price_max_inr=float(estimate["p75"]),
        similar_listings=int(estimate["n"]),
        matched_group=matched_group,
        selected_method=str(metadata["selected"]),
        dataset_rows=int(metadata["rows"]),
        low_data_warning=bool(metadata["low_data_warning"]),
        gi_tagged_listings=len(matching_gi_rows),
        gi_states=gi_states,
        labour_hours=payload.labour_hours,
        labour_floor_inr=labour_floor,
        below_labour_floor=(
            estimate_price < labour_floor if labour_floor is not None else None
        ),
        labour_rate_inr_per_hour=labour_rate,
        group_median_mae_inr=float(group_eval["mae_inr"]),
        group_median_mape_pct=float(group_eval["mape_pct"]),
        global_median_mae_inr=float(global_eval["mae_inr"]),
        global_median_mape_pct=float(global_eval["mape_pct"]),
        source_label=_saree_source_label(metadata, rows),
        latest_observation_at=_latest_observation_at(rows),
        live_data=metadata.get("data_mode") == "live",
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _encode(req: PricingRequest) -> np.ndarray:
    """Convert request fields to the 6-feature array the model expects."""
    craft_id = CRAFT_ENCODING.get(req.craft_type.strip().lower(), -1)
    material_id = MATERIAL_ENCODING.get(req.material.strip().lower(), 14)
    length = float(req.length_cm or 15.0)
    width = float(req.width_cm or 15.0)
    height = float(req.height_cm or 15.0)
    weight = float(req.weight_g if req.weight_g is not None else (req.weight_grams or 500.0))
    return np.array([[
        float(craft_id),
        float(material_id),
        length,
        width,
        height,
        weight,
    ]])


def _predict_sync(features: np.ndarray) -> tuple[float, float]:
    """CPU-bound sklearn predict — must run inside asyncio.to_thread."""
    raw = float(_model.predict(features)[0])
    # Simple confidence heuristic: predictions in the common range are more reliable
    confidence = 0.85 if 100.0 <= raw <= 10000.0 else 0.55
    return raw, confidence


def _clamp(value: float) -> float:
    """Enforce hard INR bounds from config."""
    return round(max(settings.price_min, min(settings.price_max, value)), 2)


def calculate_labour_floor(labour_hours: float | None) -> float:
    """Use the saved prototype's configured labour rate, or its ₹300/hour default."""
    if labour_hours is None:
        return 0.0
    rate = float(
        (_saree_model or {}).get("labour_rate_inr_per_hour", 300)
    )
    return round(labour_hours * rate, 2)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
async def get_price_suggestion(req: PricingRequest) -> PricingResponse:
    """Return suggested price with min/max range and confidence score."""

    # --- Fallback path: no model available ---
    if _model is None:
        median = FALLBACK_MEDIANS.get(req.craft_type.strip().lower(), DEFAULT_MEDIAN)
        suggested = _clamp(median)
        p_min = _clamp(suggested * 0.70)
        p_max = _clamp(suggested * 1.40)
        logger.info("Pricing fallback for '{}': INR {}", req.craft_type, suggested)
        return PricingResponse(
            suggested_price=suggested,
            price_min=p_min,
            price_max=p_max,
            suggested_price_inr=suggested,
            price_min_inr=p_min,
            price_max_inr=p_max,
            confidence_score=0.40,
        )

    # --- Model path ---
    try:
        features = _encode(req)
        raw_price, confidence = await asyncio.to_thread(_predict_sync, features)
    except Exception as exc:
        logger.error("Prediction failed, falling back to median: {}", exc)
        median = FALLBACK_MEDIANS.get(req.craft_type.strip().lower(), DEFAULT_MEDIAN)
        raw_price = median
        confidence = 0.35

    suggested = _clamp(raw_price)
    p_min = _clamp(suggested * 0.75)
    p_max = _clamp(suggested * 1.35)
    return PricingResponse(
        suggested_price=suggested,
        price_min=p_min,
        price_max=p_max,
        suggested_price_inr=suggested,
        price_min_inr=p_min,
        price_max_inr=p_max,
        confidence_score=round(confidence, 2),
    )