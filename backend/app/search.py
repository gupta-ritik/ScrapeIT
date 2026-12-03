import asyncio
import logging
import re
from collections import OrderedDict
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from time import monotonic

from redis.asyncio import Redis
from redis.exceptions import RedisError

from .config import Settings
from .providers import Listing, Provider, registry
from .schemas import Category, Offer, Product, ProviderState, ProviderStatus, SearchQuery, SearchResult

logger = logging.getLogger(__name__)

KEYWORDS: dict[Category, set[str]] = {
    "electronics": {"phone", "smartphone", "iphone", "galaxy", "pixel", "headphones", "laptop", "sony"},
    "grocery": {"rice", "oats", "coffee", "milk", "groceries"},
    "books": {"book", "books", "habits"},
    "home": {"chair", "desk", "lamp", "furniture"},
    "beauty": {"sunscreen", "shampoo", "serum"},
    "fashion": {"shoes", "sneakers", "dress", "shirt"},
}
CATEGORY_RULES: dict[Category, tuple[str, ...]] = {
    "electronics": ("Electronics", "hardware", "brands"),
    "grocery": ("Grocery",), "books": ("Books",), "home": ("Home",),
    "fashion": ("Fashion", "Footwear"), "beauty": ("Beauty",),
}


def words(value: str) -> set[str]:
    normalized = re.sub(r"(?<=\d)(?=(?:gb|tb|ml|kg|hz|w|mm)\b)", " ", value.casefold())
    return set(re.findall(r"[^\W\d_]+|\d+[^\W\d_]*", normalized))


def category_of(query: SearchQuery) -> Category | None:
    if query.category:
        return query.category
    tokens = words(query.q)
    matches = [category for category, hints in KEYWORDS.items() if tokens & hints]
    return matches[0] if len(matches) == 1 else None


def rank(offer: Offer) -> tuple[bool, int]:
    return (offer.total_minor is None, offer.total_minor or 0)


