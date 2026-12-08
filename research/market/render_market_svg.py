#!/usr/bin/env python3
"""Render static, offline market SVGs from collector snapshots; Python 3.10+."""
import argparse
import csv
import hashlib
import json
import math
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

def num(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None

def fmt(value, style="number"):
    n = num(value)
    if n is None:
        return "N/A"
    if style == "pct":
        return f"{n:+.2f}%"
    if style == "usd":
        return f"${n:,.2f}" if abs(n) >= .01 else f"${n:.8g}"
    if style == "usd_b":
        return f"${n / 1e9:,.2f}B"
    if style == "units_b":
        return f"{n / 1e9:,.2f}B units"
    return f"{n:,.2f}"

def csv_rows(root, name):
    path = root / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))

def verify_raw(root):
    """Check recorded raw bytes, not the authenticity of provider claims."""
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, list) or not manifest:
        raise ValueError("Missing raw evidence entries")
    seen = set()
    for entry in manifest:
        path = (root / entry["file"]).resolve()
        if not path.is_relative_to((root / "raw").resolve()) or path in seen:
            raise ValueError("Invalid or duplicate evidence path")
        seen.add(path)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"] or len(data) != entry["bytes"]:
            raise ValueError("Raw evidence hash or length mismatch")

def as_datetime(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Timestamp must include timezone")
    return dt.astimezone(timezone.utc)

def status(summary, evaluated_at):
    if summary.get("schema_version") != 1:
        raise ValueError("Unsupported collector schema")
    completed = as_datetime(summary["completed_utc"])
    age = (evaluated_at - completed).total_seconds()
    if age < 0:
        raise ValueError("Evaluation time precedes snapshot")
    if summary.get("status") != "complete" or summary.get("errors"):
        return "PARTIAL"
    return "STALE" if age > 36 * 3600 else "COMPLETE AT EVALUATION"

def element(parent, tag, **attrs):
    return ET.SubElement(parent, "{" + NS + "}" + tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})

