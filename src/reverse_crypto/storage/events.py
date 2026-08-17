"""Repositories that preserve domain validation at the storage boundary."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from reverse_crypto.domain import AssetEvent, SourceDocument
from reverse_crypto.storage.models import AssetEventRecord, SourceDocumentRecord


class EventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save_document(self, document: SourceDocument) -> SourceDocument:
        existing = await self.session.scalar(
            select(SourceDocumentRecord).where(SourceDocumentRecord.url == str(document.url))
        )
        if existing:
            return self._document_from_record(existing)

        self.session.add(
            SourceDocumentRecord(
                id=str(document.id),
                source=document.source,
                url=str(document.url),
                title=document.title,
                published_at=document.published_at,
                retrieved_at=document.retrieved_at,
                raw_text=document.raw_text,
                content_hash=document.content_hash,
            )
        )
        await self.session.flush()
        return document

    async def save_event(self, event: AssetEvent) -> AssetEvent:
        existing = await self.session.scalar(
            select(AssetEventRecord).where(AssetEventRecord.fingerprint == event.fingerprint)
        )
        if existing:
            return self._event_from_record(existing)

        source_ids = sorted(str(identifier) for identifier in event.source_document_ids)
        self.session.add(
            AssetEventRecord(
                id=str(event.id),
                fingerprint=event.fingerprint,
                event_type=event.event_type,
                status=event.status,
                confidence=event.confidence,
                parser_version=event.parser_version,
                terms=event.terms.model_dump(mode="json"),
                source_document_ids=source_ids,
                evidence=[item.model_dump(mode="json") for item in event.evidence],
                primary_source_id=source_ids[0],
                created_at=event.created_at,
            )
        )
        await self.session.flush()
        return event

    async def list_documents(self, *, limit: int = 1_000) -> list[SourceDocument]:
        records = await self.session.scalars(
            select(SourceDocumentRecord)
            .order_by(SourceDocumentRecord.published_at.desc())
            .limit(limit)
        )
        return [self._document_from_record(record) for record in records]

    async def get_event(self, event_id: UUID) -> AssetEvent | None:
        record = await self.session.get(AssetEventRecord, str(event_id))
        return self._event_from_record(record) if record else None

    async def list_events(self, *, limit: int = 100) -> list[AssetEvent]:
        records = await self.session.scalars(
            select(AssetEventRecord).order_by(AssetEventRecord.created_at.desc()).limit(limit)
        )
        return [self._event_from_record(record) for record in records]

    @staticmethod
    def _document_from_record(record: SourceDocumentRecord) -> SourceDocument:
        return SourceDocument.model_validate(
            {
                "id": record.id,
                "source": record.source,
                "url": record.url,
                "title": record.title,
                "published_at": EventRepository._as_utc(record.published_at),
                "retrieved_at": EventRepository._as_utc(record.retrieved_at),
                "raw_text": record.raw_text,
                "content_hash": record.content_hash,
            }
        )

    @staticmethod
    def _event_from_record(record: AssetEventRecord) -> AssetEvent:
        return AssetEvent.model_validate(
            {
                "id": record.id,
                "event_type": record.event_type,
                "terms": record.terms,
                "source_document_ids": record.source_document_ids,
                "evidence": record.evidence,
                "status": record.status,
                "confidence": record.confidence,
                "parser_version": record.parser_version,
                "created_at": EventRepository._as_utc(record.created_at),
            }
        )

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime | None:
        """SQLite drops timezone metadata, but persisted application times are UTC."""

        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
