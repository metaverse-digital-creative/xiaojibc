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
BOT = "https://rate.bot.com.tw/xrt?Lang=zh-TW"
BOT_ALTERNATES = ("https://rate.bot.com.tw/xrt?mode=desktop", "https://rate.bot.com.tw/xrt/all/day?Lang=zh-TW", "https://rate.bot.com.tw/xrt?page=print")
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
        self.attrs, self.document = {}, []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = []
            self.attrs = dict(attrs)

    def handle_data(self, data):
        self.document.append(data)
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.row.append((self.attrs, " ".join(" ".join(self.cell).split())))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def bank(raw):
    """Read explicitly labelled USD spot cells and BOT's own quote time.

    Current quote page includes both business and non-business hours.
    Never substitute cash rates, download time or the current clock.
    """
    p = Rows()
    p.feed(raw.decode("utf-8-sig"))
    # Strip whitespace between label characters and normalize Unicode forms.
    # Only explicit bank-labelled quote times are accepted, not arbitrary dates.
    import unicodedata
    doc = unicodedata.normalize("NFKC", " ".join(p.document))
    doc = re.sub(r"[\s\u200b\u200c\u200d\ufeff]+", "", doc)
    matches = re.findall(
        r"(?:牌價最新)?掛牌時間[:：]?(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})(\d{1,2}):(\d{2})(?::(\d{2}))?",
        doc)
    times = {datetime(int(y), int(m), int(d), int(h), int(mi), int(sec or 0),
                      tzinfo=TZ) for y,m,d,h,mi,sec in matches}
    if len(times) != 1:
        raise ValueError("BOT labelled quote timestamp count=" + str(len(times)))
    t = next(iter(times))
    pairs = set()
    for row in p.rows:
        if not any(re.search(r"\bUSD\b", cell) for _, cell in row):
            continue
        values = {"本行即期買入": set(), "本行即期賣出": set()}
        for attrs, cell in row:
            label = attrs.get("data-table")
            if label not in values:
                continue
            if not re.fullmatch(r"\d+(?:\.\d+)?", cell):
                raise ValueError("invalid labelled BOT spot rate")
            values[label].add(positive(cell))
        if not any(values.values()):
            continue
        if any(len(v) != 1 for v in values.values()):
            raise ValueError("missing or conflicting BOT spot cells")
        buy, sell = (next(iter(values[k])) for k in ("本行即期買入", "本行即期賣出"))
        if buy > sell:
            raise ValueError("invalid BOT spot spread")
        pairs.add((buy, sell))
    if len(pairs) != 1:
        raise ValueError("missing or conflicting USD spot quote")
    buy, sell = next(iter(pairs))
    return buy, sell, t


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


BOT_HOME = "https://www.bot.com.tw/tw/personal-banking"


def bank_home(raw):
    """Official BOT personal banking page's USD quote panel only."""
    import unicodedata
    p = Rows()
    p.feed(raw.decode("utf-8-sig"))
    doc = unicodedata.normalize("NFKC", " ".join(p.document))
    doc = re.sub(r"[\s\u200b\u200c\u200d\ufeff]+", "", doc)
    panels = re.findall(r"美金USD現金買進[\d.]+現金賣出[\d.]+即期買進(\d+(?:\.\d+)?)即期賣出(\d+(?:\.\d+)?)", doc)
    times = re.findall(r"掛牌時間[:：](\d{4})/(\d{2})/(\d{2})(\d{2}):(\d{2})(?::(\d{2}))?更新", doc)
    pairs = {(positive(b), positive(s)) for b,s in panels}
    stamps = {datetime(int(y),int(m),int(d),int(h),int(mi),int(sec or 0),tzinfo=TZ)
              for y,m,d,h,mi,sec in times}
    if len(pairs) != 1 or len(stamps) != 1:
        raise ValueError("BOT home USD panel/time counts=" + str(len(pairs)) + "/" + str(len(stamps)))
    buy, sell = next(iter(pairs))
    if buy > sell:
        raise ValueError("invalid BOT home spot spread")
    return buy, sell, next(iter(stamps))


MIRROR = "https://raw.githubusercontent.com/haotool/app/data/public/rates/latest.json"


