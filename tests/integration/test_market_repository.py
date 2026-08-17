from datetime import UTC, datetime

from reverse_crypto.domain import (
    BookLevel,
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)
from reverse_crypto.storage import Database, MarketDataRepository


async def test_market_repository_round_trip() -> None:
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.create_schema()
    symbol = MarketSymbol(base="BTC", quote="USD")
    snapshot = OrderBookSnapshot(
        venue=Venue.COINBASE,
        symbol=symbol,
        bids=[BookLevel(price="60000", quantity="0.5")],
        asks=[BookLevel(price="60001", quantity="0.4")],
        sequence="42",
    )
    candle = Candle(
        venue=Venue.COINBASE,
        symbol=symbol,
        interval=CandleInterval.ONE_HOUR,
        opened_at=datetime(2026, 1, 1, tzinfo=UTC),
        open=60_000,
        high=61_000,
        low=59_500,
        close=60_500,
        volume=12,
    )

    async with database.session() as session:
        repository = MarketDataRepository(session)
        await repository.save_snapshot(snapshot)
        await repository.save_candles([candle])

    async with database.session() as session:
        repository = MarketDataRepository(session)
        loaded_snapshot = await repository.latest_snapshot(Venue.COINBASE, symbol)
        loaded_candles = await repository.list_candles(
            Venue.COINBASE, symbol, CandleInterval.ONE_HOUR
        )

    assert loaded_snapshot == snapshot
    assert loaded_candles == [candle]
    await database.close()

