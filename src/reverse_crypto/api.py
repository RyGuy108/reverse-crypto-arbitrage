"""FastAPI surface for events and normalized market observations."""

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Annotated, cast

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from reverse_crypto.config import Settings, get_settings
from reverse_crypto.domain import (
    AssetEvent,
    Candle,
    CandleInterval,
    MarketSymbol,
    OrderBookSnapshot,
    Venue,
)
from reverse_crypto.logging import configure_logging
from reverse_crypto.market import (
    BinanceMarketData,
    CoinbaseMarketData,
    KrakenMarketData,
    MarketDataAdapter,
    MarketDataError,
    MarketDataService,
)
from reverse_crypto.storage import Database, EventRepository


def default_adapters() -> dict[Venue, MarketDataAdapter]:
    return {
        Venue.BINANCE: BinanceMarketData(),
        Venue.COINBASE: CoinbaseMarketData(),
        Venue.KRAKEN: KrakenMarketData(),
    }


def create_app(
    *,
    settings: Settings | None = None,
    adapters: Mapping[Venue, MarketDataAdapter] | None = None,
) -> FastAPI:
    runtime_settings = settings or get_settings()
    configured_adapters = dict(adapters or default_adapters())

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        runtime_settings.ensure_local_directories()
        configure_logging(runtime_settings.log_level)
        database = Database(runtime_settings.database_url)
        await database.create_schema()
        application.state.database = database
        application.state.market_data = MarketDataService(database, configured_adapters)
        yield
        await database.close()

    application = FastAPI(
        title="Reverse Crypto Arbitrage API",
        version="0.1.0",
        lifespan=lifespan,
    )

    def market_service(request: Request) -> MarketDataService:
        return cast(MarketDataService, request.app.state.market_data)

    def database(request: Request) -> Database:
        return cast(Database, request.app.state.database)

    @application.exception_handler(MarketDataError)
    async def market_error_handler(_request: Request, error: MarketDataError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(error)})

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "environment": runtime_settings.environment}

    @application.get("/v1/venues")
    async def venues() -> list[str]:
        return sorted(venue.value for venue in configured_adapters)

    @application.get("/v1/events", response_model=list[AssetEvent])
    async def events(
        db: Annotated[Database, Depends(database)],
        limit: int = Query(default=100, ge=1, le=1_000),
    ) -> list[AssetEvent]:
        async with db.session() as session:
            return await EventRepository(session).list_events(limit=limit)

    @application.get(
        "/v1/markets/{venue}/{base}/{quote}/order-book",
        response_model=OrderBookSnapshot,
    )
    async def order_book(
        venue: Venue,
        base: str,
        quote: str,
        service: Annotated[MarketDataService, Depends(market_service)],
        depth: int = Query(default=20, ge=1, le=500),
        refresh: bool = True,
    ) -> OrderBookSnapshot:
        snapshot = await service.get_order_book(
            venue, MarketSymbol(base=base, quote=quote), depth=depth, refresh=refresh
        )
        if snapshot is None:
            raise HTTPException(status_code=404, detail="No stored order book snapshot")
        return snapshot

    @application.get(
        "/v1/markets/{venue}/{base}/{quote}/candles", response_model=list[Candle]
    )
    async def candles(
        venue: Venue,
        base: str,
        quote: str,
        service: Annotated[MarketDataService, Depends(market_service)],
        interval: CandleInterval = CandleInterval.ONE_HOUR,
        limit: int = Query(default=300, ge=1, le=1_000),
        refresh: bool = False,
    ) -> list[Candle]:
        return await service.get_candles(
            venue,
            MarketSymbol(base=base, quote=quote),
            interval,
            limit=limit,
            refresh=refresh,
        )

    return application


app = create_app()
