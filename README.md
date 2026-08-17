# Reverse Crypto Arbitrage

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

This project is an event-driven crypto research and market-data platform. It discovers token migrations, swaps, redenominations, and other asset-conversion events; converts announcements into validated structured data; and observes public markets around those events across multiple exchanges.

The current release is a **read-only research system**. It does not place orders, move funds, or require exchange account credentials. Compared to reverse stock arbitrage, this is more of an experimental idea. I was inspired to start this project after seeing some of my friends develop a reverse stock arbitrage platform actually. 

## What it does

- Collects relevant public announcements from Binance, Coinbase, and Kraken.
- Stores immutable source documents with content hashes for reproducible research.
- Extracts conversion ratios, assets, dates, and supporting evidence with deterministic rules.
- Optionally falls back to schema-constrained LLM extraction when rules are uncertain.
- Validates parsed events before persistence and deduplicates them by fingerprint.
- Normalizes order books and OHLCV candles from Binance, Coinbase, and Kraken.
- Uses exact decimal arithmetic for prices, quantities, ratios, and spreads.
- Persists events and market observations in a local SQLite database.
- Exposes the workflow through a command-line interface and a FastAPI service.

## Current project scope

| Phase | Capability | Status |
| --- | --- | --- |
| 1 | Announcement ingestion, event schemas, and persistence | Complete |
| 2 | Rules-first parsing, optional LLM fallback, validation, and evaluation | Complete |
| 3 | Multi-venue order books, candles, storage, CLI, and HTTP API | Complete |

```mermaid
flowchart LR
    A[Exchange announcements] --> B[Ingestion]
    B --> C[(Source documents)]
    C --> D[Rules-first parser]
    D --> E{Confident and valid?}
    E -- Yes --> F[(Normalized events)]
    E -- No, LLM configured --> G[Schema-constrained fallback]
    G --> H[Evidence validation]
    H --> F

    I[Public market APIs] --> J[Venue adapters]
    J --> K[Normalized books and candles]
    K --> L[(Market observations)]

    F --> M[CLI and FastAPI]
    L --> M
```

## Requirements

- Python 3.11 or newer
- Git
- Internet access for live announcement and market-data commands

No API key is required for the deterministic parser, sample workflow, public announcement collectors, order-book snapshots, or candle backfills.

## Installation

```bash
git clone https://github.com/RyGuy108/reverse-crypto-arbitrage.git
cd reverse-crypto-arbitrage

python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .

reverse-crypto init-db
```

On Windows PowerShell, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

The default database is created at `data/reverse_crypto.db` and is excluded from Git.

## Quick start

### Run the reproducible sample pipeline

The repository contains three explicitly illustrative announcement fixtures. They are useful for testing the complete ingestion and parsing path without calling an external service.

```bash
reverse-crypto import-jsonl data/samples/announcements.jsonl
reverse-crypto parse-dataset
reverse-crypto evaluate-rules
```

### Collect live announcements

```bash
# Search all supported announcement sources
reverse-crypto collect-events --source all --limit 25

# Parse the stored documents
reverse-crypto parse-dataset --limit 1000
```

You can replace `all` with `binance`, `coinbase`, or `kraken`. Public feeds and exchange pages can change or rate-limit requests, so collected events should always be reviewed against their original announcement.

### Fetch normalized market data

```bash
# Coinbase BTC-USD order book
reverse-crypto market-snapshot coinbase BTC --quote USD --depth 10

# Binance BTC-USDT order book
reverse-crypto market-snapshot binance BTC --quote USDT --depth 10

# Persist 100 hourly Kraken BTC-USD candles
reverse-crypto backfill-candles kraken BTC \
  --quote USD \
  --interval 1h \
  --limit 100
```

Supported candle intervals are `1m`, `5m`, `15m`, `1h`, `6h`, and `1d`. Interval availability can still vary by venue.

## Local API

Start the service:

```bash
reverse-crypto serve --host 127.0.0.1 --port 8000
```

