import asyncio
import logging

from .config import Settings
from .schemas import Currency, Offer, SearchQuery
from .search import Search
from .storage import Storage

logger = logging.getLogger(__name__)


async def observe_once(search: Search, storage: Storage) -> int:
    offers: list[Offer] = []
    complete = True
    currencies: tuple[Currency, ...] = ("INR", "USD")
    for currency in currencies:
        query = SearchQuery(q="Browse all", currency=currency)
        providers = [provider for provider in search.providers if provider.source]
        for status, rows in await asyncio.gather(*(search.fetch(p, query) for p in providers)):
            complete &= status.state not in {"error", "timeout"}
            offers.extend(offer for _, offer in rows)
    await asyncio.to_thread(storage.observe, offers)
    if complete:
        await asyncio.to_thread(storage.check_alerts, offers)
    return len(offers)


async def run(once: bool) -> None:
    settings = Settings.from_env()
    storage = Storage(settings.database_url)
    search = Search(settings)
    await asyncio.to_thread(storage.migrate)
    try:
        while True:
            try:
                count = await observe_once(search, storage)
                logger.info("Processed %s offer records", count)
            except Exception:
                logger.exception("Observation job failed")
                if once:
                    raise
            if once:
                break
            await asyncio.sleep(settings.worker_interval)
    finally:
        if search.redis is not None:
            await search.redis.aclose()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run ScrapeIT price observation and alert jobs.")
    parser.add_argument("--once", action="store_true")
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(parser.parse_args().once))
