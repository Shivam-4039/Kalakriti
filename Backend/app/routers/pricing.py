"""Pricing router — AI/ML dynamic pricing estimation for artisan catalog items."""

from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from PIL import Image

from app.models.artisan import Artisan
from app.config import settings
from app.routers.auth import get_current_artisan
from app.services.market_pricing_service import analyze_and_price
from app.schemas.pricing import (
    AnalyzeAndPriceResponse,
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
from app.utils.image import validate_and_normalize_image
from app.utils.logger import logger

router = APIRouter(prefix="/pricing", tags=["Dynamic Pricing"])
analyze_router = APIRouter(tags=["Dynamic Pricing"])


@analyze_router.post(
    "/analyze-and-price",
    response_model=AnalyzeAndPriceResponse,
    summary="Analyze an artisan product image and search live market references",
)
async def analyze_product_and_price(
    image: UploadFile = File(..., description="JPEG, PNG, or WEBP product image"),
    description: str = Form("", max_length=2000),
    labour_hours: float | None = Form(None, ge=0, le=2000),
    material_cost: float | None = Form(None, ge=0, le=10_000_000),
) -> AnalyzeAndPriceResponse:
    """Return live search references when configured, with a local cost-floor fallback."""
    allowed_types = {"image/jpeg", "image/png", "image/webp"}
    mime_type = (image.content_type or "").lower().split(";")[0].strip()
    if mime_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a JPEG, PNG, or WEBP image.",
        )

    image_bytes = await image.read(settings.max_image_upload_bytes + 1)
    if len(image_bytes) > settings.max_image_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds the {settings.max_image_upload_bytes}-byte limit.",
        )
    expected_formats = {
        "image/jpeg": "JPEG",
        "image/png": "PNG",
        "image/webp": "WEBP",
    }
    try:
        with Image.open(BytesIO(image_bytes)) as uploaded_image:
            original_format = uploaded_image.format
            if uploaded_image.width * uploaded_image.height > 40_000_000:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Image dimensions exceed the supported limit.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image is invalid or corrupted.",
        ) from exc
    if original_format != expected_formats[mime_type]:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Image content does not match its declared file type.",
        )

    try:
        normalized_bytes, detected_format = validate_and_normalize_image(
            image_bytes, image.filename or "product-image"
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    normalized_mime_type = {"JPEG": "image/jpeg", "PNG": "image/png"}.get(detected_format)
    if not normalized_mime_type:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Image format could not be normalized for analysis.",
        )

    try:
        return await analyze_and_price(
            image_bytes=normalized_bytes,
            mime_type=normalized_mime_type,
            description=description.strip(),
            labour_hours=labour_hours,
            material_cost_inr=material_cost,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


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