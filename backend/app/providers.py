import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from .config import ROOT, Settings
from .schemas import Availability, Category, Currency, Offer, SearchQuery

KEY = r"^[a-z0-9][a-z0-9._-]{0,79}$"


class Listing(BaseModel):
    sku: str = Field(pattern=KEY)
    product_id: str | None = Field(default=None, pattern=KEY)
    name: str = Field(min_length=1, max_length=160)
    variant: str = Field(min_length=1, max_length=160)
    category: Category
    currency: Currency = "INR"
    item_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    shipping_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    tax_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    availability: Availability = "unknown"
    postal_codes: list[str] | None = None
    observed_at: datetime | None = None
    url: str | None = None


class FeedConfig(BaseModel):
    provider: str = Field(pattern=KEY)
    approval_reference: str = Field(min_length=1)
    domains: list[str] = Field(min_length=1)
    path: Path


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    category: str
    source: Literal["demo", "live"] | None = None
    path: Path | None = None
    domains: tuple[str, ...] = ()

    def identity(self, row: Listing) -> str:
        if not row.product_id:
            return f"{self.id}:{row.sku}"
        if self.source == "demo":
            return row.product_id
        signature = f"{row.name.casefold()}|{row.variant.casefold()}|{row.category}"
        suffix = hashlib.sha256(signature.encode()).hexdigest()[:20]
        return f"{row.product_id}:{suffix}"

    async def listings(self) -> list[Listing]:
        if self.path is None:
            return []
        path = self.path

        def read() -> list[Listing]:
            with path.open(encoding="utf-8") as file:
                data = json.loads(file.read(4_000_001))
            if not isinstance(data, list) or len(data) > 10_000:
                raise ValueError("The feed must contain up to 10,000 listings")
            return [Listing.model_validate(row) for row in data]

        return await asyncio.to_thread(read)

    def offer(self, row: Listing, query: SearchQuery, now: datetime) -> Offer:
        assert self.source is not None
        product_id = self.identity(row)
        url = None
        if self.source == "live":
            if row.observed_at is None or row.observed_at.utcoffset() is None or row.observed_at > now:
                raise ValueError("Live listings require a valid observation timestamp")
            if row.url:
                url_parts = urlsplit(row.url)
                if (
                    url_parts.scheme != "https" or url_parts.hostname not in self.domains
                    or url_parts.username is not None or url_parts.password is not None
                    or url_parts.port not in (None, 443) or any(char in row.url for char in "\\\r\n\t")
                ):
                    raise ValueError("Unapproved purchase URL")
                url = row.url

        availability = row.availability
        shipping = row.shipping_minor
        if row.postal_codes is not None and query.postal_code not in row.postal_codes:
            availability = "out_of_stock" if query.postal_code else "unknown"
            shipping = None
        total = None
        if row.item_minor is not None and shipping is not None and row.tax_minor is not None:
            total = row.item_minor + shipping + row.tax_minor
        observed = row.observed_at or datetime(2025, 1, 1, tzinfo=UTC)
        return Offer(
            id=f"{self.id}:{row.sku}", product_id=product_id, provider=self.id,
            seller=self.name, source=self.source, currency=row.currency, item_minor=row.item_minor,
            shipping_minor=shipping, tax_minor=row.tax_minor, total_minor=total,
            availability=availability, observed_at=observed,
            stale=self.source == "live" and now - observed > timedelta(days=1), url=url,
        )


def registry(settings: Settings) -> list[Provider]:
    providers: dict[str, Provider] = {}
    for line in (ROOT / "PLATFORMS.md").read_text(encoding="utf-8-sig").splitlines():
        if "Candidate / disabled" not in line:
            continue
        _, category, name, *_ = (part.strip() for part in line.split("|"))
        if category.startswith("Future service"):
            continue
        key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if key in providers:
            raise ValueError(f"Duplicate provider ID: {key}")
        providers[key] = Provider(key, name, category)
    if settings.feed_config:
        config_path = Path(settings.feed_config).resolve()
        rows = json.loads(config_path.read_text(encoding="utf-8"))
        for raw in rows:
            feed = FeedConfig.model_validate(raw)
            provider = providers.get(feed.provider)
            if provider is None or provider.source is not None:
                raise ValueError(f"Unknown or duplicate feed provider: {feed.provider}")
            providers[feed.provider] = Provider(
                provider.id, provider.name, provider.category, "live",
                config_path.parent / feed.path, tuple(domain.lower() for domain in feed.domains),
            )
    demo = [
        Provider(f"demo-{key}", name, "Demo catalog", "demo",
                 ROOT / "backend" / "fixtures" / f"{key}.json")
        for key, name in (("market", "Demo Market"), ("direct", "Demo Direct"))
    ]
    return (demo if settings.demo else []) + list(providers.values())
