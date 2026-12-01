from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Currency = Literal["INR", "USD"]
Category = Literal["electronics", "grocery", "books", "home", "fashion", "beauty"]
Availability = Literal["in_stock", "out_of_stock", "unknown"]
ProviderState = Literal[
    "demo", "disabled", "approved", "verified", "pending", "timeout", "error", "not_selected",
]


class SearchQuery(BaseModel):
    q: str = Field(min_length=2, max_length=120)
    category: Category | None = None
    currency: Currency = "INR"
    postal_code: str | None = Field(default=None, pattern=r"^[0-9]{5,6}$")
    max_price: int | None = Field(default=None, ge=0, le=100_000_000)
    sort: Literal["relevance", "price_asc", "price_desc"] = "relevance"
    in_stock: bool = False

    @field_validator("q", mode="before")
    @classmethod
    def normalize(cls, value: object) -> object:
        return " ".join(value.split()) if isinstance(value, str) else value


class Offer(BaseModel):
    id: str
    product_id: str
    provider: str
    seller: str
    source: Literal["demo", "live"]
    currency: Currency
    item_minor: int | None = Field(default=None, ge=0)
    shipping_minor: int | None = Field(default=None, ge=0)
    tax_minor: int | None = Field(default=None, ge=0)
    total_minor: int | None = Field(default=None, ge=0)
    availability: Availability = "unknown"
    observed_at: datetime
    stale: bool
    url: str | None = None


class Product(BaseModel):
    id: str
    name: str
    variant: str
    category: Category
    offers: list[Offer]


class ProviderStatus(BaseModel):
    id: str
    name: str
    state: ProviderState
    category: str
    detail: str | None = None


class SearchResult(BaseModel):
    query: str
    category: Category | None
    products: list[Product]
    providers: list[ProviderStatus]
    partial: bool


class AccountInput(BaseModel):
    username: str = Field(min_length=3, max_length=48, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(min_length=12, max_length=128)


class AccountSession(BaseModel):
    username: str
    token: str
    expires_at: datetime


class WatchInput(BaseModel):
    currency: Currency = "INR"
    target_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    alerts_enabled: bool = True


class Watch(WatchInput):
    product_id: str
    name: str


class HistoryPoint(BaseModel):
    provider: str
    currency: Currency
    total_minor: int
    observed_at: datetime
    source: Literal["demo", "live"]


class PriceAnalysis(BaseModel):
    sample_days: int
    historical_median_minor: int | None = None
    difference_minor: int | None = None
    next_day_estimate_minor: int | None = None
    backtest_mae_minor: int | None = None
    forecast_for: date | None = None


class DiscountInput(BaseModel):
    item_minor: int = Field(ge=0, le=100_000_000)
    currency: Currency = "INR"
    shipping_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    tax_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    coupon_minor: int = Field(default=0, ge=0, le=100_000_000)
    coupon_minimum_minor: int = Field(default=0, ge=0, le=100_000_000)
    card_cashback_minor: int = Field(default=0, ge=0, le=100_000_000)
    card_eligible: bool = False
    card_minimum_minor: int = Field(default=0, ge=0, le=100_000_000)


class DiscountResult(BaseModel):
    currency: Currency
    applied_coupon_minor: int
    cashback_minor: int | None
    payable_minor: int | None
    effective_minor: int | None


class BasketLine(BaseModel):
    product_id: str
    quantity: int = Field(ge=1, le=20)


class BasketInput(BaseModel):
    currency: Currency = "INR"
    items: list[BasketLine] = Field(min_length=1, max_length=20)


class BasketResult(BaseModel):
    currency: Currency
    total_minor: int | None
    offers: dict[str, Offer]
    unavailable: list[str]


class AssistantInput(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    budget_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    currency: Currency = "INR"


class AssistantResult(BaseModel):
    answer: str
    evidence: list[Offer]


class Alert(BaseModel):
    id: str
    product_id: str
    currency: Currency
    total_minor: int
    created_at: datetime
    read: bool
