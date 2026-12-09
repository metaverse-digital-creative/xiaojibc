"""Read-only Taiwan premium dashboard. Python 3.10+, standard library."""
import argparse
import hashlib
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Taipei")
MAX = "https://max-api.maicoin.com/api/v2/tickers/usdttwd"
BOT = "https://rate.bot.com.tw/xrt/quote/day/USD/spot/"
D = Decimal
LIMIT = 2_000_000
NAMES = ("天降機緣", "大機緣", "小機緣", "心如止水", "微風吹拂",
         "風起雲湧", "機緣初現", "機緣將至", "亂世機緣")
COLORS = ("#047857", "#15803d", "#4ade80", "#94a3b8", "#a3a3a3",
          "#d4b65c", "#e99a35", "#ea580c", "#dc2626")


def positive(x):
    n = D(str(x))
    if not n.is_finite() or n <= 0:
        raise ValueError("invalid positive price")
    return n


def ticker(raw):
    r = json.loads(raw)
    ts = D(str(r["at"]))
    if not ts.is_finite() or ts != int(ts):
        raise ValueError("invalid ticker time")
    return positive(r["last"]), datetime.fromtimestamp(int(ts), timezone.utc)


class Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def bank(raw):
    p = Rows()
    p.feed(raw.decode("utf-8-sig"))
    quotes = {}
    for row in p.rows:
        if not any(re.search(r"\bUSD\b", c) for c in row):
            continue
        stamps = re.findall(r"\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}", " ".join(row))
        if len(set(stamps)) != 1 or len(row) < 6:
            raise ValueError("ambiguous bank quote")
        if not all(re.fullmatch(r"\d+(?:\.\d+)?", c) for c in row[-4:]):
            raise ValueError("unexpected bank columns")
        stamp = datetime.strptime(stamps[0], "%Y/%m/%d %H:%M:%S").replace(tzinfo=TZ)
        buy, sell = map(positive, row[-2:])
        if buy > sell or (stamp in quotes and quotes[stamp] != (buy, sell)):
            raise ValueError("invalid or conflicting bank quote")
        quotes[stamp] = (buy, sell)
    if not quotes:
        raise ValueError("no timestamped USD bank quote")
    t = max(quotes)
    return *quotes[t], t


def realm(p):
    # Boundary convention: <= -1 belongs to 1; all other thresholds start next band.
    if p <= D("-1"):
        return 1
    return 2 + sum(p >= D(x) for x in ("-.5", "-.25", ".10", ".25", ".50", "1", "2"))


def snapshot(m, b, now):
    price, mt = m
    buy, sell, bt = b
    mid = (buy + sell) / 2
    s = dict(status="STALE", observed_at=now.astimezone(TZ).isoformat(),
             max_at=mt.astimezone(TZ).isoformat(), bot_at=bt.astimezone(TZ).isoformat(),
             sources={"max": MAX, "bot": BOT}, reason="source timestamps outside freshness policy")
    if not (timedelta(0) <= now-mt <= timedelta(minutes=15)
            and timedelta(0) <= now-bt <= timedelta(hours=1)
            and abs(mt-bt) <= timedelta(hours=1)):
        return s
    p = (price / mid - 1) * 100
    r = realm(p)
    s.update(status="FRESH", max_last=str(price), bot_buy=str(buy), bot_sell=str(sell),
             bot_mid=str(mid), premium_pct=str(p), diff_twd=str(price-mid),
             realm_id=r, realm_name=NAMES[r-1], reason="")
    return s


def fetch(url):
    req = Request(url, headers={"User-Agent": "xiaojibc-public-research/0.1",
                                "Cache-Control": "no-cache"})
    with urlopen(req, timeout=20) as r:
        raw = r.read(LIMIT+1)
    if len(raw) > LIMIT:
        raise ValueError("response too large")
    return raw


def collect():
    hashes = {}
    try:
        m = fetch(MAX)
        hashes["max_sha256"] = hashlib.sha256(m).hexdigest()
        b = fetch(BOT)
        hashes["bot_sha256"] = hashlib.sha256(b).hexdigest()
        s = snapshot(ticker(m), bank(b), datetime.now(timezone.utc))
    except Exception as e:
        s = dict(status="DATA UNAVAILABLE", reason=type(e).__name__,
                 observed_at=datetime.now(TZ).isoformat(), sources={"max": MAX, "bot": BOT})
    s["response_hashes"] = hashes
    return s


