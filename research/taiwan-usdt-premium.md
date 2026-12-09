# Taiwan USDT Premium — 小吉 research

Research question: Does BTC/USDT falling coincide with widening MAX USDT/TWD premiums relative to Bank of Taiwan USD/TWD spot quotes? This is descriptive research, not a trading signal.

## Run
Python 3.10+; standard library only.
```sh
python research/taiwan_usdt_premium.py --self-test
python research/taiwan_usdt_premium.py --out /tmp/xiaojibc-premium-001
```
Use a new output directory each time. No API keys or trading authorization.

## Data contract
- MAX USDT/TWD and BTC/USDT 60-minute OHLCV; 168 completed hours in Asia/Taipei. Request 170 candles to accommodate the incomplete hour.
- Bank of Taiwan USD spot buying/selling, individual business-hours quotes, including seven extra days of lookback. Use latest quote strictly before candle end; never use a future quote.
- Mid = (spot buy + spot sell)/2; diff = USDT close - mid; premium (%) = 100 * diff / mid.
- Return diff (percentage points) = USDT hourly return minus bank-mid hourly return. Premium change is a separate measure.
- Carry forward the last available business-hours quote with explicit age, stale (>1h) and weekend flags. This is a historical reference, not a real-time FX quote. Non-business-hours quotes and holiday-calendar integration are not yet implemented.
- Missing candles remain blank; no interpolation or substitution. Correlation uses paired fresh observations only, is descriptive, and does not prove causation. First hour has no prior return within the output window.
- A bank mid is not an executable price. USDT/USD peg deviations, fees and order-book impact are not isolated by this index.

## Evidence and outputs
Raw HTTP response files, manifest.json (URL, time, size, SHA-256, status/errors), hourly.csv, summary.json. Keep raw captures local pending source-rights review; do not commit private data. Nonzero exit for retrieval/coverage failures. A stale bank reference alone is explicitly flagged, not labeled live.

Use CSV for synchronized charts: panel 1 BTC OHLC; panel 2 USDT close and BOT mid; panel 3 premium and return-diff. Chart generation and lag/event-study extensions are future work.

## Sources
- MAX public API: https://campaign.maicoin.com/api-document
- MAX v2 K-line endpoint: https://max-api.maicoin.com/api/v2/k?market=usdttwd&period=60&limit=170
- Bank of Taiwan example daily quote history: https://rate.bot.com.tw/xrt/quote/2026-12-09/USD/spot
- External research motivation (not reproduced or imported): https://kelvinwang.info/zh-hant/blog/usdt-premium-crypto-crash/

## Validation status
Synthetic tests supplied. Live MAX K-line retrieval was not verified in the authoring environment. The bank daily quote page was inspected, but its raw HTML parser and end-to-end retrieval still require live validation. Do not treat prior conversational numbers as a verified seven-day dataset. No investment orders are authorized.
