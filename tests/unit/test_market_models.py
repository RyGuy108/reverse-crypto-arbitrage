from decimal import Decimal

import pytest
from pydantic import ValidationError

from reverse_crypto.domain import BookLevel, MarketSymbol, OrderBookSnapshot, Venue


def test_order_book_sorts_levels_and_calculates_spread() -> None:
    snapshot = OrderBookSnapshot(
        venue=Venue.BINANCE,
        symbol=MarketSymbol(base="btc", quote="usdt"),
        bids=[BookLevel(price="99", quantity="2"), BookLevel(price="100", quantity="1")],
        asks=[BookLevel(price="102", quantity="1"), BookLevel(price="101", quantity="3")],
    )

    assert snapshot.symbol.canonical == "BTC-USDT"
    assert snapshot.best_bid == 100
    assert snapshot.best_ask == 101
    assert snapshot.mid_price == Decimal("100.5")
    assert snapshot.spread_bps.quantize(Decimal("0.01")) == Decimal("99.50")


def test_order_book_rejects_crossed_prices() -> None:
    with pytest.raises(ValidationError):
        OrderBookSnapshot(
            venue=Venue.KRAKEN,
            symbol=MarketSymbol(base="ETH", quote="USD"),
            bids=[BookLevel(price=101, quantity=1)],
            asks=[BookLevel(price=100, quantity=1)],
        )

