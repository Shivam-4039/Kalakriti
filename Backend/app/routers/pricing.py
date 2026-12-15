"""Pricing router — AI/ML dynamic pricing estimation for artisan catalog items."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.models.artisan import Artisan
from app.routers.auth import get_current_artisan
from app.schemas.pricing import (
    PricingRequest,
    PricingResponse,
    SareePricingOptionsResponse,
    SareePricingRequest,
    SareePricingResponse,
)
from app.services.pricing_service import (
    get_price_suggestion,
    get_saree_price_reference,
    get_saree_pricing_options,
)
from app.utils.logger import logger

router = APIRouter(prefix="/pricing", tags=["Dynamic Pricing"])


@router.get(
    "/saree/options",
    response_model=SareePricingOptionsResponse,
    summary="Get input options for the saree wholesale reference",
)
async def saree_pricing_options() -> SareePricingOptionsResponse:
    """Provide available input values and evaluation metrics from the AI_Model dataset."""
    try:
        return get_saree_pricing_options()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post(
    "/saree/estimate",
    response_model=SareePricingResponse,
    status_code=status.HTTP_200_OK,
    summary="Estimate a cached IndiaMART saree wholesale reference",
)
async def estimate_saree_price(
    payload: SareePricingRequest,
) -> SareePricingResponse:
    """Return a read-only estimate from the trained saree median estimator."""
    try:
        return get_saree_price_reference(payload)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post(
    "/estimate",
    response_model=PricingResponse,
    status_code=status.HTTP_200_OK,
    summary="Estimate competitive price range using ML",
)
async def estimate_price(
    payload: PricingRequest,
    artisan: Artisan = Depends(get_current_artisan),
) -> PricingResponse:
    """
    Predict fair market price using GradientBoostingRegressor.
    Takes craft type, material, dimensions, and weight.
    Returns suggested price, min/max price bracket, and confidence score.
    """
    logger.info(
        "Pricing calculation requested by artisan {}: craft='{}', material='{}', weight={}g",
        artisan.id,
        payload.craft_type,
        payload.material,
        payload.weight_g,
    )

    pricing_result = await get_price_suggestion(payload)

    logger.info(
        "Pricing prediction completed: Suggested INR {} [{} - {}] (Conf: {})",
        pricing_result.suggested_price,
        pricing_result.price_min,
        pricing_result.price_max,
        pricing_result.confidence_score,
    )

    return pricing_result