"""Validated representations of crypto asset-conversion events."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

SYMBOL_PATTERN = re.compile(r"^[A-Z0-9](?:[A-Z0-9._-]{0,18}[A-Z0-9])$")
AssetSymbol = Annotated[str, Field(min_length=2, max_length=20)]


class AnnouncementSource(StrEnum):
    BINANCE = "binance"
    COINBASE = "coinbase"
    KRAKEN = "kraken"
    PROTOCOL = "protocol"
    MANUAL = "manual"


class EventType(StrEnum):
    TOKEN_MIGRATION = "token_migration"
    TOKEN_SWAP = "token_swap"
    REDENOMINATION = "redenomination"
    REVERSE_SPLIT = "reverse_split"
    FORK = "fork"
    AIRDROP = "airdrop"
    DELISTING_CONVERSION = "delisting_conversion"


class EventStatus(StrEnum):
    DISCOVERED = "discovered"
    PARSED = "parsed"
    VERIFIED = "verified"
    REJECTED = "rejected"


class SourceDocument(BaseModel):
    """Immutable copy of one announcement at retrieval time."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    source: AnnouncementSource
    url: HttpUrl
    title: str = Field(min_length=1, max_length=500)
    published_at: datetime | None = None
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    raw_text: str = Field(min_length=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def from_text(
        cls,
        *,
        source: AnnouncementSource,
        url: str,
        title: str,
        raw_text: str,
        published_at: datetime | None = None,
    ) -> SourceDocument:
        normalized = " ".join(raw_text.split())
        return cls.model_validate(
            {
                "source": source,
                "url": url,
                "title": title.strip(),
                "published_at": published_at,
                "raw_text": raw_text,
                "content_hash": hashlib.sha256(normalized.encode()).hexdigest(),
            }
        )


class EventEvidence(BaseModel):
    """A traceable excerpt supporting parsed event fields."""

    quote: str = Field(min_length=1, max_length=1_000)
    supports: set[str] = Field(min_length=1)
    locator: str | None = Field(default=None, max_length=300)


class ConversionTerms(BaseModel):
    """The value relationship and timeline stated by an event."""

    old_asset: AssetSymbol
    new_asset: AssetSymbol
    old_amount: Decimal = Field(gt=0)
    new_amount: Decimal = Field(gt=0)
    effective_at: datetime | None = None
    snapshot_at: datetime | None = None
    conversion_deadline_at: datetime | None = None
    deposits_suspended_at: datetime | None = None
    withdrawals_suspended_at: datetime | None = None

    @field_validator("old_asset", "new_asset")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        symbol = value.strip().upper()
        if not SYMBOL_PATTERN.fullmatch(symbol):
            raise ValueError("asset symbol contains unsupported characters")
        return symbol

    @model_validator(mode="after")
    def validate_timeline(self) -> ConversionTerms:
        if (
            self.effective_at
            and self.conversion_deadline_at
            and self.conversion_deadline_at < self.effective_at
        ):
            raise ValueError("conversion deadline cannot precede the effective time")
        return self

    @property
    def conversion_factor(self) -> Decimal:
        """Return units of the new asset received for one unit of the old asset."""

        return self.new_amount / self.old_amount


class AssetEvent(BaseModel):
    """A normalized event inferred from one or more source documents."""

    id: UUID = Field(default_factory=uuid4)
    event_type: EventType
    terms: ConversionTerms
    source_document_ids: set[UUID] = Field(min_length=1)
    evidence: list[EventEvidence] = Field(default_factory=list)
    status: EventStatus = EventStatus.PARSED
    confidence: float = Field(ge=0, le=1)
    parser_version: str = Field(min_length=1, max_length=80)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def fingerprint(self) -> str:
        effective = self.terms.effective_at.isoformat() if self.terms.effective_at else "unknown"
        identity = "|".join(
            (
                self.event_type,
                self.terms.old_asset,
                self.terms.new_asset,
                str(self.terms.old_amount.normalize()),
                str(self.terms.new_amount.normalize()),
                effective,
            )
        )
        return hashlib.sha256(identity.encode()).hexdigest()
