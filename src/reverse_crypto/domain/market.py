"""Venue-neutral market-data models using exact decimal arithmetic."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator, model_validator

from reverse_crypto.domain.events import SYMBOL_PATTERN


class Venue(StrEnum):
    BINANCE = "binance"
    COINBASE = "coinbase"
    KRAKEN = "kraken"


class CandleInterval(StrEnum):
    ONE_MINUTE = "1m"
    FIVE_MINUTES = "5m"
    FIFTEEN_MINUTES = "15m"
    ONE_HOUR = "1h"
    SIX_HOURS = "6h"
    ONE_DAY = "1d"


class MarketSymbol(BaseModel):
    base: str
    quote: str

    @field_validator("base", "quote")
    @classmethod
    def normalize_asset(cls, value: str) -> str:
        symbol = value.strip().upper()
        if not SYMBOL_PATTERN.fullmatch(symbol):
            raise ValueError("invalid market asset symbol")
        return symbol

    @model_validator(mode="after")
    def distinct_assets(self) -> MarketSymbol:
        if self.base == self.quote:
            raise ValueError("market base and quote assets must differ")
        return self

    @property
    def canonical(self) -> str:
        return f"{self.base}-{self.quote}"


class BookLevel(BaseModel):
    price: Decimal = Field(gt=0)
    quantity: Decimal = Field(gt=0)


class OrderBookSnapshot(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    venue: Venue
    symbol: MarketSymbol
    bids: list[BookLevel] = Field(min_length=1)
    asks: list[BookLevel] = Field(min_length=1)
    sequence: str | None = None
    source_timestamp: datetime | None = None
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("bids")
    @classmethod
    def sort_bids(cls, levels: list[BookLevel]) -> list[BookLevel]:
        return sorted(levels, key=lambda level: level.price, reverse=True)

    @field_validator("asks")
    @classmethod
    def sort_asks(cls, levels: list[BookLevel]) -> list[BookLevel]:
        return sorted(levels, key=lambda level: level.price)

    @model_validator(mode="after")
    def reject_crossed_book(self) -> OrderBookSnapshot:
        if self.best_bid >= self.best_ask:
            raise ValueError("order book is locked or crossed")
        return self

    @property
    def best_bid(self) -> Decimal:
        return self.bids[0].price

    @property
    def best_ask(self) -> Decimal:
        return self.asks[0].price

    @property
    def mid_price(self) -> Decimal:
        return (self.best_bid + self.best_ask) / 2

    @property
    def spread_bps(self) -> Decimal:
        return (self.best_ask - self.best_bid) / self.mid_price * Decimal(10_000)


class Candle(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    venue: Venue
    symbol: MarketSymbol
    interval: CandleInterval
    opened_at: datetime
    open: Decimal = Field(gt=0)
    high: Decimal = Field(gt=0)
    low: Decimal = Field(gt=0)
    close: Decimal = Field(gt=0)
    volume: Decimal = Field(ge=0)
    trade_count: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_ohlc_range(self) -> Candle:
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError("OHLC values fall outside the candle range")
        if self.low > self.high:
            raise ValueError("candle low cannot exceed high")
        return self
