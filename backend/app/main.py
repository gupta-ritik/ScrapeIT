import asyncio
import logging
import secrets
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import monotonic
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .analysis import analyze
from .assistant import build_assistant
from .config import Settings
from .pricing import effective_price
from .schemas import (
    AccountInput,
    AccountSession,
    Alert,
    AssistantInput,
    AssistantResult,
    BasketInput,
    BasketResult,
    Currency,
    DiscountInput,
    DiscountResult,
    HistoryPoint,
    Offer,
    PriceAnalysis,
    Product,
    ProviderStatus,
    SearchQuery,
    SearchResult,
    Watch,
    WatchInput,
)
from .search import Search, rank
from .storage import Storage

logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    storage = Storage(settings.database_url)
    search = Search(settings)
    assistant = build_assistant(search)
    attempt_windows: OrderedDict[str, tuple[float, int]] = OrderedDict()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await asyncio.to_thread(storage.migrate)
        try:
            yield
        finally:
            if search.redis is not None:
                await search.redis.aclose()

    api = FastAPI(title="ScrapeIT", version="2.0.0", lifespan=lifespan)
    api.add_middleware(
        CORSMiddleware, allow_origins=settings.web_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"], expose_headers=["X-Request-ID"],
    )

    @api.middleware("http")
    async def request_id(request: Request, call_next):
        identifier = secrets.token_hex(12)
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Request failed", extra={"request_id": identifier})
            response = JSONResponse({"detail": "The service could not complete this request."}, status_code=500)
        response.headers["X-Request-ID"] = identifier
        if request.url.path.startswith(("/auth", "/watchlist", "/alerts")):
            response.headers["Cache-Control"] = "no-store"
        return response

    async def limit_auth(request: Request) -> None:
        key = request.client.host if request.client else "unknown"
        now = monotonic()
        expires, attempts = attempt_windows.get(key, (now + 60, 0))
        if expires <= now:
            expires, attempts = now + 60, 0
        if attempts >= 12:
            raise HTTPException(429, "Too many sign-in attempts. Try again in a minute.")
        attempt_windows[key] = (expires, attempts + 1)
        attempt_windows.move_to_end(key)
        if len(attempt_windows) > 4096:
            attempt_windows.popitem(last=False)

    async def account(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> str:
        if credentials and len(credentials.credentials) <= 128:
            username = await asyncio.to_thread(storage.authenticate, credentials.credentials)
            if username:
                return username
        raise HTTPException(401, "Sign in to continue", headers={"WWW-Authenticate": "Bearer"})

    User = Annotated[str, Depends(account)]

    async def product_catalog(currency: Currency, product_ids: set[str]) -> SearchResult:
        query = SearchQuery(q="Browse all", currency=currency)
        async for snapshot in search.stream(query, product_ids=product_ids):
            result = snapshot
        return result

    async def product_detail(currency: Currency, product_id: str) -> Product:
        result = await product_catalog(currency, {product_id})
        if len(result.products) == 1:
            return result.products[0]
        if result.partial:
            raise HTTPException(503, "A provider is unavailable. Try again shortly.")
        raise HTTPException(404, "Product unavailable for this currency")

    @api.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @api.get("/providers")
    async def providers() -> list[ProviderStatus]:
        return [search.status(provider) for provider in search.providers]

    @api.get("/search")
    async def find(query: Annotated[SearchQuery, Query()]) -> SearchResult:
        return await search.run(query)

    @api.get("/search/stream")
    async def stream(query: Annotated[SearchQuery, Query()]) -> StreamingResponse:
        async def packets() -> AsyncIterator[str]:
            async for result in search.stream(query):
                yield result.model_dump_json() + "\n"
        return StreamingResponse(
            packets(), media_type="application/x-ndjson",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @api.get("/products/{product_id}")
    async def product(product_id: str, currency: Currency = "INR") -> Product:
        return await product_detail(currency, product_id)

    @api.get("/products/{product_id}/history")
    async def history(product_id: str, currency: Currency = "INR") -> list[HistoryPoint]:
        return await asyncio.to_thread(storage.history, product_id, currency)

    @api.get("/products/{product_id}/analysis")
    async def price_analysis(product_id: str, provider: str, currency: Currency = "INR") -> PriceAnalysis:
        selected = await product_detail(currency, product_id)
        current = [offer.total_minor for offer in selected.offers if offer.provider == provider
                   and offer.source == "live" and not offer.stale and offer.total_minor is not None
                   and offer.availability == "in_stock"]
        if not current:
            return PriceAnalysis(sample_days=0)
        points = await asyncio.to_thread(storage.history, product_id, currency)
        return analyze(points, provider, min(current))

    @api.post("/auth/register", status_code=201, dependencies=[Depends(limit_auth)])
    async def register(body: AccountInput) -> AccountSession:
        result = await asyncio.to_thread(storage.register, body.username.lower(), body.password)
        if result is None:
            raise HTTPException(409, "This username is already taken")
        return result

    @api.post("/auth/login", dependencies=[Depends(limit_auth)])
    async def login(body: AccountInput) -> AccountSession:
        result = await asyncio.to_thread(storage.login, body.username.lower(), body.password)
        if result is None:
            raise HTTPException(401, "Invalid username or password")
        return result

    @api.post("/auth/logout", status_code=204)
    async def logout(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Response:
        if credentials:
            await asyncio.to_thread(storage.logout, credentials.credentials)
        return Response(status_code=204)

    @api.delete("/auth/account", status_code=204)
    async def delete_account(username: User) -> Response:
        await asyncio.to_thread(storage.delete_account, username)
        return Response(status_code=204)

    @api.get("/watchlist")
    async def watchlist(username: User) -> list[Watch]:
        return await asyncio.to_thread(storage.watchlist, username)

    @api.put("/watchlist/{product_id}")
    async def save(product_id: str, body: WatchInput, username: User) -> Watch:
        existing = await asyncio.to_thread(storage.watchlist, username)
        for watch in existing:
            if watch.product_id == product_id and watch.currency == body.currency:
                return await asyncio.to_thread(storage.save, username, product_id, watch.name, body)
        selected = await product_detail(body.currency, product_id)
        return await asyncio.to_thread(storage.save, username, product_id, selected.name, body)

    @api.delete("/watchlist/{product_id}", status_code=204)
    async def remove(product_id: str, username: User, currency: Currency = "INR") -> Response:
        await asyncio.to_thread(storage.remove, username, product_id, currency)
        return Response(status_code=204)

    @api.get("/alerts")
    async def alerts(username: User) -> list[Alert]:
        return await asyncio.to_thread(storage.alerts, username)

    @api.post("/alerts/{alert_id}/read", status_code=204)
    async def mark_read(alert_id: str, username: User) -> Response:
        if not await asyncio.to_thread(storage.mark_read, username, alert_id):
            raise HTTPException(404, "Alert not found")
        return Response(status_code=204)

    @api.post("/pricing")
    async def pricing(body: DiscountInput) -> DiscountResult:
        return effective_price(body)

    @api.post("/basket")
    async def basket(body: BasketInput) -> BasketResult:
        offers: dict[str, Offer] = {}
        unavailable: list[str] = []
        ids = {item.product_id for item in body.items}
        if len(ids) != len(body.items):
            raise HTTPException(422, "Combine repeated products into one basket line")
        result = await product_catalog(body.currency, ids)
        if result.partial:
            raise HTTPException(503, "Some providers are unavailable. Try comparing this basket again shortly.")
        products = {item.id: item for item in result.products}
        sources = {offer.source for product in products.values() for offer in product.offers}
        if len(sources) > 1:
            raise HTTPException(422, "Compare demo and live products in separate baskets")
        total = 0
        for item in body.items:
            selected = products.get(item.product_id)
            if selected is None:
                unavailable.append(item.product_id)
                continue
            eligible = [
                offer for offer in selected.offers if offer.availability == "in_stock"
                and not offer.stale and offer.total_minor is not None
            ]
            if not eligible:
                unavailable.append(item.product_id)
                continue
            best = min(eligible, key=rank)
            assert best.total_minor is not None
            offers[item.product_id] = best
            total += best.total_minor * item.quantity
        return BasketResult(
            currency=body.currency, total_minor=None if unavailable else total,
            unavailable=unavailable, offers=offers,
        )

    @api.post("/assistant")
    async def advise(body: AssistantInput) -> AssistantResult:
        result = await assistant.ainvoke({"request": body})
        return AssistantResult.model_validate(result["output"])

    return api


app = create_app()
