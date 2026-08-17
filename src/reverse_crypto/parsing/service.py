"""Persist parsed events while retaining per-document outcomes."""

from reverse_crypto.parsing.base import EventParser, ParseResult
from reverse_crypto.storage import Database, EventRepository


class ParsingService:
    def __init__(self, database: Database, parser: EventParser) -> None:
        self.database = database
        self.parser = parser

    async def parse_documents(self, *, limit: int = 1_000) -> list[ParseResult]:
        async with self.database.session() as session:
            repository = EventRepository(session)
            documents = await repository.list_documents(limit=limit)
            outcomes: list[ParseResult] = []
            for document in documents:
                outcome = await self.parser.parse(document)
                outcomes.append(outcome)
                if outcome.succeeded and outcome.event is not None:
                    await repository.save_event(outcome.event)
            return outcomes

