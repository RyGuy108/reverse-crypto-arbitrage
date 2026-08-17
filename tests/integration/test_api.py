from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx

from reverse_crypto.api import create_app
from reverse_crypto.config import Settings
from reverse_crypto.domain import (
    BookLevel,
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)


class ApiFakeAdapter:
    venue = Venue.COINBASE

    async def fetch_order_book(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> OrderBookSnapshot:
        return OrderBookSnapshot(
            venue=self.venue,
            symbol=symbol,
            bids=[BookLevel(price=100, quantity=2)],
            asks=[BookLevel(price=101, quantity=3)],
        )

    async def fetch_candles(
        self,
        symbol: MarketSymbol,
        interval: CandleInterval,
        *,
        limit: int = 300,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[Candle]:
        return [
            Candle(
                venue=self.venue,
                symbol=symbol,
                interval=interval,
                opened_at=datetime(2026, 1, 1, tzinfo=UTC),
                open=100,
                high=102,
                low=99,
                close=101,
                volume=10,
            )
        ]

    async def stream_order_books(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> AsyncIterator[OrderBookSnapshot]:
        yield await self.fetch_order_book(symbol, depth=depth)


async def test_api_health_and_market_endpoints() -> None:
    settings = Settings(
        _env_file=None,
        database_url="sqlite+aiosqlite:///:memory:",
        environment="test",
    )
    application = create_app(
        settings=settings, adapters={Venue.COINBASE: ApiFakeAdapter()}
    )

    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/health")
            venues = await client.get("/v1/venues")
            book = await client.get("/v1/markets/coinbase/BTC/USD/order-book")
            refreshed = await client.get(
                "/v1/markets/coinbase/BTC/USD/candles",
                params={"interval": "1h", "refresh": "true"},
            )
            stored = await client.get(
                "/v1/markets/coinbase/BTC/USD/candles", params={"interval": "1h"}
            )

    assert health.json() == {"status": "ok", "environment": "test"}
    assert venues.json() == ["coinbase"]
    assert book.json()["bids"][0]["price"] == "100"
    assert len(refreshed.json()) == 1
    assert len(stored.json()) == 1

