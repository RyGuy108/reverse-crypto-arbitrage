# Reverse Crypto Arbitrage

A read-only research tool for studying crypto token migrations, swaps, and redenominations. It collects the announcements and records market data around them.

## How it works

The Python collectors archive public Binance, Coinbase, and Kraken announcements with content hashes. A rules-first parser extracts assets, ratios, dates, and supporting text. An optional OpenAI-compatible fallback handles unclear documents and passes its output through the same validation as the deterministic parser.

Separate venue adapters normalize public order books and candles. Prices, quantities, and conversion ratios use decimal arithmetic. Parsed events and market observations are stored in SQLite and exposed through a CLI and FastAPI.

## Run locally

Use Python 3.11+. The fixtures run without credentials.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
reverse-crypto init-db
reverse-crypto import-jsonl data/samples/announcements.jsonl
reverse-crypto parse-dataset
reverse-crypto evaluate-rules
```

The database defaults to `data/reverse_crypto.db`. To collect live announcements, run `reverse-crypto collect-events --source all --limit 25`. To explore the local API, run `reverse-crypto serve --host 127.0.0.1 --port 8000` and open <http://127.0.0.1:8000/docs>. [`.env.example`](.env.example) lists configuration for the optional model fallback. [MIT license](LICENSE).