class Search:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.providers = registry(settings)
        self.has_live_feeds = any(provider.source == "live" for provider in self.providers)
        self.limits = {provider.id: asyncio.Semaphore(2) for provider in self.providers}
        self.capacity = asyncio.Semaphore(8)
        self.failures: dict[str, tuple[int, float]] = {}
        self.cache: OrderedDict[str, tuple[float, SearchResult]] = OrderedDict()
        self.redis: Redis | None = (
            Redis.from_url(settings.redis_url, socket_timeout=0.4, socket_connect_timeout=0.4)
            if settings.redis_url else None
        )

    def status(self, provider: Provider, category: Category | None = None) -> ProviderStatus:
        state: ProviderState = (
            "disabled" if provider.source is None else "demo" if provider.source == "demo" else "approved"
        )
        if provider.source == "live" and category and not (
            provider.category in {"General marketplaces", "Additional candidates", "International"}
            or any(label in provider.category for label in CATEGORY_RULES[category])
        ):
            state = "not_selected"
        return ProviderStatus(
            id=provider.id, name=provider.name, state=state, category=provider.category,
        )

    async def fetch(
        self, provider: Provider, query: SearchQuery, product_ids: set[str] | None = None,
    ) -> tuple[ProviderStatus, list[tuple[Listing, Offer]]]:
        attempts, retry_after = self.failures.get(provider.id, (0, 0.0))
        if attempts >= 3 and monotonic() < retry_after:
            return self.status(provider).model_copy(update={"state": "error", "detail": "Provider temporarily paused"}), []
        if retry_after:
            self.failures.pop(provider.id, None)
        try:
            async with asyncio.timeout(self.settings.provider_timeout):
                async with self.limits[provider.id], self.capacity:
                    rows = await provider.listings()
            now = datetime.now(UTC)
            requested = words(query.q)
            matches = [
                (row, provider.offer(row, query, now)) for row in rows
                if row.currency == query.currency and (not query.category or row.category == query.category)
                and (product_ids is None or provider.identity(row) in product_ids)
                and (query.q == "Browse all" or (
                    requested and requested <= words(f"{row.name} {row.variant} {row.category}")
                ))
            ]
        except TimeoutError:
            self.record_failure(provider.id)
            return self.status(provider).model_copy(update={"state": "timeout", "detail": "Provider deadline exceeded"}), []
        except (ValueError, OSError) as error:
            self.record_failure(provider.id)
            logger.warning("Provider %s failed to load (%s)", provider.id, type(error).__name__)
            return self.status(provider).model_copy(update={"state": "error", "detail": "Provider data unavailable"}), []
        self.failures.pop(provider.id, None)
        status = self.status(provider)
        if provider.source == "live":
            status.state = "verified"
        return status, matches

    def record_failure(self, provider_id: str) -> None:
        attempts = self.failures.get(provider_id, (0, 0.0))[0] + 1
        self.failures[provider_id] = (attempts, monotonic() + 15 if attempts >= 3 else 0.0)

    def result(
        self, query: SearchQuery, category: Category | None, statuses: list[ProviderStatus],
        rows: list[tuple[Listing, Offer]], pending: bool,
    ) -> SearchResult:
        products: dict[tuple[str, str, str, str], Product] = {}
        seen: set[tuple[str, str]] = set()
        for row, offer in sorted(rows, key=lambda pair: (pair[1].provider, pair[1].id)):
            if query.in_stock and offer.availability != "in_stock":
                continue
            if query.max_price is not None and (offer.total_minor is None or offer.total_minor > query.max_price):
                continue
            identity = (offer.product_id, row.name.casefold(), row.variant.casefold(), row.category)
            if (offer.id, offer.product_id) in seen:
                continue
            seen.add((offer.id, offer.product_id))
            if identity not in products:
                products[identity] = Product(
                    id=offer.product_id, name=row.name, variant=row.variant, category=row.category, offers=[],
                )
            products[identity].offers.append(offer)
        items = list(products.values())
        for product in items:
            product.offers.sort(key=rank)
        if query.sort != "relevance":
            direction = -1 if query.sort == "price_desc" else 1
            items.sort(key=lambda product: (rank(product.offers[0])[0], direction * rank(product.offers[0])[1]))
        else:
            items.sort(key=lambda product: (product.name.casefold(), product.variant.casefold()))
        return SearchResult(
            query=query.q, category=category, providers=statuses, products=items[:100],
            partial=pending or any(status.state in {"timeout", "error"} for status in statuses),
        )

    async def stream(self, query: SearchQuery, product_ids: set[str] | None = None) -> AsyncIterator[SearchResult]:
        category = category_of(query)
        routed_query = query.model_copy(update={"category": category})
        statuses = {provider.id: self.status(provider, category) for provider in self.providers}
        selected = [p for p in self.providers if statuses[p.id].state in {"demo", "approved"}]
        for provider in selected:
            statuses[provider.id].state = "pending"
        tasks = [asyncio.create_task(self.fetch(p, routed_query, product_ids)) for p in selected]
        rows: list[tuple[Listing, Offer]] = []
        if not tasks:
            yield self.result(query, category, list(statuses.values()), rows, False)
            return
        try:
            for index, task in enumerate(asyncio.as_completed(tasks), 1):
                status, matches = await task
                statuses[status.id] = status
                rows.extend(matches)
                yield self.result(query, category, list(statuses.values()), rows, index < len(tasks))
        finally:
            for running in tasks:
                if not running.done():
                    running.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def run(self, query: SearchQuery, *, fresh: bool = False) -> SearchResult:
        key = f"scrapeit:v2:{int(self.settings.demo)}:{query.model_dump_json()}"
        cached = self.cache.get(key)
        if not fresh and not self.has_live_feeds:
            if cached and monotonic() < cached[0]:
                return cached[1]
            if self.redis is not None:
                try:
                    payload = await self.redis.get(key)
                    if payload:
                        return SearchResult.model_validate_json(payload)
                except (RedisError, ValueError):
                    logger.warning("Search cache read failed")
        async for snapshot in self.stream(query):
            result = snapshot
        if not result.partial and not self.has_live_feeds:
            ttl = self.settings.cache_seconds
            self.cache[key] = (monotonic() + ttl, result)
            self.cache.move_to_end(key)
            if len(self.cache) > 200:
                self.cache.popitem(last=False)
            if self.redis is not None:
                try:
                    await self.redis.setex(key, ttl, result.model_dump_json())
                except RedisError:
                    logger.warning("Search cache write failed")
        return result
