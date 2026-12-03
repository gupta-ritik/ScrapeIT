import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.analysis import analyze
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.providers import Provider
from backend.app.schemas import HistoryPoint, SearchQuery
from backend.app.search import Search
from backend.app.storage import Storage
from backend.app.worker import observe_once
from main import app as legacy_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(database_url=str(tmp_path / "test.sqlite3"))


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings)) as client:
        yield client


def test_legacy_search_uses_request_local_results():
    with legacy_app.test_client() as client:
        assert client.get("/").status_code == 200
        assert client.post("/", data={"u": " "}).status_code == 400
        first = client.post("/", data={"u": "iPhone 15"})
        second = client.post("/", data={"u": "basmati rice"})
        assert b"Apple iPhone 15" in first.data and b"Basmati Rice" not in first.data
        assert b"Basmati Rice" in second.data and b"Apple iPhone 15" not in second.data


def test_search_groups_exact_variants_and_reports_source(client: TestClient):
    response = client.get("/search", params={"q": " iPhone   15 ", "sort": "price_asc"})
    assert response.status_code == 200
    result = response.json()
    assert result["category"] == "electronics"
    assert [p["id"] for p in result["products"]] == ["iphone-15-128-black", "iphone-15-256-black"]
    for product in result["products"]:
        assert len(product["offers"]) == 2
        assert {offer["source"] for offer in product["offers"]} == {"demo"}
        assert all(offer["url"] is None for offer in product["offers"])
    assert len([status for status in result["providers"] if status["state"] == "disabled"]) == 176
    assert client.get("/search", params={"q": " "}).status_code == 422
    assert client.get("/search", params={"q": "a&?<script>"}).status_code == 200


@pytest.mark.parametrize("query", ["iphone17", "iPhone 17", "IPHONE-17"])
def test_iphone_17_catalog_search(client: TestClient, query: str):
    result = client.get("/search", params={"q": query}).json()
    assert result["category"] == "electronics"
    assert [product["id"] for product in result["products"]] == ["iphone-17-256-black", "iphone-17-512-black"]
    for product in result["products"]:
        assert product["offers"][0]["total_minor"] is None
        assert product["offers"][0]["source"] == "demo"
    specific = client.get("/search", params={"q": "iphone 17 256GB"}).json()
    assert [product["id"] for product in specific["products"]] == ["iphone-17-256-black"]
    assert client.get("/search", params={"q": "iphone17e"}).json()["products"] == []


def test_unknown_total_postal_and_currency(client: TestClient):
    rice = client.get("/search", params={"q": "basmati rice", "postal_code": "560001"}).json()
    assert [o["total_minor"] for o in rice["products"][0]["offers"]] == [18900, 21800]
    elsewhere = client.get("/search", params={"q": "basmati rice", "postal_code": "600001"}).json()
    assert elsewhere["products"][0]["offers"][1]["total_minor"] is None
    assert elsewhere["products"][0]["offers"][1]["availability"] == "out_of_stock"
    us = client.get("/search", params={"q": "sony headphones", "currency": "USD"}).json()
    assert [o["total_minor"] for o in us["products"][0]["offers"]] == [None, None]
    filtered = client.get("/search", params={"q": "sony headphones", "currency": "USD", "max_price": 50000})
    assert filtered.json()["products"] == []


def test_partial_results_on_timeout(settings: Settings, monkeypatch: pytest.MonkeyPatch):
    original = Provider.listings

    async def slow(self):
        if self.id == "demo-market":
            await asyncio.sleep(1)
        return await original(self)

    monkeypatch.setattr(Provider, "listings", slow)
    with TestClient(create_app(settings.model_copy(update={"provider_timeout": 0.15}))) as test:
        with test.stream("GET", "/search/stream", params={"q": "iPhone"}) as stream:
            snapshots = [json.loads(line) for line in stream.iter_lines()]
        assert len(snapshots) == 2
        assert snapshots[-1]["partial"]
        assert snapshots[-1]["products"]
        assert any(status["state"] == "timeout" for status in snapshots[-1]["providers"])


