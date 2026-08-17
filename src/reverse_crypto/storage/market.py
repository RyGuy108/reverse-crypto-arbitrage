"""Market observation persistence and historical queries."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from reverse_crypto.domain import (
    BookLevel,
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)
from reverse_crypto.storage.models import CandleRecord, OrderBookSnapshotRecord


class MarketDataRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save_snapshot(self, snapshot: OrderBookSnapshot) -> OrderBookSnapshot:
        self.session.add(
            OrderBookSnapshotRecord(
                id=str(snapshot.id),
                venue=snapshot.venue,
                symbol=snapshot.symbol.canonical,
                bids=[level.model_dump(mode="json") for level in snapshot.bids],
                asks=[level.model_dump(mode="json") for level in snapshot.asks],
                sequence=snapshot.sequence,
                source_timestamp=snapshot.source_timestamp,
                observed_at=snapshot.observed_at,
            )
        )
        await self.session.flush()
        return snapshot

    async def save_candles(self, candles: list[Candle]) -> list[Candle]:
        for candle in candles:
            exists = await self.session.scalar(
                select(CandleRecord.id).where(
                    CandleRecord.venue == candle.venue,
                    CandleRecord.symbol == candle.symbol.canonical,
                    CandleRecord.interval == candle.interval,
                    CandleRecord.opened_at == candle.opened_at,
                )
            )
            if exists:
                continue
            self.session.add(
                CandleRecord(
                    id=str(candle.id),
                    venue=candle.venue,
                    symbol=candle.symbol.canonical,
                    interval=candle.interval,
                    opened_at=candle.opened_at,
                    open=str(candle.open),
                    high=str(candle.high),
                    low=str(candle.low),
                    close=str(candle.close),
                    volume=str(candle.volume),
                    trade_count=candle.trade_count,
                )
            )
        await self.session.flush()
        return candles

    async def latest_snapshot(
        self, venue: Venue, symbol: MarketSymbol
    ) -> OrderBookSnapshot | None:
        record = await self.session.scalar(
            select(OrderBookSnapshotRecord)
            .where(
                OrderBookSnapshotRecord.venue == venue,
                OrderBookSnapshotRecord.symbol == symbol.canonical,
            )
            .order_by(OrderBookSnapshotRecord.observed_at.desc())
            .limit(1)
        )
        return self._snapshot_from_record(record) if record else None

    async def list_candles(
        self,
        venue: Venue,
        symbol: MarketSymbol,
        interval: CandleInterval,
        *,
        limit: int = 500,
    ) -> list[Candle]:
        records = await self.session.scalars(
            select(CandleRecord)
            .where(
                CandleRecord.venue == venue,
                CandleRecord.symbol == symbol.canonical,
                CandleRecord.interval == interval,
            )
            .order_by(CandleRecord.opened_at.desc())
            .limit(limit)
        )
        return [self._candle_from_record(record) for record in records]

    @staticmethod
    def _snapshot_from_record(record: OrderBookSnapshotRecord) -> OrderBookSnapshot:
        base, quote = record.symbol.split("-", maxsplit=1)
        return OrderBookSnapshot.model_validate(
            {
                "id": record.id,
                "venue": record.venue,
                "symbol": MarketSymbol(base=base, quote=quote),
                "bids": [BookLevel.model_validate(level) for level in record.bids],
                "asks": [BookLevel.model_validate(level) for level in record.asks],
                "sequence": record.sequence,
                "source_timestamp": MarketDataRepository._optional_as_utc(
                    record.source_timestamp
                ),
                "observed_at": MarketDataRepository._as_utc(record.observed_at),
            }
        )

    @staticmethod
    def _candle_from_record(record: CandleRecord) -> Candle:
        base, quote = record.symbol.split("-", maxsplit=1)
        return Candle.model_validate(
            {
                "id": record.id,
                "venue": record.venue,
                "symbol": MarketSymbol(base=base, quote=quote),
                "interval": record.interval,
                "opened_at": MarketDataRepository._as_utc(record.opened_at),
                "open": record.open,
                "high": record.high,
                "low": record.low,
                "close": record.close,
                "volume": record.volume,
                "trade_count": record.trade_count,
            }
        )

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime:
        if value is None:
            raise ValueError("required market timestamp is missing")
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    @staticmethod
    def _optional_as_utc(value: datetime | None) -> datetime | None:
        return MarketDataRepository._as_utc(value) if value is not None else None
