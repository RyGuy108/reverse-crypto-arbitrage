"""Binance public Spot REST and WebSocket market data."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
from websockets.asyncio.client import connect

from reverse_crypto.domain import (
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)
from reverse_crypto.market.state import OrderBookState


class BinanceMarketData:
    venue = Venue.BINANCE
    rest_url = "https://data-api.binance.vision"
    websocket_url = "wss://data-stream.binance.vision/ws"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def fetch_order_book(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> OrderBookSnapshot:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.get(
                f"{self.rest_url}/api/v3/depth",
                params={"symbol": self._product(symbol), "limit": min(depth, 5_000)},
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
            "symbol": self._product(symbol),
            "interval": interval,
            "limit": min(limit, 1_000),
        }
        if start:
            params["startTime"] = int(start.timestamp() * 1_000)
        if end:
            params["endTime"] = int(end.timestamp() * 1_000)
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.get(f"{self.rest_url}/api/v3/klines", params=params)
            response.raise_for_status()
            return self.parse_candles(response.json(), symbol, interval)
        finally:
            if owns_client:
                await client.aclose()

    async def stream_order_books(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> AsyncIterator[OrderBookSnapshot]:
        stream_depth = depth if depth in {5, 10, 20} else 20
        stream = f"{self._product(symbol).lower()}@depth{stream_depth}@100ms"
        async with connect(f"{self.websocket_url}/{stream}", ping_interval=20) as websocket:
            async for raw_message in websocket:
                payload = json.loads(raw_message)
                yield self.parse_order_book(payload, symbol)

    @classmethod
    def parse_order_book(
        cls, payload: dict[str, Any], symbol: MarketSymbol
    ) -> OrderBookSnapshot:
        state = OrderBookState()
        state.replace(
            [(level[0], level[1]) for level in payload["bids"]],
            [(level[0], level[1]) for level in payload["asks"]],
        )
        return state.snapshot(
            venue=cls.venue,
            symbol=symbol,
            depth=max(len(payload["bids"]), len(payload["asks"])),
            sequence=str(payload.get("lastUpdateId") or payload.get("u") or "") or None,
        )

    @classmethod
    def parse_candles(
        cls, payload: list[list[Any]], symbol: MarketSymbol, interval: CandleInterval
    ) -> list[Candle]:
        return [
            Candle(
                venue=cls.venue,
                symbol=symbol,
                interval=interval,
                opened_at=datetime.fromtimestamp(row[0] / 1_000, tz=UTC),
                open=row[1],
                high=row[2],
                low=row[3],
                close=row[4],
                volume=row[5],
                trade_count=row[8] if len(row) > 8 else None,
            )
            for row in payload
        ]

    @staticmethod
    def _product(symbol: MarketSymbol) -> str:
        return f"{symbol.base}{symbol.quote}"
