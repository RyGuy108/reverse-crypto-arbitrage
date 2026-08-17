from pathlib import Path

from reverse_crypto.ingestion import IngestionService
from reverse_crypto.storage import Database


async def test_sample_dataset_imports_idempotently() -> None:
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.create_schema()
    service = IngestionService(database)
    sample_path = Path("data/samples/announcements.jsonl")

    first = await service.import_jsonl(sample_path)
    second = await service.import_jsonl(sample_path)

    assert len(first) == 3
    assert [item.id for item in first] == [item.id for item in second]
    await database.close()

