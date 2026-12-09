"""Read-only Taiwan USDT premium research. Python 3.10+, standard library.
Run: python research/taiwan_usdt_premium.py --out /tmp/premium-run
Tests: python research/taiwan_usdt_premium.py --self-test
"""
import argparse
import bisect
import csv
import hashlib
import json
import re
import statistics
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Taipei")
HOUR = timedelta(hours=1)
MAX_URL = "https://max-api.maicoin.com/api/v2/k?market={market}&period=60&limit=170"
BOT_URL = "https://rate.bot.com.tw/xrt/quote/{day}/USD/spot"
D = Decimal


def number(value):
    n = D(str(value))
    if not n.is_finite():
        raise ValueError("non-finite number")
    return n


def candles(raw):
    data = json.loads(raw, parse_float=D)
    if not isinstance(data, list) or not data:
        raise ValueError("empty or unexpected MAX response")
    result = {}
    for row in data:
        if not isinstance(row, list) or len(row) != 6:
            raise ValueError("expected timestamp, O,H,L,C,V")
        ts = number(row[0])
        if ts != int(ts) or int(ts) % 3600:
            raise ValueError("unaligned Unix-second candle")
        t = datetime.fromtimestamp(int(ts), TZ)
        o, h, l, c, v = map(number, row[1:])
        if min(o, h, l, c) <= 0 or v < 0 or not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError("invalid OHLCV")
        if t in result:
            raise ValueError("duplicate candle")
        result[t] = (o, h, l, c, v)
    return result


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


def bank_quotes(raw, day):
    parser = Rows()
    parser.feed(raw.decode("utf-8-sig"))
    result = {}
    for row in parser.rows:
        if not any(re.search(r"\bUSD\b", cell) for cell in row):
            continue
        times = re.findall(r"\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}", " ".join(row))
        if not times or len(set(times)) != 1:
            raise ValueError("ambiguous/missing bank quote timestamp")
        t = datetime.strptime(times[0], "%Y/%m/%d %H:%M:%S").replace(tzinfo=TZ)
        if t.date() != day:
            raise ValueError("bank response date differs from request")
        if len(row) < 6 or not all(re.fullmatch(r"\d+(?:\.\d+)?", s) for s in row[-4:]):
            raise ValueError("unexpected bank spot columns")
        buy, sell = map(number, row[-2:])
        if not 0 < buy <= sell:
            raise ValueError("invalid bank spread")
        if t in result and result[t] != (buy, sell):
            raise ValueError("conflicting bank timestamp")
        result[t] = (buy, sell)
    return result


def compare(usdt, btc, bank, end, hours=168, stale_hours=1):
    """Each row labels candle OPEN; reference quote must precede its END."""
    if end.tzinfo is None or end != end.replace(minute=0, second=0, microsecond=0):
        raise ValueError("end must be timezone-aware and hour aligned")
    if hours < 1 or stale_hours <= 0:
        raise ValueError("invalid window")
    stamps = sorted(bank)
    rows = []
    previous = None
    for i in range(hours):
        t = end - (hours-i)*HOUR
        close = t + HOUR
        u, b = usdt.get(t), btc.get(t)
        j = bisect.bisect_left(stamps, close)-1
        q = stamps[j] if j >= 0 else None
        buy, sell = bank[q] if q is not None else (None, None)
        mid = (buy+sell)/2 if q is not None else None
        age = (close-q).total_seconds()/3600 if q is not None else None
        diff = u[3]-mid if u is not None and mid is not None else None
        premium = diff/mid*100 if diff is not None else None
        stale = age is None or age > stale_hours
        weekend = t.astimezone(TZ).weekday() >= 5
        row = dict(hour_open=t.isoformat(), hour_end=close.isoformat(),
                   bot_quote_time=q.isoformat() if q else None,
                   bot_buy=buy, bot_sell=sell, bot_mid=mid,
                   bot_age_hours=age, bot_stale=stale, weekend=weekend,
                   usdt_close=u[3] if u else None, btc_close=b[3] if b else None,
                   diff_twd=diff, premium_pct=premium,
                   btc_return_pct=None, usdt_return_pct=None,
                   bot_return_pct=None, return_diff_pp=None, premium_change_pp=None,
                   fresh_comparison=False)
        for label, candle in (("usdt",u),("btc",b)):
            for key, value in zip(("open","high","low","volume"), (candle[0],candle[1],candle[2],candle[4]) if candle else (None,)*4):
                row[label+"_"+key] = value
        if previous is not None:
            for key, price in (("btc","btc_close"),("usdt","usdt_close"),("bot","bot_mid")):
                if row[price] is not None and previous[price] is not None:
                    row[key+"_return_pct"] = (row[price]/previous[price]-1)*100
            if row["usdt_return_pct"] is not None and row["bot_return_pct"] is not None:
                row["return_diff_pp"] = row["usdt_return_pct"]-row["bot_return_pct"]
            if premium is not None and previous["premium_pct"] is not None:
                row["premium_change_pp"] = premium-previous["premium_pct"]
                row["fresh_comparison"] = not (stale or previous["bot_stale"] or weekend or previous["weekend"])
        rows.append(row)
        previous = row
    return rows


