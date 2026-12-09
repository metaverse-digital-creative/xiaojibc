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
            reference_now = datetime.now(timezone.utc)
            reference = indicative(parsed["max"], mq, reference_now)
            if reference is not None:
                s["status"] = "INDICATIVE"
                s["observed_at"] = reference_now.astimezone(TZ).isoformat()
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


CACHE_NAME = "premium-tw-fallback.json"


def aware_time(value):
    t = datetime.fromisoformat(value)
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("cache timestamp missing timezone")
    return t


def cache_record(s):
    """Store only a complete successful snapshot, never re-stamp old quotes."""
    status = s["status"]
    if status not in ("FRESH", "INDICATIVE"):
        return None
    d = s["diagnostics"]
    m = s["source_quotes"]["max"]
    if status == "FRESH":
        fx = {"buy": s["bot_buy"], "sell": s["bot_sell"],
              "source_time": s["bot_at"], "source": s["sources"]["bot"],
              "timestamp_kind": "official_quote", "sha256": d["bot"]["sha256"]}
    else:
        i = s["indicative"]
        fx = {"buy": i["buy"], "sell": i["sell"],
              "source_time": i["mirror_changed_at"], "source": i["source"],
              "timestamp_kind": "mirror_detection", "sha256": d["bot_mirror"]["sha256"]}
    return {"schema_version": 1, "original_status": status,
            "observed_at": s["observed_at"],
            "max": {"last": m["last"], "source_time": m["source_time"],
                    "source": MAX, "sha256": d["max"]["sha256"]}, "fx": fx}


def validate_cache(c, now):
    if c.get("schema_version") != 1 or c.get("original_status") not in ("FRESH","INDICATIVE"):
        raise ValueError("invalid cache version/status")
    m, f = c["max"], c["fx"]
    if m["source"] != MAX:
        raise ValueError("invalid cached MAX source")
    if c["original_status"] == "FRESH":
        if f["timestamp_kind"] != "official_quote" or f["source"] not in (BOT,BOT_HOME)+BOT_ALTERNATES:
            raise ValueError("invalid cached official source")
    elif f["timestamp_kind"] != "mirror_detection" or f["source"] != MIRROR:
        raise ValueError("invalid cached mirror source")
    for q in (m,f):
        if not re.fullmatch(r"[a-f0-9]{64}", q["sha256"]):
            raise ValueError("invalid response hash")
    mt, ft, ct = map(aware_time, (m["source_time"],f["source_time"],c["observed_at"]))
    if not (ct <= now and timedelta(0) <= ct-mt <= timedelta(minutes=15)
            and timedelta(0) <= ct-ft <= timedelta(hours=1)
            and abs(mt-ft) <= timedelta(hours=1)):
        raise ValueError("invalid original cache observation times")
    price,buy,sell = map(positive, (m["last"],f["buy"],f["sell"]))
    if buy > sell:
        raise ValueError("invalid cached spread")
    return price,buy,sell,mt,ft


def apply_cache(s, previous, now):
    """Return the displayed snapshot and persistent last complete snapshot."""
    previous_ok = None
    if previous is not None:
        try:
            validate_cache(previous, now)
            previous_ok = previous
        except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError):
            s["cache_error"] = "invalid saved snapshot"
    if s["status"] in ("FRESH","INDICATIVE"):
        new = cache_record(s)
        validate_cache(new, now)
        # Never roll back the most recent successful capture.
        if previous_ok and aware_time(previous_ok["observed_at"]) > aware_time(new["observed_at"]):
            return s, previous_ok
        return s,new
    if previous_ok is None:
        return s,None
    price,buy,sell,mt,ft = validate_cache(previous_ok, now)
    eligible = (timedelta(0) <= now-mt <= timedelta(minutes=15)
                and timedelta(0) <= now-ft <= timedelta(hours=1))
    s["live_status"] = s["status"]
    s["status"] = "FALLBACK" if eligible else "LAST KNOWN"
    s["fallback"] = {"snapshot": previous_ok, "age_seconds":
                     {"max": round((now-mt).total_seconds(),3),
                      "fx": round((now-ft).total_seconds(),3)}}
    mid = (buy+sell)/2
    if eligible:
        s["fallback"]["cached_premium_pct"] = str((price/mid-1)*100)
    return s,previous_ok


