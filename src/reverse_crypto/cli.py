"""Command-line entrypoints for research workflows."""

import asyncio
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
from reverse_crypto.logging import configure_logging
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

    available = {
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


if __name__ == "__main__":
    app()
