from uuid import uuid4

from reverse_crypto.domain import (
    AnnouncementSource,
    AssetEvent,
    ConversionTerms,
    EventType,
    SourceDocument,
)
from reverse_crypto.storage import Database, EventRepository


async def test_repository_round_trip_and_deduplication() -> None:
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.create_schema()
    document = SourceDocument.from_text(
        source=AnnouncementSource.BINANCE,
        url="https://example.test/mkr-sky",
        title="MKR token swap to SKY",
        raw_text="Binance will support a swap of 1 MKR to 24,000 SKY.",
    )

    async with database.session() as session:
        repository = EventRepository(session)
        stored_document = await repository.save_document(document)
        event = AssetEvent(
            event_type=EventType.TOKEN_SWAP,
            terms=ConversionTerms(
                old_asset="MKR", new_asset="SKY", old_amount=1, new_amount=24_000
            ),
            source_document_ids={stored_document.id},
            confidence=0.95,
            parser_version="rules-v1",
        )
        stored = await repository.save_event(event)
        duplicate = await repository.save_event(event.model_copy(update={"id": uuid4()}))

    async with database.session() as session:
        loaded = await EventRepository(session).get_event(stored.id)

    assert duplicate.id == stored.id
    assert loaded == stored
    await database.close()