def render(summary, btc, platforms, stables, history, theme, evaluated_at, synthetic=False):
    dark = theme == "dark"
    bg, fg, muted, rule, accent = ("#0d1117", "#e6edf3", "#a6b1be", "#30363d", "#79c0ff") if dark else ("#ffffff", "#172334", "#526579", "#d0d7de", "#0969da")
    state = status(summary, evaluated_at)
    cg = summary.get("global_coingecko") or {}
    sc = summary.get("defillama_snapshot") or {}
    sh = (summary.get("history") or {}).get("usd_peg_supply_native") or {}
    sm = summary.get("coingecko_stablecoins") or {}
    dom = sc.get("usd_peg_supply_dominance_pct") or {}
    root = ET.Element("{" + NS + "}svg", {"viewBox": "0 0 900 840", "width": "900", "height": "840", "role": "img", "aria-labelledby": "title desc"})
    element(root, "title", id="title").text = "Xiaojibc market intelligence"
    element(root, "desc", id="desc").text = "Static crypto market metrics; labels include snapshot time, status, units and sources."
    element(root, "rect", width=900, height=840, rx=12, fill=bg)
    def text(x, y, value, size=16, color=fg, anchor="start"):
        element(root, "text", x=x, y=y, fill=color, font_size=size, text_anchor=anchor, font_family="system-ui, sans-serif").text = str(value)
    def line(y):
        element(root, "line", x1=28, x2=872, y1=y, y2=y, stroke=rule)
    text(28, 36, "XIAOJIBC / MARKET INTELLIGENCE", 23)
    text(28, 63, ("SYNTHETIC TEST DATA | " if synthetic else "") + state, 15, accent)
    text(28, 86, "Collected through: " + summary["completed_utc"], 13, muted)
    text(28, 105, "Evaluated: " + evaluated_at.isoformat() + " | Freshness evaluated only at generation", 12, muted)
    line(119)
    for x, label, row in [(28, "Bitcoin / BTC", btc), (460, "BNB", next((p for p in platforms if p.get("id") == "binancecoin"), {}))]:
        text(x, 143, label, 17, muted)
        text(x, 176, fmt(row.get("current_price"), "usd"), 29)
        text(x, 202, "24h " + fmt(row.get("price_change_24h_pct"), "pct") + " | 7d " + fmt(row.get("price_change_7d_pct"), "pct") + " | 30d " + fmt(row.get("price_change_30d_pct"), "pct"), 14)
        text(x, 224, "Market cap " + fmt(row.get("market_cap"), "usd_b") + " | ATH " + fmt(row.get("ath_change_percentage"), "pct"), 14, muted)
    text(28, 247, "BTC share (CoinGecko): " + fmt((cg.get("market_cap_percentage") or {}).get("btc"), "pct").lstrip("+"), 14)
    line(261)
    text(28, 286, "Exchange tokens | 30-day change (CoinGecko)", 17)
    ranked = sorted((p for p in platforms if num(p.get("market_cap")) is not None), key=lambda p: (-num(p["market_cap"]), p.get("id", "")))[:6]
    for i, p in enumerate(ranked):
        y = 309 + 19*i
        text(28, y, (p.get("symbol") or "?").upper()[:15], 13)
        text(270, y, fmt(p.get("current_price"), "usd"), 13, anchor="end")
        text(490, y, fmt(p.get("market_cap"), "usd_b"), 13, anchor="end")
        text(865, y, fmt(p.get("price_change_30d_pct"), "pct"), 13, anchor="end")
    if not ranked:
        text(28, 310, "N/A — no reported market caps", 14, muted)
    line(430)
    text(28, 455, "Stablecoin liquidity", 18)
    text(28, 480, "CoinGecko reported market-cap sum: " + fmt(sm.get("market_cap_usd_sum_reported"), "usd_b"), 16)
    text(28, 503, "DefiLlama USD-peg native supply: " + fmt(sc.get("usd_peg_supply_native"), "units_b"), 16)
    text(28, 526, "USD-peg supply share: USDT " + fmt(dom.get("USDT"), "pct").lstrip("+") + " | USDC " + fmt(dom.get("USDC"), "pct").lstrip("+"), 14)
    text(28, 548, "Supply change (7 / 30 / 90 / 365d): " + " / ".join(fmt(sh.get(f"change_{d}d_pct"), "pct") for d in (7,30,90,365)), 14)
    text(28, 568, "Historical baseline: " + str(sh.get("as_of_utc") or "N/A") + " | Supply change ≠ net capital flow", 12, muted)
    points = sorted({num(r.get("timestamp")): num(r.get("usd_peg_supply_native")) for r in history if num(r.get("timestamp")) is not None and num(r.get("usd_peg_supply_native")) is not None}.items())[-90:]
    text(28, 594, "USD-peg supply | last 90 available observations", 14, muted)
    if len(points) >= 2:
        lo, hi = min(v for _,v in points), max(v for _,v in points)
        start, end = points[0][0], points[-1][0]
        coords = " ".join(f"{28+(t-start)/(end-start)*575:.2f},{662-(v-lo)/(hi-lo or 1)*55:.2f}" for t,v in points)
        element(root,"polyline",points=coords,fill="none",stroke=accent,stroke_width=2)
        text(620, 610, "Max " + fmt(hi, "units_b"), 12, muted)
        text(620, 662, "Min " + fmt(lo, "units_b"), 12, muted)
    else:
        text(28, 632, "N/A — insufficient history", 14, muted)
    line(677)
    text(28, 700, "Largest USD-peg deviations | DefiLlama (absolute, not risk ranking)", 15)
    deviations = sorted((r for r in stables if r.get("peg_type") == "peggedUSD" and num(r.get("depeg_pct")) is not None), key=lambda r:(-abs(num(r["depeg_pct"])),r.get("id","")))[:4]
    for i,r in enumerate(deviations):
        text(28 + (i%2)*432, 722+(i//2)*21, (r.get("symbol") or "?")[:20] + "  " + fmt(r["depeg_pct"],"pct"), 14)
    if not deviations:
        text(28, 722, "N/A — no reported deviations", 14, muted)
    line(755)
    text(28, 778, "Sources: CoinGecko /coins/markets, /global | DefiLlama /stablecoins, /stablecoincharts/all", 12, muted)
    text(28, 797, "Provider timestamps may differ. Missing values are N/A. Research, not trading instructions.", 12, muted)
    text(28, 816, "Static snapshot; check collection date when viewing. Source coverage is not exhaustive.", 12, muted)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"

def generate(snapshot, out, evaluated_at):
    verify_raw(snapshot)
    summary = json.loads((snapshot / "summary.json").read_text(encoding="utf-8"))
    state = status(summary, evaluated_at)
    if state != "COMPLETE AT EVALUATION":
        raise ValueError(state + ": refusing to replace existing dashboard")
    btc = csv_rows(snapshot,"bitcoin.csv")
    platforms = csv_rows(snapshot,"platform_tokens.csv")
    stables = csv_rows(snapshot,"stablecoins_defillama.csv")
    history = csv_rows(snapshot,"stablecoin_history.csv")
    if len(btc) != 1 or not platforms or not stables or not history:
        raise ValueError("Required CSV inputs missing or empty")
    outputs = {theme: render(summary,btc[0],platforms,stables,history,theme,evaluated_at) for theme in ("light","dark")}
    out.mkdir(parents=True,exist_ok=True)
    for theme,data in outputs.items():
        path = out / f"market-{theme}.svg"
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)

class Tests(unittest.TestCase):
    def setUp(self):
        self.now = as_datetime("2025-01-01T01:00:00Z")
        self.summary = {"schema_version":1,"status":"complete","completed_utc":"2025-01-01T00:00:00Z","errors":[]}

    def test_missing_and_units(self):
        self.assertEqual(fmt(None,"usd"),"N/A")
        self.assertEqual(fmt("nan"),"N/A")
        self.assertEqual(fmt(0,"pct"),"+0.00%")
        self.assertEqual(fmt(1e9,"units_b"),"1.00B units")

    def test_freshness(self):
        self.assertEqual(status(self.summary,self.now),"COMPLETE AT EVALUATION")
        self.assertEqual(status(self.summary,as_datetime("2025-01-03T00:00:00Z")),"STALE")
        self.assertEqual(status(dict(self.summary,status="partial"),self.now),"PARTIAL")

    def test_xml_escape_and_determinism(self):
        args = (self.summary,{},[],[{"symbol":"<X&Y>","peg_type":"peggedUSD","depeg_pct":-2}],[],"dark",self.now)
        a = render(*args,synthetic=True)
        self.assertEqual(a,render(*args,synthetic=True))
        self.assertIn(b"&lt;X&amp;Y&gt;",a)
        self.assertIn(b"SYNTHETIC TEST DATA",a)
        ET.fromstring(a)

    def test_chart_and_non_usd_exclusion(self):
        history=[{"timestamp":1,"usd_peg_supply_native":100},{"timestamp":2,"usd_peg_supply_native":100}]
        r=render(self.summary,{},[],[{"symbol":"EURTEST","peg_type":"peggedEUR","depeg_pct":-90}],history,"light",self.now)
        self.assertIn(b"polyline",r)
        self.assertNotIn(b"EURTEST",r)

    def test_evidence_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"raw").mkdir(); path=root/"raw/test.json"; path.write_bytes(b"{}")
            (root/"manifest.json").write_text(json.dumps([{"file":"raw/test.json","bytes":2,"sha256":hashlib.sha256(b"{}").hexdigest()}]))
            verify_raw(root); path.write_bytes(b"[]")
            with self.assertRaises(ValueError): verify_raw(root)

    def test_no_overwrite_partial(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"raw").mkdir(); (root/"raw/test.json").write_bytes(b"{}")
            (root/"manifest.json").write_text(json.dumps([{"file":"raw/test.json","bytes":2,"sha256":hashlib.sha256(b"{}").hexdigest()}]))
            (root/"summary.json").write_text(json.dumps(dict(self.summary,status="partial")))
            out=root/"out"; out.mkdir(); prior=out/"market-light.svg"; prior.write_bytes(b"old")
            with self.assertRaises(ValueError): generate(root,out,self.now)
            self.assertEqual(prior.read_bytes(),b"old")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot",type=Path)
    p.add_argument("--output",type=Path,default=Path("market_widgets"))
    p.add_argument("--as-of",help="Explicit UTC evaluation time for deterministic replay")
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    if not args.snapshot:
        p.error("--snapshot required")
    generate(args.snapshot,args.output,as_datetime(args.as_of) if args.as_of else datetime.now(timezone.utc))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
