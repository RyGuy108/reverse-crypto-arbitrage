"""Coinbase Advanced Trade public REST and WebSocket market data."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
from websockets.asyncio.client import connect

from reverse_crypto.domain import (
    BookLevel,
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)
from reverse_crypto.market.state import OrderBookState

COINBASE_INTERVALS = {
    CandleInterval.ONE_MINUTE: "ONE_MINUTE",
    CandleInterval.FIVE_MINUTES: "FIVE_MINUTE",
    CandleInterval.FIFTEEN_MINUTES: "FIFTEEN_MINUTE",
    CandleInterval.ONE_HOUR: "ONE_HOUR",
    CandleInterval.SIX_HOURS: "SIX_HOUR",
    CandleInterval.ONE_DAY: "ONE_DAY",
}


class CoinbaseMarketData:
    venue = Venue.COINBASE
    rest_url = "https://api.coinbase.com/api/v3/brokerage"
    websocket_url = "wss://advanced-trade-ws.coinbase.com"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def fetch_order_book(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> OrderBookSnapshot:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.get(
                f"{self.rest_url}/market/product_book",
                params={"product_id": symbol.canonical, "limit": depth},
                headers={"cache-control": "no-cache"},
            )
            response.raise_for_status()
            return self.parse_order_book(response.json(), symbol)
        finally:
            if owns_client:
                await client.aclose()

    async def fetch_candles(
        self,
        symbol: MarketSymbol,
        interval: CandleInterval,
        *,
        limit: int = 300,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[Candle]:
        params: dict[str, str | int | float | bool | None] = {
            "granularity": COINBASE_INTERVALS[interval],
            "limit": min(limit, 350),
        }
        if start:
            params["start"] = int(start.timestamp())
        if end:
            params["end"] = int(end.timestamp())
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.get(
                f"{self.rest_url}/market/products/{symbol.canonical}/candles",
                params=params,
                headers={"cache-control": "no-cache"},
            )
            response.raise_for_status()
            return self.parse_candles(response.json(), symbol, interval)
        finally:
            if owns_client:
                await client.aclose()

    async def stream_order_books(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> AsyncIterator[OrderBookSnapshot]:
        state = OrderBookState()
        async with connect(self.websocket_url, ping_interval=20) as websocket:
            await websocket.send(
                json.dumps(
                    {"type": "subscribe", "product_ids": [symbol.canonical], "channel": "level2"}
                )
            )
            await websocket.send(json.dumps({"type": "subscribe", "channel": "heartbeats"}))
            async for raw_message in websocket:
                payload = json.loads(raw_message)
                if payload.get("channel") != "l2_data":
                    continue
                for event in payload.get("events", []):
                    bids, asks = self._coinbase_updates(event.get("updates", []))
                    if event.get("type") == "snapshot":
                        state.replace(bids, asks)
                    else:
                        state.apply(bids, asks)
                if state.bids and state.asks:
                    yield state.snapshot(
                        venue=self.venue,
                        symbol=symbol,
                        depth=depth,
                        sequence=str(payload.get("sequence_num", "")) or None,
                        source_timestamp=self._parse_time(payload.get("timestamp")),
                    )

    @classmethod
    def parse_order_book(
        cls, payload: dict[str, Any], symbol: MarketSymbol
    ) -> OrderBookSnapshot:
        book = payload["pricebook"]
        return OrderBookSnapshot(
            venue=cls.venue,
            symbol=symbol,
            bids=[
                BookLevel(price=level["price"], quantity=level["size"])
                for level in book["bids"]
            ],
            asks=[
                BookLevel(price=level["price"], quantity=level["size"])
                for level in book["asks"]
            ],
            sequence=str(payload.get("last", "")) or None,
            source_timestamp=cls._parse_time(book.get("time")),
        )

    @classmethod
    def parse_candles(
        cls, payload: dict[str, Any], symbol: MarketSymbol, interval: CandleInterval
    ) -> list[Candle]:
        return [
            Candle.model_validate(
                {
                    "venue": cls.venue,
                    "symbol": symbol,
                    "interval": interval,
                    "opened_at": datetime.fromtimestamp(int(item["start"]), tz=UTC),
                    "open": item["open"],
                    "high": item["high"],
                    "low": item["low"],
                    "close": item["close"],
                    "volume": item["volume"],
                }
            )
            for item in payload["candles"]
        ]

    @staticmethod
    def _coinbase_updates(
        updates: list[dict[str, Any]],
    ) -> tuple[list[tuple[object, object]], list[tuple[object, object]]]:
        bids: list[tuple[object, object]] = []
        asks: list[tuple[object, object]] = []
        for update in updates:
            target = bids if update["side"].lower() in {"bid", "buy"} else asks
            target.append((update["price_level"], update["new_quantity"]))
        return bids, asks

    @staticmethod
    def _parse_time(value: object) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
