"""In-memory level-2 order book state for incremental WebSocket feeds."""

from datetime import datetime
from decimal import Decimal

from reverse_crypto.domain import (
    BookLevel,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)


class OrderBookState:
    def __init__(self) -> None:
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}

    def replace(
        self,
        bids: list[tuple[object, object]],
        asks: list[tuple[object, object]],
    ) -> None:
        self.bids.clear()
        self.asks.clear()
        self.apply(bids, asks)

    def apply(
        self,
        bids: list[tuple[object, object]],
        asks: list[tuple[object, object]],
    ) -> None:
        self._apply_side(self.bids, bids)
        self._apply_side(self.asks, asks)

    def snapshot(
        self,
        *,
        venue: Venue,
        symbol: MarketSymbol,
        depth: int,
        sequence: str | None = None,
        source_timestamp: datetime | None = None,
    ) -> OrderBookSnapshot:
        bids = sorted(self.bids.items(), reverse=True)[:depth]
        asks = sorted(self.asks.items())[:depth]
        return OrderBookSnapshot(
            venue=venue,
            symbol=symbol,
            bids=[BookLevel(price=price, quantity=quantity) for price, quantity in bids],
            asks=[BookLevel(price=price, quantity=quantity) for price, quantity in asks],
            sequence=sequence,
            source_timestamp=source_timestamp,
        )

    @staticmethod
    def _apply_side(
        side: dict[Decimal, Decimal], updates: list[tuple[object, object]]
    ) -> None:
        for raw_price, raw_quantity in updates:
            price = Decimal(str(raw_price))
            quantity = Decimal(str(raw_quantity))
            if quantity == 0:
                side.pop(price, None)
            elif quantity > 0:
                side[price] = quantity

