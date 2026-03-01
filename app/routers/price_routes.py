from fastapi import APIRouter

from app.schemas.price_schemas import PriceCompareRequest, PriceCompareResponse, StorePriceItem
from app.services.price_service import compare_prices


price_router = APIRouter(prefix="/prices", tags=["prices"])


@price_router.post("/compare", response_model=PriceCompareResponse)
async def compare_product_prices(request: PriceCompareRequest) -> PriceCompareResponse:
    raw_prices = await compare_prices(
        product_query=request.product_query,
        max_results_per_store=request.max_results_per_store,
    )
    normalized_prices = [StorePriceItem(**price_item) for price_item in raw_prices]
    best_price = normalized_prices[0] if normalized_prices else None
    return PriceCompareResponse(
        product_query=request.product_query,
        best_price=best_price,
        prices=normalized_prices,
    )
