from collections.abc import AsyncIterator
from datetime import UTC, datetime

from reverse_crypto.domain import (
    BookLevel,
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)
from reverse_crypto.market import MarketDataService
from reverse_crypto.storage import Database


class FakeMarketAdapter:
    venue = Venue.COINBASE

    async def fetch_order_book(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> OrderBookSnapshot:
        return OrderBookSnapshot(
            venue=self.venue,
            symbol=symbol,
            bids=[BookLevel(price=100, quantity=1)],
            asks=[BookLevel(price=101, quantity=1)],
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
                volume=5,
            )
        ][:limit]

    async def stream_order_books(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> AsyncIterator[OrderBookSnapshot]:
        yield await self.fetch_order_book(symbol, depth=depth)


async def test_service_refreshes_and_reads_persisted_market_data() -> None:
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.create_schema()
    service = MarketDataService(database, {Venue.COINBASE: FakeMarketAdapter()})
    symbol = MarketSymbol(base="BTC", quote="USD")

    refreshed = await service.refresh_order_book(Venue.COINBASE, symbol)
    stored = await service.get_order_book(Venue.COINBASE, symbol, refresh=False)
    await service.refresh_candles(Venue.COINBASE, symbol, CandleInterval.ONE_HOUR)
    await service.refresh_candles(Venue.COINBASE, symbol, CandleInterval.ONE_HOUR)
    candles = await service.get_candles(
        Venue.COINBASE, symbol, CandleInterval.ONE_HOUR
    )

    assert stored == refreshed
    assert len(candles) == 1
    await database.close()