# Reader-facing research directions, indexed by the existing realm() thresholds.
# These are not trade instructions. Reference data never establishes a formal realm.
REALM_ACTIONS = (
    ("換匯折價顯著", "有待入場的 TWD？先核對換匯成本與脫鉤風險。"),
    ("換匯折價擴大", "比較實際成交價、手續費及穩定幣風險。"),
    ("出現小幅折價", "觀察換匯成本是否真的低於平常。"),
    ("接近平價", "平常心，觀察日常修行計畫是否照常。"),
    ("靈石微漲", "不必心急，觀察換匯成本及原有修行計畫。"),
    ("溢價逐漸升高", "觀察資金需求、交易深度與價差變化。"),
    ("市場需求可能升溫", "手握靈石的道友可觀察資金流與市場風險。"),
    ("溢價偏高", "留意市場異動，核對流動性與交易成本。"),
    ("溢價異常", "優先核對資料、脫鉤及交易所風險。"),
)


def realm_view(s):
    """Map the displayed value without promoting estimates to formal realms."""
    status = s["status"]
    if status == "FRESH":
        index = realm(D(s["premium_pct"]))
        prefix = "正式"
    elif status == "INDICATIVE" and s.get("indicative"):
        index = realm(D(s["indicative"]["premium_pct"]))
        prefix = "參考"
    elif status == "FALLBACK" and s.get("fallback"):
        index = realm(D(s["fallback"]["cached_premium_pct"]))
        prefix = "備援參考"
    else:
        return 0, "暫不判定境界", "等待有效報價，先確認來源與時間。"
    meaning, action = REALM_ACTIONS[index-1]
    return index, f"{prefix}第 {index} 境・{NAMES[index-1]}｜{meaning}", action


def display_time(raw):
    """Human-facing Taiwan time, without ISO offset or fractional seconds."""
    if not raw:
        return "尚無資料"
    try:
        return aware_time(raw).astimezone(TZ).strftime("%Y/%m/%d %H:%M:%S")
    except (ValueError, TypeError, AttributeError):
        return "時間未驗證"


