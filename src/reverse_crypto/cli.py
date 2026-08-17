"""Command-line entrypoints for research workflows."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from reverse_crypto.config import get_settings
from reverse_crypto.ingestion import (
    BinanceAnnouncementCollector,
    CoinbaseBlogCollector,
    IngestionService,
    KrakenBlogCollector,
)
from reverse_crypto.ingestion.collectors import AnnouncementCollector
from reverse_crypto.logging import configure_logging
from reverse_crypto.parsing import (
    EventExtractionEvaluator,
    HybridEventParser,
    OpenAIEventParser,
    ParsingService,
    RuleBasedEventParser,
)
from reverse_crypto.parsing.evaluation import load_evaluation_data
from reverse_crypto.storage import Database

app = typer.Typer(no_args_is_help=True, help="Crypto event-arbitrage research tools.")


def _database() -> Database:
    settings = get_settings()
    settings.ensure_local_directories()
    configure_logging(settings.log_level)
    return Database(settings.database_url)


@app.command("init-db")
def init_db() -> None:
    """Create local database tables."""

    async def run() -> None:
        database = _database()
        try:
            await database.create_schema()
        finally:
            await database.close()

    asyncio.run(run())
    typer.echo("Database initialized.")


@app.command("collect-events")
def collect_events(
    source: Annotated[
        str, typer.Option(help="binance, coinbase, kraken, or all")
    ] = "all",
    limit: Annotated[int, typer.Option(min=1, max=500)] = 50,
) -> None:
    """Collect event-related public exchange announcements."""

    available: dict[str, Callable[[], AnnouncementCollector]] = {
        "binance": BinanceAnnouncementCollector,
        "coinbase": CoinbaseBlogCollector,
        "kraken": KrakenBlogCollector,
    }
    if source not in {*available, "all"}:
        raise typer.BadParameter(f"unknown source: {source}")
    collectors = (
        [factory() for factory in available.values()]
        if source == "all"
        else [available[source]()]
    )

    async def run() -> int:
        database = _database()
        try:
            await database.create_schema()
            documents = await IngestionService(database).collect(
                collectors, limit_per_source=limit
            )
            return len(documents)
        finally:
            await database.close()

    typer.echo(f"Stored {asyncio.run(run())} event announcements.")


@app.command("import-jsonl")
def import_jsonl(path: Annotated[Path, typer.Argument(exists=True, readable=True)]) -> None:
    """Import a reproducible announcement dataset."""

    async def run() -> int:
        database = _database()
        try:
            await database.create_schema()
            documents = await IngestionService(database).import_jsonl(path)
            return len(documents)
        finally:
            await database.close()

    typer.echo(f"Imported {asyncio.run(run())} announcements.")


@app.command("parse-dataset")
def parse_dataset(
    limit: Annotated[int, typer.Option(min=1, max=10_000)] = 1_000,
) -> None:
    """Parse stored documents, using the LLM only when configured and needed."""

    settings = get_settings()
    fallback = None
    if settings.llm_api_key is not None:
        fallback = OpenAIEventParser(
            api_key=settings.llm_api_key.get_secret_value(),
            model=settings.llm_model,
            base_url=settings.llm_base_url,
        )
    parser = HybridEventParser(rules=RuleBasedEventParser(), fallback=fallback)

    async def run() -> tuple[int, int]:
        database = _database()
        try:
            await database.create_schema()
            results = await ParsingService(database, parser).parse_documents(limit=limit)
            return len(results), sum(result.succeeded for result in results)
        finally:
            await database.close()

    attempted, succeeded = asyncio.run(run())
    typer.echo(f"Parsed {succeeded}/{attempted} documents successfully.")


@app.command("evaluate-rules")
def evaluate_rules(
    documents: Annotated[
        Path, typer.Option(exists=True, readable=True)
    ] = Path("data/samples/announcements.jsonl"),
    labels: Annotated[
        Path, typer.Option(exists=True, readable=True)
    ] = Path("data/samples/event_labels.jsonl"),
) -> None:
    """Evaluate deterministic extraction against labeled examples."""

    evaluation_documents, evaluation_labels = load_evaluation_data(documents, labels)

    async def run() -> str:
        report = await EventExtractionEvaluator().evaluate(
            RuleBasedEventParser(), evaluation_documents, evaluation_labels
        )
        return report.model_dump_json(indent=2)

    typer.echo(asyncio.run(run()))


if __name__ == "__main__":
    app()
