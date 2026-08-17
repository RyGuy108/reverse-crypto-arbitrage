"""Dataset orchestration independent of any one announcement source."""

import asyncio
import json
from collections.abc import Iterable
from pathlib import Path

from reverse_crypto.domain import AnnouncementSource, SourceDocument
from reverse_crypto.ingestion.collectors import AnnouncementCollector
from reverse_crypto.storage import Database, EventRepository


class IngestionService:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def collect(
        self, collectors: Iterable[AnnouncementCollector], *, limit_per_source: int = 50
    ) -> list[SourceDocument]:
        stored: list[SourceDocument] = []
        async with self.database.session() as session:
            repository = EventRepository(session)
            for collector in collectors:
                for document in await collector.collect(limit=limit_per_source):
                    stored.append(await repository.save_document(document))
        return stored

    async def import_jsonl(self, path: Path) -> list[SourceDocument]:
        content = await asyncio.to_thread(path.read_text)
        documents = [
            SourceDocument.model_validate(json.loads(line))
            for line in content.splitlines()
            if line.strip()
        ]
        stored: list[SourceDocument] = []
        async with self.database.session() as session:
            repository = EventRepository(session)
            for document in documents:
                stored.append(await repository.save_document(document))
        return stored

    @staticmethod
    def export_jsonl(documents: Iterable[SourceDocument], path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        content = "\n".join(document.model_dump_json() for document in documents)
        path.write_text(f"{content}\n" if content else "")

    @staticmethod
    def create_manual_document(
        *, title: str, url: str, raw_text: str
    ) -> SourceDocument:
        return SourceDocument.from_text(
            source=AnnouncementSource.MANUAL,
            title=title,
            url=url,
            raw_text=raw_text,
        )
