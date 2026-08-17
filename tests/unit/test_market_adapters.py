from reverse_crypto.domain import CandleInterval, MarketSymbol, Venue
from reverse_crypto.market import BinanceMarketData, CoinbaseMarketData, KrakenMarketData


def test_binance_payloads_normalize_to_domain_models() -> None:
    symbol = MarketSymbol(base="BTC", quote="USDT")
    book = BinanceMarketData.parse_order_book(
        {
            "lastUpdateId": 42,
            "bids": [["60000", "1.2"], ["59999", "2"]],
            "asks": [["60001", "0.8"], ["60002", "3"]],
        },
        symbol,
    )
    candles = BinanceMarketData.parse_candles(
        [[1_700_000_000_000, "10", "12", "9", "11", "5", 0, "0", 7]],
        symbol,
        CandleInterval.ONE_MINUTE,
    )

    assert book.venue == Venue.BINANCE
    assert book.sequence == "42"
    assert candles[0].close == 11
    assert candles[0].trade_count == 7


def test_coinbase_payloads_normalize_to_domain_models() -> None:
    symbol = MarketSymbol(base="ETH", quote="USD")
    book = CoinbaseMarketData.parse_order_book(
        {
            "pricebook": {
                "bids": [{"price": "3000", "size": "2"}],
                "asks": [{"price": "3001", "size": "1"}],
                "time": "2026-01-01T00:00:00Z",
            },
            "last": "99",
        },
        symbol,
    )
    candles = CoinbaseMarketData.parse_candles(
        {
            "candles": [
                {
                    "start": "1700000000",
                    "open": "10",
                    "high": "12",
                    "low": "9",
                    "close": "11",
                    "volume": "5",
                }
            ]
        },
        symbol,
        CandleInterval.ONE_HOUR,
    )

    assert book.venue == Venue.COINBASE
    assert book.sequence == "99"
    assert candles[0].volume == 5


def test_kraken_payloads_normalize_to_domain_models() -> None:
    symbol = MarketSymbol(base="BTC", quote="USD")
    book = KrakenMarketData.parse_order_book(
        {
            "error": [],
            "result": {
                "BTC/USD": {
                    "bids": [["60000", "1", 1_700_000_000]],
                    "asks": [["60001", "2", 1_700_000_001]],
                }
            },
        },
        symbol,
    )
    candles = KrakenMarketData.parse_candles(
        {
            "error": [],
            "result": {
                "BTC/USD": [[1_700_000_000, "10", "12", "9", "11", "10.5", "5", 4]],
                "last": 1_700_000_001,
            },
        },
        symbol,
        CandleInterval.ONE_HOUR,
    )

    assert book.venue == Venue.KRAKEN
    assert candles[0].trade_count == 4

