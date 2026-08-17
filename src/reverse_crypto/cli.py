"""Command-line entrypoints for research workflows."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

from reverse_crypto.config import get_settings
from reverse_crypto.domain import CandleInterval, MarketSymbol, Venue
from reverse_crypto.ingestion import (
    BinanceAnnouncementCollector,
    CoinbaseBlogCollector,
    IngestionService,
    KrakenBlogCollector,
)
from reverse_crypto.ingestion.collectors import AnnouncementCollector
from reverse_crypto.logging import configure_logging
from reverse_crypto.market import (
    BinanceMarketData,
    CoinbaseMarketData,
    KrakenMarketData,
    MarketDataAdapter,
    MarketDataService,
)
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


def _market_adapters() -> dict[Venue, MarketDataAdapter]:
    return {
        Venue.BINANCE: BinanceMarketData(),
        Venue.COINBASE: CoinbaseMarketData(),
        Venue.KRAKEN: KrakenMarketData(),
    }


@app.command("market-snapshot")
def market_snapshot(
    venue: Venue,
    base: str,
    quote: str = "USD",
    depth: Annotated[int, typer.Option(min=1, max=500)] = 20,
) -> None:
    """Fetch, normalize, persist, and display one public order book."""

    async def run() -> str:
        database = _database()
        try:
            await database.create_schema()
            service = MarketDataService(database, _market_adapters())
            snapshot = await service.refresh_order_book(
                venue, MarketSymbol(base=base, quote=quote), depth=depth
            )
            return snapshot.model_dump_json(indent=2)
        finally:
            await database.close()

    typer.echo(asyncio.run(run()))


@app.command("backfill-candles")
def backfill_candles(
    venue: Venue,
    base: str,
    quote: str = "USD",
    interval: CandleInterval = CandleInterval.ONE_HOUR,
    limit: Annotated[int, typer.Option(min=1, max=1_000)] = 300,
) -> None:
    """Fetch and persist public historical candles."""

    async def run() -> int:
        database = _database()
        try:
            await database.create_schema()
            service = MarketDataService(database, _market_adapters())
            candles = await service.refresh_candles(
                venue,
                MarketSymbol(base=base, quote=quote),
                interval,
                limit=limit,
            )
            return len(candles)
        finally:
            await database.close()

    typer.echo(f"Stored {asyncio.run(run())} candles.")


@app.command("serve")
def serve(
    host: str = "127.0.0.1",
    port: Annotated[int, typer.Option(min=1, max=65_535)] = 8_000,
) -> None:
    """Run the local research API."""

    uvicorn.run("reverse_crypto.api:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()
