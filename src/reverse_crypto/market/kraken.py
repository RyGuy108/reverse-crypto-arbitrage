"""Kraken Spot public REST and WebSocket v2 market data."""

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

KRAKEN_INTERVALS = {
    CandleInterval.ONE_MINUTE: 1,
    CandleInterval.FIVE_MINUTES: 5,
    CandleInterval.FIFTEEN_MINUTES: 15,
    CandleInterval.ONE_HOUR: 60,
    CandleInterval.SIX_HOURS: 360,
    CandleInterval.ONE_DAY: 1_440,
}


class KrakenMarketData:
    venue = Venue.KRAKEN
    rest_url = "https://api.kraken.com/0/public"
    websocket_url = "wss://ws.kraken.com/v2"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def fetch_order_book(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> OrderBookSnapshot:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.get(
                f"{self.rest_url}/Depth",
                params={"pair": self._product(symbol), "count": min(depth, 500), "assetVersion": 1},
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
        del end
        params: dict[str, str | int | float | bool | None] = {
            "pair": self._product(symbol),
            "interval": KRAKEN_INTERVALS[interval],
            "assetVersion": 1,
        }
        if start:
            params["since"] = int(start.timestamp())
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.get(f"{self.rest_url}/OHLC", params=params)
            response.raise_for_status()
            return self.parse_candles(response.json(), symbol, interval)[-limit:]
        finally:
            if owns_client:
                await client.aclose()

    async def stream_order_books(
        self, symbol: MarketSymbol, *, depth: int = 20
    ) -> AsyncIterator[OrderBookSnapshot]:
        depth = min(
            candidate for candidate in (10, 25, 100, 500, 1_000) if candidate >= depth
        )
        state = OrderBookState()
        async with connect(self.websocket_url, ping_interval=20) as websocket:
            await websocket.send(
                json.dumps(
                    {
                        "method": "subscribe",
                        "params": {
                            "channel": "book",
                            "symbol": [self._product(symbol)],
                            "depth": depth,
                            "snapshot": True,
                        },
                    }
                )
            )
            async for raw_message in websocket:
                payload = json.loads(raw_message)
                if payload.get("channel") != "book" or not payload.get("data"):
                    continue
                data = payload["data"][0]
                bids = [(item["price"], item["qty"]) for item in data.get("bids", [])]
                asks = [(item["price"], item["qty"]) for item in data.get("asks", [])]
                if payload.get("type") == "snapshot":
                    state.replace(bids, asks)
                else:
                    state.apply(bids, asks)
                if state.bids and state.asks:
                    yield state.snapshot(
                        venue=self.venue,
                        symbol=symbol,
                        depth=depth,
                        sequence=str(data.get("checksum", "")) or None,
                        source_timestamp=self._parse_time(data.get("timestamp")),
                    )

    @classmethod
    def parse_order_book(
        cls, payload: dict[str, Any], symbol: MarketSymbol
    ) -> OrderBookSnapshot:
        errors = payload.get("error", [])
        if errors:
            raise ValueError(f"Kraken API error: {errors}")
        book = next(iter(payload["result"].values()))
        return OrderBookSnapshot(
            venue=cls.venue,
            symbol=symbol,
            bids=[BookLevel(price=level[0], quantity=level[1]) for level in book["bids"]],
            asks=[BookLevel(price=level[0], quantity=level[1]) for level in book["asks"]],
        )

    @classmethod
    def parse_candles(
        cls, payload: dict[str, Any], symbol: MarketSymbol, interval: CandleInterval
    ) -> list[Candle]:
        errors = payload.get("error", [])
        if errors:
            raise ValueError(f"Kraken API error: {errors}")
        rows = next(value for key, value in payload["result"].items() if key != "last")
        return [
            Candle(
                venue=cls.venue,
                symbol=symbol,
                interval=interval,
                opened_at=datetime.fromtimestamp(row[0], tz=UTC),
                open=row[1],
                high=row[2],
                low=row[3],
                close=row[4],
                volume=row[6],
                trade_count=row[7],
            )
            for row in rows
        ]

    @staticmethod
    def _product(symbol: MarketSymbol) -> str:
        return f"{symbol.base}/{symbol.quote}"

    @staticmethod
    def _parse_time(value: object) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
