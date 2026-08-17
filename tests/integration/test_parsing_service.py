from pathlib import Path

from reverse_crypto.ingestion import IngestionService
from reverse_crypto.parsing import HybridEventParser, ParsingService, RuleBasedEventParser
from reverse_crypto.storage import Database, EventRepository


async def test_parsing_service_persists_validated_events() -> None:
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.create_schema()
    await IngestionService(database).import_jsonl(Path("data/samples/announcements.jsonl"))
    parser = HybridEventParser(rules=RuleBasedEventParser())

    results = await ParsingService(database, parser).parse_documents()

    async with database.session() as session:
        events = await EventRepository(session).list_events()

    assert len(results) == 3
    assert all(result.succeeded for result in results)
    assert len(events) == 3
    await database.close()