Interactive OpenAPI documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Example requests:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/v1/venues
curl "http://127.0.0.1:8000/v1/events?limit=20"
curl "http://127.0.0.1:8000/v1/markets/coinbase/BTC/USD/order-book?depth=10&refresh=true"
curl "http://127.0.0.1:8000/v1/markets/kraken/BTC/USD/candles?interval=1h&limit=100&refresh=true"
```

Set `refresh=false` on the order-book endpoint to request the most recently stored snapshot. Candle requests default to stored data unless `refresh=true` is supplied.

## Optional LLM extraction

The deterministic parser is the default and requires no credentials. To enable the OpenAI-compatible Responses API fallback, create a `.env` file containing:

```dotenv
REVERSE_CRYPTO_LLM_API_KEY=your_api_key
REVERSE_CRYPTO_LLM_MODEL=gpt-5.6-luna
REVERSE_CRYPTO_LLM_BASE_URL=https://api.openai.com/v1
```

The fallback is called only when the rules-based result is missing or below the configured confidence threshold. Its output must satisfy a strict JSON Schema and then pass the same evidence and domain validation used for deterministic results.

Never commit `.env` or API credentials. The repository's `.gitignore` already excludes `.env`.

## Configuration

Settings use the `REVERSE_CRYPTO_` environment-variable prefix.

| Variable | Default | Purpose |
| --- | --- | --- |
| `REVERSE_CRYPTO_ENVIRONMENT` | `development` | Environment name returned by health checks |
| `REVERSE_CRYPTO_LOG_LEVEL` | `INFO` | Application log level |
| `REVERSE_CRYPTO_DATABASE_URL` | `sqlite+aiosqlite:///data/reverse_crypto.db` | Async SQLAlchemy database URL |
| `REVERSE_CRYPTO_LLM_API_KEY` | unset | Enables the optional LLM parser |
| `REVERSE_CRYPTO_LLM_BASE_URL` | `https://api.openai.com/v1` | Responses API base URL |
| `REVERSE_CRYPTO_LLM_MODEL` | `gpt-5.6-luna` | Extraction model |

Exchange credential placeholders also exist in `.env.example`, but the current market-data implementation uses public endpoints and does not consume account credentials. Authenticated trading is not implemented.

## CLI reference

| Command | Purpose |
| --- | --- |
| `reverse-crypto init-db` | Create local database tables |
| `reverse-crypto collect-events` | Collect public event-related announcements |
| `reverse-crypto import-jsonl PATH` | Import a reproducible announcement dataset |
| `reverse-crypto parse-dataset` | Parse and persist stored announcements |
| `reverse-crypto evaluate-rules` | Evaluate deterministic extraction against labels |
| `reverse-crypto market-snapshot` | Fetch, persist, and print one normalized order book |
| `reverse-crypto backfill-candles` | Fetch and persist historical candles |
| `reverse-crypto serve` | Run the local FastAPI service |

Run `reverse-crypto COMMAND --help` for all arguments and limits.

## Development

Install the development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Run the verification suite:

```bash
ruff check .
mypy src/reverse_crypto
pytest --cov=reverse_crypto
```

The tests mock external services unless explicitly performing a manual live-data smoke test.

## Safety and limitations

- This software is for research and education, not financial advice.
- It does not execute trades, manage exchange balances, or custody funds.
- It does not yet calculate executable arbitrage after fees, slippage, liquidity, transfer delays, or venue restrictions.
- Parsed announcements can be incomplete or wrong and require human verification.
- Exchange APIs, feeds, symbols, rate limits, and regional availability may change.
- Historical or observed price differences do not guarantee a realizable profit.

Do not use parsed event data as the sole basis for a financial decision.

## Roadmap

- Event-to-market parity and discrepancy engine
- Fee, slippage, liquidity, and transfer-latency modeling
- Backtesting and event-study reports
- Paper-trading execution simulator
- Discord alerts and operator commands
- Authenticated adapters with explicit live-trading safeguards

## Contributing

Issues and pull requests are welcome. Please include tests for behavior changes and run the lint, type-check, and test commands before submitting a pull request.

## License

Released under the [MIT License](LICENSE).