def summarize(rows):
    pairs = [(float(r["btc_return_pct"]), float(r["premium_change_pp"])) for r in rows
             if r["fresh_comparison"] and r["btc_return_pct"] is not None]
    x, y = zip(*pairs) if pairs else ([], [])
    correlation = statistics.correlation(x,y) if len(x) >= 3 and len(set(x)) > 1 and len(set(y)) > 1 else None
    return dict(hours=len(rows), missing_usdt=sum(r["usdt_close"] is None for r in rows),
                missing_btc=sum(r["btc_close"] is None for r in rows),
                missing_bank=sum(r["bot_mid"] is None for r in rows),
                stale_bank=sum(r["bot_stale"] for r in rows),
                fresh_correlation_pairs=len(pairs), pearson_btc_return_vs_premium_change=correlation)


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    end = datetime.now(TZ).replace(minute=0, second=0, microsecond=0)
    manifest = []
    errors = []
    def fetch(name, url, parse):
        entry = {"source_url":url, "file":name, "requested_at":datetime.now(TZ).isoformat()}
        manifest.append(entry)
        try:
            with urlopen(Request(url, headers={"User-Agent":"xiaojibc-research/0.1"}), timeout=20) as response:
                raw = response.read()
                entry["http_status"] = response.status
            (out/name).write_bytes(raw)
            entry.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw),
                         retrieved_at=datetime.now(TZ).isoformat())
            parsed = parse(raw)
            entry["records"] = len(parsed)
            return parsed
        except Exception as exc:
            entry["error"] = str(exc)
            errors.append(name+": "+str(exc))
            return {}
    u = fetch("usdttwd.json", MAX_URL.format(market="usdttwd"), candles)
    b = fetch("btcusdt.json", MAX_URL.format(market="btcusdt"), candles)
    bank = {}
    # Seven extra days of lookback for the latest available business-hours quote.
    for offset in range(14, -1, -1):
        day = end.date()-timedelta(days=offset)
        quotes = fetch(f"bot-{day}.html", BOT_URL.format(day=day), lambda raw:bank_quotes(raw,day))
        bank.update(quotes)
    rows = compare(u,b,bank,end)
    with (out/"hourly.csv").open("w",encoding="utf-8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows)
    summary["errors"] = errors
    summary["window_end"] = end.isoformat()
    summary["status"] = "incomplete" if errors or any(summary[k] for k in ("missing_usdt","missing_btc","missing_bank")) else "complete_with_staleness_flags"
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return 1 if summary["status"] == "incomplete" else 0


class Tests(unittest.TestCase):
    def setUp(self):
        self.t = datetime(2026,12,9,14,tzinfo=TZ)
        self.c = (D("33"),D("34"),D("32"),D("33.081"),D("100"))
        self.q = (D("32.98"),D("33.08"))

    def test_premium(self):
        r = compare({self.t:self.c},{self.t:self.c},{self.t:self.q},self.t+HOUR,1)[0]
        self.assertEqual(r["bot_mid"],D("33.03"))
        self.assertEqual(r["diff_twd"],D(".051"))
        self.assertAlmostEqual(float(r["premium_pct"]),.1544050863)

    def test_no_lookahead(self):
        end = self.t+HOUR
        r = compare({self.t:self.c},{},{end:self.q},end,1)[0]
        self.assertIsNone(r["premium_pct"])

    def test_stale_and_gap(self):
        r = compare({self.t:self.c},{},{self.t-2*HOUR:self.q},self.t+2*HOUR,2)
        self.assertTrue(r[0]["bot_stale"])
        self.assertIsNone(r[1]["usdt_return_pct"])
        self.assertEqual(summarize(r)["missing_usdt"],1)

    def test_bank_parser(self):
        raw = b"<table><tr><td>2026/12/09 14:00:00</td><td>USD</td><td>32.5</td><td>33.5</td><td>32.98</td><td>33.08</td></tr></table>"
        self.assertEqual(bank_quotes(raw,self.t.date())[self.t],self.q)
        with self.assertRaises(ValueError):
            bank_quotes(raw,(self.t-HOUR*24).date())

    def test_candle_validation(self):
        row = [int(self.t.timestamp()),33,34,32,33.081,100]
        self.assertEqual(candles(json.dumps([row]))[self.t][3],D("33.081"))
        with self.assertRaises(ValueError):
            candles(json.dumps([row,row]))

    def test_168_completed_hours(self):
        r = compare({}, {}, {}, self.t)
        self.assertEqual(len(r),168)
        self.assertEqual(r[-1]["hour_end"],self.t.isoformat())
        self.assertIsNone(r[-1]["premium_pct"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    p.add_argument("--self-test",action="store_true")
    args = p.parse_args()
    if args.self_test:
        unittest.main(argv=["tests"])
    if args.out is None:
        p.error("--out is required")
    raise SystemExit(run(args.out))
