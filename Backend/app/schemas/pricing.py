# Kalakriti/Backend/app/schemas/pricing.py

from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


class SareePricingRequest(BaseModel):
    """Input for the cached saree wholesale reference estimator."""

    craft_style: str = Field(..., min_length=1, max_length=100)
    material: str = Field(..., min_length=1, max_length=100)
    labour_hours: Optional[float] = Field(default=None, ge=0)


class SareePricingOptionsResponse(BaseModel):
    """Dataset-backed input options and evaluation details for the demo UI."""

    craft_styles: list[str]
    materials: list[str]
    default_craft_style: str
    default_material: str
    dataset_rows: int
    min_rows_recommended: int
    low_data_warning: bool
    labour_rate_inr_per_hour: float
    selected_method: str
    group_median_mae_inr: float
    group_median_mape_pct: float
    global_median_mae_inr: float
    global_median_mape_pct: float
    source_label: str


class SareePricingResponse(BaseModel):
    """Price reference and traceable dataset context for a saree estimate."""

    estimated_price_inr: float
    price_min_inr: float
    price_max_inr: float
    similar_listings: int
    matched_group: str
    selected_method: str
    dataset_rows: int
    low_data_warning: bool
    gi_tagged_listings: int
    gi_states: list[str]
    labour_hours: Optional[float] = None
    labour_floor_inr: Optional[float] = None
    below_labour_floor: Optional[bool] = None
    labour_rate_inr_per_hour: float
    group_median_mae_inr: float
    group_median_mape_pct: float
    global_median_mae_inr: float
    global_median_mape_pct: float
    source_label: str
    latest_observation_at: Optional[str] = None
    live_data: bool = False


class DetectedProduct(BaseModel):
    name: str
    craft: str
    material: str


class ComparablePriceLink(BaseModel):
    title: str
    url: str
    source: str
    price_inr: Optional[float] = None


class MarketPriceReference(BaseModel):
    median_price_inr: Optional[float] = None
    range_min_inr: Optional[float] = None
    range_max_inr: Optional[float] = None
    comparable_links: list[ComparablePriceLink] = Field(default_factory=list)
    message: Optional[str] = None


class GIReference(BaseModel):
    gi_tag_name: Optional[str] = None
    state_origin: Optional[str] = None
    confidence: float


class AnalyzeAndPriceResponse(BaseModel):
    status: Literal["live", "partial", "fallback"]
    message: str
    missing_env: list[str] = Field(default_factory=list)
    detected_product: Optional[DetectedProduct] = None
    gi_match: Optional[GIReference] = None
    wholesale_reference: MarketPriceReference
    retail_reference: MarketPriceReference
    labour_hours: Optional[float] = None
    material_cost_inr: Optional[float] = None
    labour_floor_inr: float
    minimum_cost_floor_inr: float
    fallback_estimate_inr: float
    recommended_fair_price_inr: float
    last_updated: str
    market_data_cached: bool = False


class PricingRequest(BaseModel):
    """Input features required by the Gradient Boosting pricing model."""

    craft_type: str = Field(
        ..., min_length=2, max_length=100, examples=["Ikat Weaving"]
    )
    material: str = Field(
        ..., min_length=2, max_length=100, examples=["Mulberry Silk"]
    )
    length_cm: Optional[float] = Field(default=None, gt=0, examples=[550.0])
    width_cm: Optional[float] = Field(default=None, gt=0, examples=[115.0])
    height_cm: Optional[float] = Field(default=None, gt=0, examples=[10.0])
    weight_grams: Optional[int] = Field(default=None, gt=0, examples=[600])
    weight_g: Optional[float] = Field(default=None, gt=0, examples=[600.0])
    artisan_expected_price_inr: Optional[float] = Field(
        default=None, gt=0, examples=[4000.0]
    )

    @model_validator(mode="after")
    def populate_weights(self) -> "PricingRequest":
        if self.weight_g is None and self.weight_grams is not None:
            self.weight_g = float(self.weight_grams)
        elif self.weight_grams is None and self.weight_g is not None:
            self.weight_grams = int(self.weight_g)
        return self


class PricingResponse(BaseModel):
    """Suggested price and bounds calculated by scikit-learn regressor."""

    suggested_price: float = Field(
        ..., description="Point prediction in INR"
    )
    price_min: float = Field(
        ..., description="Recommended minimum price (-15% to -25% of suggested)"
    )
    price_max: float = Field(
        ..., description="Recommended maximum price (+20% to +35% of suggested)"
    )
    suggested_price_inr: Optional[float] = Field(
        default=None, description="Point prediction from Gradient Boosting Regressor"
    )
    price_min_inr: Optional[float] = Field(
        default=None, description="Recommended minimum price in INR"
    )
    price_max_inr: Optional[float] = Field(
        default=None, description="Recommended maximum price in INR"
    )
    confidence_score: float = Field(
        ..., ge=0.0, le=1.0, description="Model confidence based on feature completeness"
    )
    pricing_factors: list[str] = Field(
        default_factory=list,
        description="Key factors influencing the price (e.g., 'Pure Silk Premium', 'Complex Ikat Weave')",
    )

    @model_validator(mode="after")
    def sync_inr_fields(self) -> "PricingResponse":
        if self.suggested_price_inr is None:
            self.suggested_price_inr = self.suggested_price
        if self.price_min_inr is None:
            self.price_min_inr = self.price_min
        if self.price_max_inr is None:
            self.price_max_inr = self.price_max
        return self