def mirror_quote(raw):
    """Third-party BOT CSV mirror; timestamp is mirror change-detection time."""
    r = json.loads(raw)
    if (r.get("base") != "TWD" or r.get("source") != "Taiwan Bank (臺灣銀行牌告匯率)"
            or r.get("sourceUrl") != "https://rate.bot.com.tw/xrt"):
        raise ValueError("unexpected mirror source or base")
    t = datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("mirror timestamp missing timezone")
    stamp = " ".join(r["updateTime"].split())
    update = datetime.strptime(stamp, "%Y/%m/%d %H:%M:%S").replace(tzinfo=TZ)
    if abs(t-update) > timedelta(seconds=1):
        raise ValueError("mirror timestamp mismatch")
    spot = r["details"]["USD"]["spot"]
    buy, sell = positive(spot["buy"]), positive(spot["sell"])
    if buy > sell:
        raise ValueError("invalid mirror spread")
    return buy, sell, t


def indicative(max_quote, mirror, now):
    price, mt = max_quote
    buy, sell, rt = mirror
    if not (timedelta(0) <= now-mt <= timedelta(minutes=15)
            and timedelta(0) <= now-rt <= timedelta(hours=1)
            and abs(mt-rt) <= timedelta(hours=1)):
        return None
    mid = (buy+sell)/2
    return {"reference_mid": str(mid), "buy": str(buy), "sell": str(sell),
            "premium_pct": str((price/mid-1)*100),
            "mirror_changed_at": rt.astimezone(TZ).isoformat(),
            "timestamp_kind": "mirror detection time, not official USD quote time",
            "source": MIRROR}


def bank_shape(raw):
    """Bounded structural evidence only, no provider page body."""
    p = Rows()
    p.feed(raw.decode("utf-8-sig", errors="replace"))
    doc = " ".join(p.document)
    lower = doc.lower()
    denial_markers = ("access denied", "request rejected", "request blocked", "forbidden", "reference #", "support id", "拒絕存取", "拒絕訪問")
    return {
        "response_kind": "possible access denial" if any(x in lower for x in denial_markers) else "no classified denial marker",
        "bytes": len(raw),
        "usd_rows": sum(any(re.search(r"\bUSD\b", text) for _,text in row)
                        for row in p.rows),
        "spot_labels": sorted({attrs.get("data-table", "") for row in p.rows
                               for attrs,_ in row if "即期" in attrs.get("data-table", "")})[:8],
        "quote_label_present": "掛牌" in doc,
        "date_time_candidates": len(re.findall(
            r"\d{4}[/\-]\d{1,2}[/\-]\d{1,2}\s+\d{1,2}:\d{2}", doc)),
    }


def collect():
    hashes, diagnostics, parsed = {}, {}, {}
    attempts = []
    for name, urls, parser in (("max", (MAX,), ticker),
                               ("bot", (BOT,BOT_HOME)+BOT_ALTERNATES, bank)):
        candidates = []
        for url in urls:
            stage = "fetch"
            detail = {"url": url}
            try:
                raw = fetch(url)
                detail.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                stage = "parse"
                v = (bank_home if url == BOT_HOME else parser)(raw)
                detail.update(status="PARSED", source_time=v[-1].astimezone(TZ).isoformat())
                candidates.append((v, detail))
                # Prefer primary source if fresh; try alternates only when necessary.
                age = datetime.now(timezone.utc)-v[-1]
                if timedelta(0) <= age <= timedelta(minutes=15 if name=="max" else 60):
                    attempts.append({"source": name, **detail})
                    break
            except Exception as e:
                reason = str(e) if type(e) is ValueError else type(e).__name__
                detail.update(status="ERROR", stage=stage, reason=reason[:160])
                if name == "bot" and stage == "parse":
                    detail["shape"] = bank_shape(raw)
            attempts.append({"source": name, **detail})
        if candidates:
            # Reject future timestamps when choosing among candidates; snapshot still
            # applies the strict existing age/skew checks.
            now = datetime.now(timezone.utc)
            eligible = [(v,d) for v,d in candidates if v[-1] <= now]
            v, detail = max(eligible or candidates, key=lambda x:x[0][-1])
            parsed[name] = v
            hashes[name+"_sha256"] = detail["sha256"]
            diagnostics[name] = detail
        else:
            diagnostics[name] = next(x for x in reversed(attempts) if x["source"] == name)
    now = datetime.now(timezone.utc)
    if len(parsed) == 2:
        s = snapshot(parsed["max"], parsed["bot"], now)
        s["sources"] = {name: diagnostics[name]["url"] for name in ("max","bot")}
    else:
        s = dict(status="DATA UNAVAILABLE", reason="source fetch/parse failed",
                 observed_at=now.astimezone(TZ).isoformat(), sources={"max": MAX, "bot": BOT})
    # Independently verified quotes remain visible even if the premium cannot
    # be computed. Freshness applies independently, never implies valid premium.
    quotes = {}
    for name, v in parsed.items():
        age = (now-v[-1]).total_seconds()
        fresh = 0 <= age <= (900 if name == "max" else 3600)
        q = {"source_time": v[-1].astimezone(TZ).isoformat(),
             "age_seconds": round(age, 3), "fresh": fresh}
        if fresh:
            if name == "max":
                q["last"] = str(v[0])
            else:
                q.update(buy=str(v[0]), sell=str(v[1]), mid=str((v[0]+v[1])/2))
        quotes[name] = q
    s["source_quotes"] = quotes
    if s["status"] != "FRESH" and "max" in parsed:
        detail = {"url": MIRROR, "source": "bot_mirror", "stage": "fetch"}
        try:
            raw = fetch(MIRROR)
            detail.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), stage="parse")
            mq = mirror_quote(raw)
            detail.update(status="PARSED", mirror_changed_at=mq[-1].astimezone(TZ).isoformat())
            reference = indicative(parsed["max"], mq, datetime.now(timezone.utc))
            if reference is not None:
                s["status"] = "INDICATIVE"
                s["reason"] = "official BOT quote unavailable or stale; mirror estimate only"
                s["indicative"] = reference
                s["sources"]["bot_mirror"] = MIRROR
            else:
                detail["status"] = "STALE"
        except Exception as e:
            detail.update(status="ERROR", reason=type(e).__name__)
        attempts.append(detail)
        diagnostics["bot_mirror"] = detail
    s["response_hashes"] = hashes
    s["diagnostics"] = diagnostics
    s["attempts"] = attempts
    return s