def sign_up(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/auth/register", json={"username": username, "password": "a-test-password"})
    assert response.status_code == 201, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_watch_history_logout_and_delete(client: TestClient, settings: Settings):
    assert client.get("/watchlist").status_code == 401
    account = sign_up(client, "shopper")
    other = sign_up(client, "separate")
    url = "/watchlist/iphone-15-128-black"
    assert client.put(url, json={"target_minor": 5000000}, headers=account).status_code == 200
    assert len(client.get("/watchlist", headers=account).json()) == 1
    assert client.get("/watchlist", headers=other).json() == []
    asyncio.run(observe_once(Search(settings), Storage(settings.database_url)))
    points = client.get("/products/iphone-15-128-black/history").json()
    assert len(points) == 2 and {point["source"] for point in points} == {"demo"}
    assert client.get("/alerts", headers=account).json() == []
    assert client.delete("/auth/account", headers=account).status_code == 204
    assert client.get("/watchlist", headers=account).status_code == 401
    assert client.post("/auth/logout", headers=other).status_code == 204
    assert client.get("/watchlist", headers=other).status_code == 401


def test_live_feed_validation_and_alerts(settings: Settings, tmp_path: Path):
    feed = tmp_path / "approved.json"
    config = tmp_path / "feeds.json"
    config.write_text(json.dumps([{
        "provider": "amazon-india", "approval_reference": "TEST-FIXTURE-ONLY",
        "domains": ["example.com"], "path": feed.name,
    }]), encoding="utf-8")
    settings = settings.model_copy(update={"feed_config": str(config), "demo": False})
    row = {
        "sku": "retailer-1", "product_id": "example-phone", "name": "Example Phone", "variant": "128 GB Black",
        "category": "electronics", "currency": "INR", "item_minor": 35000, "shipping_minor": 0,
        "tax_minor": 0, "availability": "in_stock", "observed_at": datetime.now(UTC).isoformat(),
        "url": "https://example.com/example-phone",
    }
    feed.write_text(json.dumps([row]), encoding="utf-8")
    with TestClient(create_app(settings)) as client:
        account = sign_up(client, "shopper")
        result = client.get("/search", params={"q": "example phone"}).json()
        product = result["products"][0]
        assert product["offers"][0]["url"] == row["url"]
        url = "/watchlist/" + product["id"]
        assert client.put(url, json={"target_minor": 40000}, headers=account).status_code == 200
        search, store = Search(settings), Storage(settings.database_url)
        asyncio.run(observe_once(search, store))
        asyncio.run(observe_once(search, store))
        inbox = client.get("/alerts", headers=account).json()
        assert len(inbox) == 1 and inbox[0]["total_minor"] == 35000
        assert client.post(f"/alerts/{inbox[0]['id']}/read", headers=account).status_code == 204
        assert client.get("/alerts", headers=account).json()[0]["read"] is True
        row["item_minor"] = 35900
        row["observed_at"] = datetime.now(UTC).isoformat()
        updated = feed.with_suffix(".pending")
        updated.write_text(json.dumps([row]), encoding="utf-8")
        updated.replace(feed)
        refreshed = client.get("/search", params={"q": "example phone"}).json()
        assert refreshed["products"][0]["offers"][0]["total_minor"] == 35900
        row["url"] = "https://example.com.attacker.invalid/example-phone"
        feed.write_text(json.dumps([row]), encoding="utf-8")
        result = client.get("/search", params={"q": "example phone", "sort": "price_desc"}).json()
        assert result["partial"] and result["products"] == []


def test_pricing_basket_and_assistant(client: TestClient):
    price = client.post("/pricing", json={
        "item_minor": 10000, "shipping_minor": 500, "tax_minor": 0,
        "coupon_minor": 1000, "coupon_minimum_minor": 9000, "card_eligible": True,
        "card_cashback_minor": 400, "card_minimum_minor": 9000,
    }).json()
    assert price["payable_minor"] == 9500 and price["effective_minor"] == 9100
    assert client.post("/pricing", json={"item_minor": 10000}).json()["payable_minor"] is None
    basket = client.post("/basket", json={"items": [{"product_id": "iphone-15-128-black", "quantity": 2}]}).json()
    assert basket["total_minor"] == 2 * 4899900
    assert client.post("/basket", json={"items": [{"product_id": "missing", "quantity": 1}]}).json()["total_minor"] is None
    answer = client.post("/assistant", json={"query": "iPhone 15", "budget_minor": 5000000}).json()
    assert answer["answer"].startswith("Demo example.")
    assert all(offer["total_minor"] <= 5000000 and offer["id"] for offer in answer["evidence"])
    assert not client.post("/assistant", json={"query": "never seen thing"}).json()["evidence"]


def test_forecast_needs_history_and_beats_baseline():
    today = datetime.now(UTC)
    history = [
        HistoryPoint(provider="approved", currency="INR", total_minor=5000 - index * 100,
                     observed_at=today - timedelta(days=14 - index), source="live")
        for index in range(15)
    ]
    assert analyze(history[:4], "approved", 3600).historical_median_minor is None
    assert analyze(history, "approved", 3600).next_day_estimate_minor == 3500
    assert analyze(history, "demo", 3600).next_day_estimate_minor is None


def test_concurrent_requests_keep_offers_separate(settings: Settings):
    async def run():
        search = Search(settings.model_copy(update={"provider_timeout": 5}))
        queries = ["iPhone 15", "basmati rice", "atomic habits", "does not exist"] * 10
        results = await asyncio.gather(*(search.run(SearchQuery(q=q)) for q in queries))
        for query, result in zip(queries, results, strict=True):
            assert not result.partial
            expected = {"iPhone 15": 2, "basmati rice": 1, "atomic habits": 1, "does not exist": 0}
            assert result.query == query and len(result.products) == expected[query]

    asyncio.run(run())
