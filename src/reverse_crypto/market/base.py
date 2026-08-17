"""Common market-data adapter contracts."""

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Protocol

from reverse_crypto.domain import (
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)


class MarketDataError(RuntimeError):
    """A venue response could not be fetched or normalized."""


class MarketDataAdapter(Protocol):
    venue: Venue

    async def fetch_order_book(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> OrderBookSnapshot: ...

    async def fetch_candles(
        self,
        symbol: MarketSymbol,
        interval: CandleInterval,
        *,
        limit: int = 300,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[Candle]: ...

    def stream_order_books(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> AsyncIterator[OrderBookSnapshot]: ...

