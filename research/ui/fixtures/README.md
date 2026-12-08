# Xiaojibc — synthetic research fixture

繁體中文：這是測試用資料，並非即時行情或投資建議。

English: This page contains synthetic test inputs, not live market prices or investment advice.

## Weekly DCA

| Asset | Allocation | Weekly USD |
|---|---:|---:|
| BTC | 70% | 35.00 |
| BNB | 30% | 15.00 |

52 weeks × USD 50 = USD 2,600 principal.

![Synthetic allocation chart](allocation.svg)

```python
from decimal import Decimal
weekly = Decimal("50")
btc = weekly * Decimal("0.70")
```

[Source fixture](dca.json) · [Contribute via GitHub](https://github.com/metaverse-digital-creative/xiaojibc/issues)
