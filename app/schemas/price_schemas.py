from pydantic import BaseModel


class PriceCompareRequest(BaseModel):
    product_query: str
    max_results_per_store: int = 3


class StorePriceItem(BaseModel):
    store: str
    title: str
    price: float
    currency: str = "INR"
    product_url: str


class PriceCompareResponse(BaseModel):
    product_query: str
    best_price: StorePriceItem | None
    prices: list[StorePriceItem]