def render(s):
    fresh = s["status"] == "FRESH"
    value = format(D(s["premium_pct"]), "+.4f") + "%" if fresh else "—"
    title = s["realm_name"] if fresh else "等待可信機緣"
    selected = s["realm_id"] if fresh else 0
    color = COLORS[selected-1] if selected else "#94a3b8"
    stamp = s.get("observed_at", "尚未執行")
    max_text = ("MAX USDT/TWD: " + s["max_last"]) if fresh else "MAX: not verified / unavailable"
    bot_text = ("BOT USD spot midpoint: " + s["bot_mid"]) if fresh else "BOT: not verified / unavailable"
    times = ("MAX " + s["max_at"][11:19] + " / BOT " + s["bot_at"][11:19] + " (UTC+8)"
             if "max_at" in s and "bot_at" in s else "Source timestamps unavailable")
    bars = "".join(f'<rect x="{28+i*60}" y="135" width="56" height="20" rx="3" fill="{c}" opacity="{1 if selected==i+1 else .5}"/><text x="{56+i*60}" y="170" text-anchor="middle" font-size="11">{i+1}</text>' for i,c in enumerate(COLORS))
    marker = f'<path d="M{50+(selected-1)*60} 124 h12 l-6 9 z" fill="#f8fafc"/>' if selected else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="600" height="290" viewBox="0 0 600 290" role="img">
<title>帥小吉・九重機緣 Taiwan USDT premium — {escape(s["status"])}</title>
<rect width="600" height="290" rx="12" fill="#111827"/>
<g font-family="system-ui, sans-serif" fill="#f8fafc">
<text x="28" y="35" font-size="20" font-weight="bold">帥小吉・九重機緣｜台灣</text>
<text x="572" y="35" text-anchor="end" font-size="11" fill="#cbd5e1">{escape(s["status"])}</text>
<text x="28" y="92" font-size="40" font-weight="bold" fill="{color}">{escape(value)}</text>
<text x="28" y="115" font-size="15">{escape(title)}</text>
{bars}{marker}
<text x="28" y="190" font-size="12">天降機緣</text><text x="572" y="190" text-anchor="end" font-size="12">亂世機緣</text>
<text x="28" y="213" font-size="13">{escape(max_text)}</text>
<text x="28" y="233" font-size="13">{escape(bot_text)}</text>
<text x="28" y="252" font-size="11" fill="#cbd5e1">{escape(times)}</text>
<text x="28" y="272" font-size="11" fill="#cbd5e1">Checked: {escape(stamp)} | Research, not a trading signal</text>
</g></svg>
'''


def write(s, out):
    out.mkdir(parents=True, exist_ok=True)
    (out/"premium-tw.svg").write_text(render(s), encoding="utf-8")
    (out/"premium-tw.json").write_text(json.dumps(s, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


class Tests(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual([realm(D(p)) for p in ("-2","-1","-.9","-.5","-.25",".1",".25",".5","1","2")],
                         [1,1,2,3,4,5,6,7,8,9])

    def test_parsers_and_premium(self):
        t = datetime(2026,12,9,14,tzinfo=TZ)
        m = ticker(json.dumps(dict(at=int(t.timestamp()),last="33.06")))
        b = bank(b"<table><tr><td>2026/12/09 13:59:00</td><td>USD</td><td>32.5</td><td>33.5</td><td>32.98</td><td>33.08</td></tr></table>")
        s = snapshot(m,b,t)
        self.assertEqual(s["status"],"FRESH")
        self.assertEqual(s["realm_id"],4)
        self.assertAlmostEqual(float(s["premium_pct"]),.0908265)
        self.assertIn("+0.0908%",render(s))

    def test_stale_and_future(self):
        t = datetime(2026,12,9,14,tzinfo=TZ)
        for mt, bt in [(t-timedelta(minutes=16),t),(t,t-timedelta(hours=2)),(t+timedelta(seconds=1),t)]:
            s = snapshot((D("33.06"),mt),(D("32.98"),D("33.08"),bt),t)
            self.assertEqual(s["status"],"STALE")
            self.assertNotIn("premium_pct",s)
            self.assertNotIn("+0.0908%",render(s))

    def test_invalid_data(self):
        for raw in ('{"at":1,"last":"NaN"}','{"at":1,"last":"0"}'):
            with self.assertRaises(ValueError):
                ticker(raw)
        with self.assertRaises(ValueError):
            bank(b"<html>no timestamp</html>")

    def test_svg_safe(self):
        import xml.etree.ElementTree as ET
        s = dict(status="DATA UNAVAILABLE",observed_at="<bad & text>")
        ET.fromstring(render(s))
        self.assertNotIn("premium_pct",s)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("assets"))
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--bootstrap", action="store_true")
    args = p.parse_args()
    if args.self_test:
        unittest.main(argv=["tests"])
    s = dict(status="DATA UNAVAILABLE", reason="not yet collected", sources={"max": MAX,"bot":BOT}) if args.bootstrap else collect()
    write(s,args.out)
    print(json.dumps(s,ensure_ascii=False))
