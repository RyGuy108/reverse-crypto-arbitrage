import httpx
import respx

from reverse_crypto.domain import CandleInterval, MarketSymbol
from reverse_crypto.market import BinanceMarketData, CoinbaseMarketData, KrakenMarketData


@respx.mock
async def test_public_rest_adapters_need_no_account_credentials() -> None:
    symbol = MarketSymbol(base="BTC", quote="USD")
    coinbase_route = respx.get(
        "https://api.coinbase.com/api/v3/brokerage/market/product_book"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "pricebook": {
                    "bids": [{"price": "100", "size": "1"}],
                    "asks": [{"price": "101", "size": "1"}],
                    "time": "2026-01-01T00:00:00Z",
                }
            },
        )
    )
    adapter = CoinbaseMarketData()

    snapshot = await adapter.fetch_order_book(symbol)

    assert snapshot.best_bid == 100
    assert "Authorization" not in coinbase_route.calls[0].request.headers


@respx.mock
async def test_candle_request_parameters_are_venue_specific() -> None:
    symbol = MarketSymbol(base="BTC", quote="USDT")
    route = respx.get("https://data-api.binance.vision/api/v3/klines").mock(
        return_value=httpx.Response(
            200,
            json=[[1_700_000_000_000, "10", "12", "9", "11", "5", 0, "0", 7]],
        )
    )

    candles = await BinanceMarketData().fetch_candles(
        symbol, CandleInterval.FIVE_MINUTES, limit=25
    )

    assert len(candles) == 1
    assert route.calls[0].request.url.params["interval"] == "5m"
    assert route.calls[0].request.url.params["limit"] == "25"


def test_supported_adapters_cover_three_venues() -> None:
    assert BinanceMarketData.venue.value == "binance"
    assert CoinbaseMarketData.venue.value == "coinbase"
    assert KrakenMarketData.venue.value == "kraken"

