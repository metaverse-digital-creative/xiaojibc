# Xiaojibc Market Intelligence

Static research dashboard, inspired by [OpenClaw Faith](https://github.com/metaverse-digital-creative/openclaw-faith/tree/main/contributions/widgets).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="widgets/market-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="widgets/market-light.svg">
  <img alt="Market dashboard: BTC, BNB, exchange tokens, stablecoin supply and depeg observations" src="widgets/market-light.svg" width="900">
</picture>

No live data is published initially. See [CoinGecko API documentation](https://docs.coingecko.com/reference/coins-markets) and [DefiLlama API](https://api-docs.defillama.com/). The dashboard is a static snapshot; always inspect its generation date.

## Reproduce locally

```sh
python3 research/market/crypto_market_collector.py --self-test
python3 research/market/render_market_svg.py --self-test
python3 research/market/crypto_market_collector.py
python3 research/market/render_market_svg.py --snapshot market_data/<timestamp> --output /tmp/xiaojibc-widgets
```

Optional explicit evaluation time: `--as-of 2026-12-09T00:00:00Z` (must be within 36 hours of the input snapshot and not earlier). Same input and evaluation time produce identical SVG. Raw manifest integrity is checked; this does not independently verify calculations or prove authenticity. Partial or stale snapshots are rejected before replacing existing SVG files.

## Daily automation: disabled until approved

Proposed workflow uses standard GitHub-hosted Ubuntu runner and Python standard library. No paid service, database, LLM, or live image-view API is required. Confirm public repository Actions eligibility, provider API quota/terms, data redistribution rights, branch rules and workflow permissions first. After maintainer approval, set repository Actions variable `MARKET_SVG_PUBLISH` to `true` and optionally add secret `CG_DEMO_API_KEY`. The workflow may then run daily at 02:23 UTC or by manual dispatch on the default branch; only two rendered SVGs may be committed. Raw data and private records are never pushed by this workflow. If branch protection rejects bot commits, use a reviewed publication PR instead; do not weaken protections.

The dashboard remains unchanged on collection/render failure; static viewers must check the visible timestamp. The chart cannot change its stale label automatically without a new render. Offline CI does not require secrets. Do not deploy Pages or publish live data before independent review. Link this dashboard from the root README when governance and collector PRs are integrated; the root README is intentionally left unchanged in this stacked PR.

## Acceptance gates

- Offline collector and renderer tests pass; independent reviewer repeats them.
- Real snapshots validate coverage, units, freshness, IDs, source timestamp alignment and raw manifest replay. Derived CSV/summary values require independent reconciliation.
- Review SVG accessibility, chart legibility and escaping; add tests for successful full snapshot rendering, stale data and source failure scenarios.
- Verify actual API quotas, publication rights, runner cost, branch protection and daily workflow behavior before activation.
- No investment recommendation, transactions, or personal portfolio data.
