"""Market-data orchestration and persistence."""

from collections.abc import Mapping
from datetime import datetime

import httpx

from reverse_crypto.domain import (
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)
from reverse_crypto.market.base import MarketDataAdapter, MarketDataError
from reverse_crypto.storage import Database, MarketDataRepository


class MarketDataService:
    def __init__(
        self, database: Database, adapters: Mapping[Venue, MarketDataAdapter]
    ) -> None:
        self.database = database
        self.adapters = dict(adapters)

    async def refresh_order_book(
        self, venue: Venue, symbol: MarketSymbol, *, depth: int = 20
    ) -> OrderBookSnapshot:
        try:
            snapshot = await self._adapter(venue).fetch_order_book(symbol, depth=depth)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise MarketDataError(f"failed to refresh {venue} order book") from error
        async with self.database.session() as session:
            await MarketDataRepository(session).save_snapshot(snapshot)
        return snapshot

    async def get_order_book(
        self,
        venue: Venue,
        symbol: MarketSymbol,
        *,
        depth: int = 20,
        refresh: bool = True,
    ) -> OrderBookSnapshot | None:
        if refresh:
            return await self.refresh_order_book(venue, symbol, depth=depth)
        async with self.database.session() as session:
            return await MarketDataRepository(session).latest_snapshot(venue, symbol)

    async def refresh_candles(
        self,
        venue: Venue,
        symbol: MarketSymbol,
        interval: CandleInterval,
        *,
        limit: int = 300,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[Candle]:
        try:
            candles = await self._adapter(venue).fetch_candles(
                symbol, interval, limit=limit, start=start, end=end
            )
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise MarketDataError(f"failed to refresh {venue} candles") from error
        async with self.database.session() as session:
            await MarketDataRepository(session).save_candles(candles)
        return candles

    async def get_candles(
        self,
        venue: Venue,
        symbol: MarketSymbol,
        interval: CandleInterval,
        *,
        limit: int = 300,
        refresh: bool = False,
    ) -> list[Candle]:
        if refresh:
            return await self.refresh_candles(venue, symbol, interval, limit=limit)
        async with self.database.session() as session:
            return await MarketDataRepository(session).list_candles(
                venue, symbol, interval, limit=limit
            )

    def _adapter(self, venue: Venue) -> MarketDataAdapter:
        try:
            return self.adapters[venue]
        except KeyError as error:
            raise MarketDataError(f"venue is not configured: {venue}") from error

