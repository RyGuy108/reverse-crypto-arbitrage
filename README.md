# Reverse Crypto Arbitrage

A read-only research tool for studying crypto token migrations, swaps, and redenominations. It collects the announcements and records market data around them.

## See it run

Both images use the illustrative announcements in `data/samples/` and a local SQLite database. Nothing was collected from exchanges, no market data was requested, and no API keys or model fallback were set.

![Terminal output of the tests and the offline sample workflow](docs/images/sample-workflow.png)

1. **Tests:** the unit and integration tests pass.
2. **Import:** the sample announcements are stored in SQLite with their content hashes.
3. **Parse:** the rules-first parser extracts an event from every sample document.
4. **Evaluation:** `rules-v1` is scored against the hand labels in `data/samples/event_labels.jsonl`.
5. **Exact match:** event type, asset pair and conversion factor all match on the three samples.

![Terminal output of the local FastAPI server returning the parsed MKR to SKY event](docs/images/api-parsed-event.png)

1. **Local API:** `reverse-crypto serve` starts the FastAPI app on localhost.
2. **Source text:** the sample announcement states a 1 MKR to 24,000 SKY conversion and two dates.
3. **Ratio:** the parser stores the conversion as exact decimal amounts.
4. **Dates:** the completion time becomes `effective_at` and the suspension time becomes `deposits_suspended_at`.
5. **Evidence:** each extracted field keeps a pointer to the sentence that supports it.

Reproduce with the commands in Run locally below, then `reverse-crypto serve --host 127.0.0.1 --port 3300` and `curl localhost:3300/v1/events`.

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
