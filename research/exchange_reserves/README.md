# Exchange reserve intelligence — observed addresses v0.1

Read-only research. No wallet private keys, transactions, trades or automated paid calls.

## Local registry
The historical Puff Academy Notion dataset contains 13 candidate addresses, six exchange labels. All 13 remain unverified for ownership and completeness. Do not publish private Notion links, address mappings, credentials, raw snapshots or personal deposit addresses to this public repository. Keep registry and outputs outside the checkout.

Registry format (synthetic example):
```json
[
  {"exchange":"synthetic","address":"0x1111111111111111111111111111111111111111","chains":["1"],"source":"synthetic fixture","attribution":"candidate","status":"unknown"}
]
```
TRON is chain 195; EVM chain IDs must be explicitly selected (1, 56, 42161, 137, 10, 8453, 43114 are enabled in this version). EVM syntax and TRON Base58Check are validated, not ownership. A multichain query is a proposed coverage scope, not evidence that an address is active on every chain. Historical operating status is retained as a label, not a current fact. A duplicate chain/address across any labels is rejected. Candidate queries require explicit opt-in; do not send private addresses to a third-party provider without authorization.

## Setup and execution
Python 3.10+, standard library. Create developer credentials in the OKX OnchainOS portal, store OKX_API_KEY, OKX_SECRET_KEY and OKX_PASSPHRASE in local environment through a secret manager. Never paste them into chat or commit them. Check current quota and permitted chains first.
```sh
python research/exchange_reserves/onchainos.py test
python research/exchange_reserves/onchainos.py snapshot --registry "$HOME/private/exchange-wallets.json" --out "$HOME/private/snapshot-001" --allow-candidates
python research/exchange_reserves/onchainos.py compare --before "$HOME/private/snapshot-001/balances.csv" --after "$HOME/private/snapshot-002/balances.csv" --out "$HOME/private/changes.csv"
```
Use fresh output directories. For verified public addresses only, omit --allow-candidates. The only network operation is signed GET to the v6 token balance endpoint, once per selected wallet-chain, paced sequentially. No retry or automatic payment. Failure produces partial status/nonzero exit. Do not infer zero balances from failures or missing tokens.

## Outputs and interpretation
Raw provider responses plus per-request timestamps, URLs, SHA-256 and status in manifest.json; balances.csv contains chain, wallet, contract, symbol, quantities, raw balance, provider price and observed USD valuation. summary.json records coverage and missing prices. Token identity is chain + contract (not symbol). Risk filtering uses provider rules; missing prices remain blank. Provider prices and completeness are not independently verified. A successful response covers only that request, not an exchange's full reserve. Requests are sequential, not atomic. Comparison reports quantity differences for matched entries only, not actual netflows, with changed labels/unmatched entries unknown. No aggregation into exchange reserve totals until attribution, canonical asset identity and coverage are independently verified. User assets, exchange-owned assets and liabilities cannot be inferred from this API.

## Next milestones
- Verify addresses from official PoR or independent public labels, and distinguish personal deposits, hot/cold wallets, contracts, custody and unknown addresses.
- Confirm supported chains per endpoint and test actual responses; cross-check native explorers, canonical token contracts and balances at common block heights.
- Historical balance endpoint is premium; implement explicit cost/entitlement review before enabling backfill. Netflow requires complete transaction coverage, direction and internal transfer handling, not just snapshot differences.
- Add BTC-native address support when verified Bitcoin addresses are available; no BTC reserve estimate from this EVM/TRON registry.
- Build hourly local collection, time-aligned charts and integration with Taiwan USDT premium research after live validation.

## Official documentation
- https://web3.okx.com/onchainos/dev-docs/home/api-access-and-usage
- https://web3.okx.com/onchainos/dev-docs/market/balance-total-token-balances
- https://web3.okx.com/onchainos/dev-docs/home/supported-chain
- https://web3.okx.com/onchainos/dev-docs/market/onchaindata-block-address-balance-history

Synthetic tests only; no live OKX credential or response was used during authoring.