def render(s):
    fresh = s["status"] == "FRESH"
    estimate = s.get("indicative") if s["status"] == "INDICATIVE" else None
    value = format(D(s["premium_pct"]), "+.4f") + "%" if fresh else (
        "~" + format(D(estimate["premium_pct"]), "+.4f") + "%" if estimate else "—")
    title = s["realm_name"] if fresh else (
        "參考溢價・第三方台銀轉載（非正式境界）" if estimate else "溢價尚無有效基準｜等待可信機緣")
    selected = s["realm_id"] if fresh else 0
    color = COLORS[selected-1] if selected else "#94a3b8"
    stamp = s.get("observed_at", "尚未執行")
    def source_status(name):
        d = s.get("diagnostics", {}).get(name, {})
        if d.get("status") == "PARSED":
            return name.upper() + ": parsed; " + d["source_time"][:16] + " (UTC+8)"
        return name.upper() + ": " + d.get("stage", "not verified") + " / " + d.get("status", "unavailable")
    quotes = s.get("source_quotes", {})
    mq, bq = quotes.get("max", {}), quotes.get("bot", {})
    max_text = ("MAX USDT/TWD: " + s["max_last"]) if fresh else (
        "MAX USDT/TWD: " + mq["last"] + " @ " + mq["source_time"][11:19]
        if mq.get("fresh") and "last" in mq else source_status("max"))
    bot_text = ("BOT USD spot midpoint: " + s["bot_mid"]) if fresh else (
        "BOT USD/TWD midpoint: " + bq["mid"] + " @ " + bq["source_time"][11:19]
        if bq.get("fresh") and "mid" in bq else source_status("bot"))
    if estimate:
        bot_text = "BOT mirror midpoint: " + estimate["reference_mid"] + " (HaoRate)"
    times = ("MAX " + s["max_at"][11:19] + " / BOT " + s["bot_at"][11:19] + " (UTC+8)"
             if "max_at" in s and "bot_at" in s else "Source timestamps unavailable")
    if estimate:
        times = "Mirror change detected: " + estimate["mirror_changed_at"][:16] + " (UTC+8)"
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
        b = bank(self.bank_fixture())
        s = snapshot(m,b,t)
        self.assertEqual(s["status"],"FRESH")
        self.assertEqual(s["realm_id"],4)
        self.assertAlmostEqual(float(s["premium_pct"]),.0908265)
        self.assertIn("+0.0908%",render(s))

    @staticmethod
    def bank_fixture():
        # Synthetic fixture of the published quote page layout, not live prices.
        return """<span>牌價最新掛牌時間：</span><span>2026/12/09 13:59</span>
        <table><tr><td>美金 (USD) 美金 (USD)</td>
        <td data-table="本行現金買入">32.5</td>
        <td data-table="本行現金賣出">33.5</td>
        <td data-table="本行即期買入">32.98</td>
        <td data-table="本行即期賣出">33.08</td>
        <td>查詢</td><td>查詢</td><td>32.5</td><td>33.5</td>
        <td>32.98</td><td>33.08</td></tr></table>""".encode("utf-8")

    def test_bank_label_and_timestamp(self):
        buy, sell, t = bank(self.bank_fixture())
        self.assertEqual((buy, sell), (D("32.98"), D("33.08")))
        self.assertEqual(t, datetime(2026,12,9,13,59,tzinfo=TZ))
        raw = self.bank_fixture()
        with self.assertRaises(ValueError):
            bank(raw.replace("本行即期買入".encode(), b"unknown"))
        with self.assertRaises(ValueError):
            bank(raw.replace(b"2026/12/09 13:59", b"missing"))
        with self.assertRaises(ValueError):
            bank(raw.replace(b"32.98</td>", b"99</td>", 1))

    def test_mirror_estimate_is_not_official(self):
        now = datetime(2026,12,9,14,tzinfo=TZ)
        raw = json.dumps({"timestamp":now.astimezone(timezone.utc).isoformat(),
                          "updateTime":"2026/12/09 14:00:00",
                          "source":"Taiwan Bank (臺灣銀行牌告匯率)",
                          "sourceUrl":"https://rate.bot.com.tw/xrt","base":"TWD",
                          "details":{"USD":{"spot":{"buy":32.98,"sell":33.08}}}})
        q = mirror_quote(raw)
        i = indicative((D("33.06"),now),q,now)
        self.assertAlmostEqual(float(i["premium_pct"]),.0908265)
        self.assertIsNone(indicative((D("33.06"),now),q,now+timedelta(hours=2)))
        self.assertNotIn("realm_id",i)
        self.assertIn("~+0.0908%",render(dict(status="INDICATIVE",indicative=i)))
        with self.assertRaises(ValueError):
            mirror_quote(raw.replace("14:00:00","13:00:00",1))

    def test_partial_max_display(self):
        from unittest.mock import patch
        now = datetime.now(timezone.utc)
        raw = json.dumps({"at": int(now.timestamp()), "last": "33.06"}).encode()
        with patch(__name__+".fetch", side_effect=[raw]+[b"<html>Access denied</html>"]*5+[b"{}"]):
            s = collect()
        self.assertEqual(s["status"], "DATA UNAVAILABLE")
        self.assertEqual(s["source_quotes"]["max"]["last"], "33.06")
        self.assertNotIn("premium_pct", s)
        self.assertIn("MAX USDT/TWD: 33.06", render(s))
        self.assertIn("possible access denial", s["diagnostics"]["bot"]["shape"]["response_kind"])

    def test_bank_home(self):
        raw = """<h2>金融市場查詢</h2><div>美金 <b>USD</b>
        現金買進32.5 現金賣出33.5 即期買進32.98 即期賣出33.08
        </div><div>港幣 HKD 現金買進4 現金賣出5 即期買進4.1 即期賣出4.2</div>
        <span>掛牌時間：2026/12/09 13:59 更新</span>""".encode("utf-8")
        self.assertEqual(bank_home(raw),(D("32.98"),D("33.08"),
                         datetime(2026,12,9,13,59,tzinfo=TZ)))
        with self.assertRaises(ValueError):
            bank_home(raw.replace(b"USD",b"EUR"))
        with self.assertRaises(ValueError):
            bank_home(raw.replace(b"2026/12/09",b"missing"))

    def test_bank_timestamp_variants(self):
        raw = self.bank_fixture()
        for label in ("掛牌時間：", "牌價 最新 掛牌 時間 :", "牌價最新掛牌時間："):
            variant = raw.replace("牌價最新掛牌時間：".encode(), label.encode())
            self.assertEqual(bank(variant)[-1], datetime(2026,12,9,13,59,tzinfo=TZ))
        conflict = raw + "掛牌時間：2026/12/09 14:01".encode()
        with self.assertRaises(ValueError):
            bank(conflict)

    def test_independent_source_diagnostics(self):
        from unittest.mock import patch
        with patch(__name__+".fetch", side_effect=[b"{}"] + [self.bank_fixture()]*5):
            s = collect()
        self.assertEqual(s["status"], "DATA UNAVAILABLE")
        self.assertEqual(s["diagnostics"]["max"]["stage"], "parse")
        self.assertEqual(s["diagnostics"]["bot"]["status"], "PARSED")
        self.assertNotIn("premium_pct", s)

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
