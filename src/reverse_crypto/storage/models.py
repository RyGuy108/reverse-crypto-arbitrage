"""Relational schema for source documents and normalized events."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SourceDocumentRecord(Base):
    __tablename__ = "source_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source: Mapped[str] = mapped_column(String(40), index=True)
    url: Mapped[str] = mapped_column(String(2_048), unique=True)
    title: Mapped[str] = mapped_column(String(500))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    raw_text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)


class AssetEventRecord(Base):
    __tablename__ = "asset_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    event_type: Mapped[str] = mapped_column(String(50), index=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    confidence: Mapped[float] = mapped_column(Float)
    parser_version: Mapped[str] = mapped_column(String(80))
    terms: Mapped[dict[str, object]] = mapped_column(JSON)
    source_document_ids: Mapped[list[str]] = mapped_column(JSON)
    evidence: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    primary_source_id: Mapped[str] = mapped_column(
        ForeignKey("source_documents.id"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OrderBookSnapshotRecord(Base):
    __tablename__ = "order_book_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    symbol: Mapped[str] = mapped_column(String(50), index=True)
    bids: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    asks: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    sequence: Mapped[str | None] = mapped_column(String(100))
    source_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class CandleRecord(Base):
    __tablename__ = "candles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    symbol: Mapped[str] = mapped_column(String(50), index=True)
    interval: Mapped[str] = mapped_column(String(10), index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    open: Mapped[str] = mapped_column(String(80))
    high: Mapped[str] = mapped_column(String(80))
    low: Mapped[str] = mapped_column(String(80))
    close: Mapped[str] = mapped_column(String(80))
    volume: Mapped[str] = mapped_column(String(80))
    trade_count: Mapped[int | None]

