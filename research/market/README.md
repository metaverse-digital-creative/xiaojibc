# Market intelligence collector

Research proposal; not investment instructions. No transactions, private holdings, or API credentials are required or published.

## Run locally

Python 3.10+, standard library only. From the repository root:

```sh
python3 research/market/crypto_market_collector.py --self-test
# Set CG_DEMO_API_KEY in your local environment if required.
python3 research/market/crypto_market_collector.py
# Optional, many requests:
python3 research/market/crypto_market_collector.py --all-history
```

Sources: [CoinGecko markets](https://docs.coingecko.com/reference/coins-markets), [DefiLlama API](https://api-docs.defillama.com/). Coverage means provider-listed assets, not every asset in existence. Platform categories and watchlist are exploratory, not an investment universe.

Each run creates a timestamped directory under market_data/ (or --output). It includes raw JSON, a SHA-256 evidence manifest, summary.json, BTC/platform/stablecoin CSVs, aggregate stablecoin history and optional individual history. Default individual history covers USDT and USDC. Missing data is not zero; a partial run exits 2. The summary separates USD-peg native supply from USD-valued market totals; never conflate supply changes with net capital flows. Source timestamps may differ.

## Independent review

- Reproduce the five offline self-tests.
- Verify live API schemas, asset IDs, category coverage, pagination, rate limits, historical units and cross-source discrepancies.
- Independently replay raw responses and verify manifest hashes and aggregate metrics.
- Confirm publication and retention rights before committing or serving provider data. Keep generated data local until reviewed; never commit secrets.
- Add fixture-based integration and CI coverage before treating this as production-ready.
- Investigate long-term BTC/BNB research and stablecoin liquidity without assuming correlation, causation or a market bottom.

No live integration test or production schedule has been established by this change. Review separately from pending governance proposals.