def render(s):
    status = s["status"]
    fresh = status == "FRESH"
    estimate = s.get("indicative") if status == "INDICATIVE" else None
    fallback = s.get("fallback")
    labels = {
        "FRESH": "正式數據", "INDICATIVE": "參考數據",
        "FALLBACK": "備援數據", "LAST KNOWN": "歷史報價",
        "STALE": "資料過期", "DATA UNAVAILABLE": "等待數據",
    }
    label = labels.get(status, "等待數據")
    value = "—"
    subtitle = "報價不足，暫不判定境界"
    selected = s["realm_id"] if fresh else 0
    if fresh:
        value = format(D(s["premium_pct"]), "+.4f") + "%"
        subtitle = s["realm_name"]
    elif estimate:
        value = "~" + format(D(estimate["premium_pct"]), "+.4f") + "%"
        subtitle = "參考溢價｜非正式境界"
    elif fallback:
        if status == "FALLBACK":
            value = "~" + format(D(fallback["cached_premium_pct"]), "+.4f") + "%"
            subtitle = "備援溢價｜非正式境界"
        else:
            subtitle = "歷史價格｜已過期，不判定境界"
    elif status == "STALE":
        subtitle = "資料已過期，暫不判定境界"

    quotes = s.get("source_quotes", {})
    mq, bq = quotes.get("max", {}), quotes.get("bot", {})
    max_price, max_time = "暫無有效報價", "尚無有效時間"
    fx_price, fx_time = "暫無有效報價", "尚無有效時間"
    fx_label, fx_time_label = "台銀美元即期中間價", "台銀掛牌時間"
    if mq.get("fresh") and "last" in mq:
        max_price, max_time = mq["last"], display_time(mq.get("source_time"))
    if bq.get("fresh") and "mid" in bq:
        fx_price, fx_time = bq["mid"], display_time(bq.get("source_time"))
    if fresh:
        max_price, max_time = s["max_last"], display_time(s.get("max_at"))
        fx_price, fx_time = s["bot_mid"], display_time(s.get("bot_at"))
    if estimate:
        fx_label = "台銀美元中間價（HaoRate 轉載）"
        fx_price = estimate["reference_mid"]
        fx_time_label = "轉載偵測到匯率變動"
        fx_time = display_time(estimate.get("mirror_changed_at"))
    extra = ""
    if fallback:
        cm, cf = fallback["snapshot"]["max"], fallback["snapshot"]["fx"]
        max_price, max_time = cm["last"], display_time(cm["source_time"])
        fx_price = str((D(cf["buy"])+D(cf["sell"]))/2)
        mirrored = cf["timestamp_kind"] == "mirror_detection"
        fx_label = "備援美元中間價" + ("（HaoRate 轉載）" if mirrored else "（台銀）")
        fx_time_label = "轉載偵測到匯率變動" if mirrored else "原始掛牌時間"
        fx_time = display_time(cf["source_time"])
        if mq.get("fresh") and "last" in mq:
            extra = "另有最新 MAX 報價：" + mq["last"] + "｜" + display_time(mq["source_time"])
    max_label = "備援靈石價格（MAX）" if fallback else "靈石價格（MAX）"
    def price_text(p):
        return p + " 元" if re.fullmatch(r"\d+(?:\.\d+)?", p) else p
    mapped, interpretation, action = realm_view(s)
    color = COLORS[selected-1] if selected else "#cbd5e1"
    status_color = "#86efac" if fresh else ("#fde68a" if estimate or status == "FALLBACK" else "#cbd5e1")
    bars = "".join(
        f'<rect x="{28+i*60}" y="151" width="56" height="18" rx="4" fill="{c}" opacity="{1 if selected==i+1 else .52}"/>'
        f'<text x="{56+i*60}" y="187" text-anchor="middle" font-size="12">{i+1}</text>'
        for i,c in enumerate(COLORS))
    marker = f'<path d="M{50+(selected-1)*60} 140 h12 l-6 9 z" fill="#f8fafc"/>' if selected else ""
    if mapped and not selected:
        marker = f'<rect x="{26+(mapped-1)*60}" y="149" width="60" height="22" rx="5" fill="none" stroke="#fde68a" stroke-width="2" stroke-dasharray="4 3"/>'
    check = display_time(s.get("observed_at"))
    extra_line = (f'<text x="28" y="425" font-size="12" fill="#cbd5e1">{escape(extra)}</text>' if extra else "")
    footer_y = 451 if extra else 425
    height = footer_y + 33
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="600" height="{height}" viewBox="0 0 600 {height}" role="img">
<title>帥小吉・九重機緣｜台灣・{escape(label)}</title>
<rect width="600" height="{height}" rx="14" fill="#111827"/>
<g font-family="system-ui, sans-serif" fill="#f8fafc">
<text x="28" y="34" font-size="20" font-weight="bold">帥小吉・九重機緣｜台灣</text>
<text x="572" y="34" text-anchor="end" font-size="13" fill="{status_color}">{escape(label)}</text>
<text x="28" y="60" font-size="12" fill="#cbd5e1">凡間資金：TWD　｜　靈石：USDT</text>
<text x="28" y="109" font-size="40" font-weight="bold" fill="{color}">{escape(value)}</text>
<text x="28" y="133" font-size="16">{escape(subtitle)}</text>
{bars}{marker}
<text x="28" y="207" font-size="12">天降機緣</text><text x="572" y="207" text-anchor="end" font-size="12">亂世機緣</text>
<rect x="24" y="219" width="552" height="72" rx="8" fill="#1e293b"/>
<text x="36" y="242" font-size="15" font-weight="bold" fill="{status_color}">{escape(interpretation)}</text>
<text x="36" y="263" font-size="12" fill="#cbd5e1">帥小吉曰・觀察方向</text>
<text x="36" y="282" font-size="13">{escape(action)}</text>
<path d="M28 300 H572" stroke="#334155"/>
<text x="28" y="319" font-size="14">{escape(max_label)}</text>
<text x="572" y="319" text-anchor="end" font-size="18" font-weight="bold">{escape(price_text(max_price))}</text>
<text x="28" y="339" font-size="12" fill="#cbd5e1">MAX 行情時間：{escape(max_time)}</text>
<text x="28" y="365" font-size="14">{escape(fx_label)}</text>
<text x="572" y="365" text-anchor="end" font-size="18" font-weight="bold">{escape(price_text(fx_price))}</text>
<text x="28" y="385" font-size="12" fill="#cbd5e1">{escape(fx_time_label)}：{escape(fx_time)}</text>
<text x="28" y="405" font-size="12" fill="#cbd5e1">本次檢查：{escape(check)}（台灣時間）</text>
{extra_line}
<text x="28" y="{footer_y}" font-size="12" fill="#cbd5e1">研究參考，非交易指令｜請以來源時間確認時效</text>
</g></svg>
'''


def write(s, out):
    out.mkdir(parents=True, exist_ok=True)
    (out/"premium-tw.svg").write_text(render(s), encoding="utf-8")
    (out/"premium-tw.json").write_text(json.dumps(s, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


class Tests(unittest.TestCase):
    @staticmethod
    def cache_fixture():
        t = datetime(2026,12,9,14,tzinfo=TZ)
        s = snapshot((D("33.06"),t),(D("32.98"),D("33.08"),t),t)
        s["source_quotes"] = {"max": {"last":"33.06","source_time":t.isoformat()}}
        s["diagnostics"] = {"max":{"sha256":"a"*64},"bot":{"sha256":"b"*64}}
        return s,t

    def test_cache_live_and_fallback(self):
        s,t = self.cache_fixture()
        live,c = apply_cache(s,None,t)
        self.assertEqual(live["status"],"FRESH")
        replay,saved = apply_cache(dict(status="DATA UNAVAILABLE"),c,t+timedelta(minutes=5))
        self.assertEqual(replay["status"],"FALLBACK")
        self.assertEqual(saved,c)
        self.assertEqual(saved["observed_at"],t.isoformat())
        self.assertNotIn("realm_id",replay)
        self.assertIn("~+0.0908%",render(replay))

    def test_cache_stale_and_invalid(self):
        s,t = self.cache_fixture()
        c = cache_record(s)
        stale,saved = apply_cache(dict(status="DATA UNAVAILABLE"),c,t+timedelta(hours=2))
        self.assertEqual(stale["status"],"LAST KNOWN")
        self.assertNotIn("cached_premium_pct",stale["fallback"])
        self.assertNotIn("+0.0908%",render(stale))
        self.assertIn("備援靈石價格（MAX）",render(stale))
        self.assertIn("33.06 元",render(stale))
        self.assertEqual(saved,c)
        for bad in (dict(c,schema_version=2),dict(c,observed_at=(t+timedelta(days=1)).isoformat()),
                    dict(c,fx=dict(c["fx"],buy="NaN")),dict(c,fx=dict(c["fx"],sha256="bad"))):
            unavailable,saved = apply_cache(dict(status="DATA UNAVAILABLE"),bad,t)
            self.assertEqual(unavailable["status"],"DATA UNAVAILABLE")
            self.assertIsNone(saved)

    def test_mirror_cache_never_upgrades(self):
        s,t = self.cache_fixture()
        s.update(status="INDICATIVE", indicative=indicative((D("33.06"),t),(D("32.98"),D("33.08"),t),t))
        s["diagnostics"]["bot_mirror"] = {"sha256":"c"*64}
        c = cache_record(s)
        replay,saved = apply_cache(dict(status="STALE"),c,t+timedelta(minutes=1))
        self.assertEqual(replay["status"],"FALLBACK")
        self.assertEqual(saved["fx"]["timestamp_kind"],"mirror_detection")
        self.assertNotIn("realm_id",replay)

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
        self.assertIn("靈石價格（MAX）", render(s))
        self.assertIn("33.06 元", render(s))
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

    def test_realm_view_maps_all_statuses(self):
        points = ("-1","-.75","-.5","-.25",".10",".25",".50","1","2")
        for idx, point in enumerate(points,1):
            for status in ("FRESH","INDICATIVE","FALLBACK"):
                s = dict(status=status, premium_pct=point, realm_id=idx, realm_name=NAMES[idx-1],
                         indicative={"premium_pct":point},
                         fallback={"cached_premium_pct":point})
                n, label, action = realm_view(s)
                self.assertEqual(n,idx)
                self.assertIn(NAMES[idx-1],label)
                self.assertTrue(action)
                self.assertEqual(label.startswith("正式"),status=="FRESH")
        for status in ("LAST KNOWN","STALE","DATA UNAVAILABLE"):
            self.assertEqual(realm_view(dict(status=status))[0],0)
        t = datetime(2026,12,9,14,tzinfo=TZ)
        i = indicative((D("33.08"),t),(D("32.94"),D("33.09"),t),t)
        svg = render(dict(status="INDICATIVE",indicative=i,observed_at=t.isoformat()))
        self.assertIn("參考第 5 境・微風吹拂",svg)
        self.assertIn("不必心急",svg)
        self.assertIn('stroke-dasharray="4 3"',svg)
        self.assertNotIn("正式第 5 境",svg)
        self.assertNotIn('<path d="M290 140',svg)
        self.assertNotIn("realm_id",i)

    def test_localized_svg_labels_and_times(self):
        t = datetime(2026,12,9,14,tzinfo=TZ)
        s = snapshot((D("33.06"),t),(D("32.98"),D("33.08"),t),t)
        for status in ("FRESH","INDICATIVE","FALLBACK","LAST KNOWN","STALE","DATA UNAVAILABLE"):
            if status == "FRESH":
                current = s
            elif status == "INDICATIVE":
                current = dict(status=status, observed_at=t.isoformat(),
                               indicative=indicative((D("33.06"),t),(D("32.98"),D("33.08"),t),t))
            else:
                current = dict(status=status, observed_at=t.isoformat())
            svg = render(current)
            self.assertIn("本次檢查：2026/12/09 14:00:00（台灣時間）",svg)
            self.assertNotIn("Checked:",svg)
            self.assertNotIn("Mirror change detected",svg)
            self.assertNotIn("T14:00",svg)
            if status != "FRESH":
                self.assertNotIn('<path d="M230 140',svg)
        self.assertEqual(display_time("2026-12-09T06:00:00.123456+00:00"),"2026/12/09 14:00:00")
        self.assertEqual(display_time("bad"),"時間未驗證")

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
    p.add_argument("--fallback", type=Path, default=Path("assets")/CACHE_NAME)
    args = p.parse_args()
    if args.self_test:
        unittest.main(argv=["tests"])
    s = dict(status="DATA UNAVAILABLE", reason="not yet collected", sources={"max": MAX,"bot":BOT}) if args.bootstrap else collect()
    if not args.bootstrap:
        previous = None
        if args.fallback.exists():
            try:
                previous = json.loads(args.fallback.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                s["cache_error"] = "unreadable saved snapshot"
        s, saved = apply_cache(s, previous, datetime.now(timezone.utc))
    else:
        saved = None
    write(s,args.out)
    if saved is not None:
        (args.out/CACHE_NAME).write_text(json.dumps(saved,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(s,ensure_ascii=False))
