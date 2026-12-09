"""Read-only OKX OnchainOS observed-address snapshots (Python 3.10+)."""
import argparse
import base64
import csv
import hashlib
import hmac
import json
import os
import re
import time
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

BASE = "https://web3.okx.com"
BALANCE = "/api/v6/dex/balance/all-token-balances-by-address"
D = Decimal
EVM = {"1", "56", "42161", "137", "10", "8453", "43114"}
TRON = "195"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def norm(address, chain):
    if chain in EVM:
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
            raise ValueError("invalid EVM address")
        return address.lower()
    if chain == TRON:
        if not re.fullmatch(r"T[1-9A-HJ-NP-Za-km-z]{33}", address):
            raise ValueError("invalid TRON address")
        n = 0
        for char in address:
            n = n*58 + B58.index(char)
        raw = n.to_bytes(25, "big")
        if raw[0] != 65 or hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4] != raw[-4:]:
            raise ValueError("invalid TRON checksum")
        return address
    raise ValueError("chain not enabled in v0.1")

def registry(data):
    if not isinstance(data, list) or not data:
        raise ValueError("registry must be a nonempty array")
    seen = set()
    tasks = []
    for row in data:
        if not all(isinstance(row.get(k), str) and row[k].strip() for k in ("exchange","address","source","attribution","status")):
            raise ValueError("missing registry provenance")
        if row["attribution"] not in {"candidate", "verified_public"}:
            raise ValueError("unknown attribution")
        chains = row["chains"]
        if not isinstance(chains, list) or not chains or not all(isinstance(c,str) for c in chains):
            raise ValueError("explicit chain IDs required")
        for chain in chains:
            address = norm(row["address"], chain)
            key = (chain, address)
            if key in seen:
                raise ValueError("duplicate or conflicting wallet-chain attribution")
            seen.add(key)
            tasks.append(dict(row, address=address, chain=chain))
    return tasks

def signature(secret, timestamp, target):
    return base64.b64encode(hmac.new(secret.encode(), (timestamp+"GET"+target).encode(), hashlib.sha256).digest()).decode()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Client:
    def __init__(self):
        self.key, self.secret, self.passphrase = [os.environ.get(k, "") for k in ("OKX_API_KEY","OKX_SECRET_KEY","OKX_PASSPHRASE")]
        if not all((self.key,self.secret,self.passphrase)):
            raise ValueError("configure OKX credentials in local environment")
        self.opener = build_opener(NoRedirect())

    def balance(self, address, chain):
        target = BALANCE+"?"+urlencode({"address":address,"chains":chain,"excludeRiskToken":"0"})
        stamp = utc()
        headers = {"OK-ACCESS-KEY":self.key, "OK-ACCESS-SIGN":signature(self.secret,stamp,target),
                   "OK-ACCESS-PASSPHRASE":self.passphrase,"OK-ACCESS-TIMESTAMP":stamp}
        with self.opener.open(Request(BASE+target,headers=headers,method="GET"),timeout=30) as response:
            return response.read(), BASE+target, stamp

def decimal(value):
    n = D(str(value))
    if not n.is_finite() or n < 0:
        raise ValueError("invalid balance or price")
    return n

def parse(raw, task):
    obj = json.loads(raw)
    if obj.get("code") != "0":
        raise ValueError("OKX API returned non-success")
    data = obj.get("data")
    if not isinstance(data,list) or len(data) != 1 or not isinstance(data[0].get("tokenAssets"),list):
        raise ValueError("unexpected tokenAssets response")
    seen = set()
    rows = []
    for asset in data[0]["tokenAssets"]:
        chain = asset["chainIndex"]
        address = norm(asset["address"],chain)
        if chain != task["chain"] or address != task["address"]:
            raise ValueError("response scope mismatch")
        contract = asset["tokenContractAddress"]
        if contract:
            contract = norm(contract,chain)
        if contract in seen:
            raise ValueError("duplicate token")
        seen.add(contract)
        qty = decimal(asset["balance"])
        price = decimal(asset["tokenPrice"]) if asset.get("tokenPrice") not in (None,"") else None
        risk = asset.get("isRiskToken")
        if risk is not None and not isinstance(risk,bool):
            raise ValueError("invalid risk flag")
        rows.append({"exchange_label":task["exchange"],"attribution":task["attribution"],
                     "chain":chain,"address":address,"contract":contract,"symbol":asset["symbol"],
                     "balance":str(qty),"raw_balance":asset.get("rawBalance",""),
                     "price_usd":str(price) if price is not None else "",
                     "observed_value_usd":str(qty*price) if price is not None else "",
                     "risk_flag":risk,"source":task["source"]})
    return rows

FIELDS = ["exchange_label","attribution","chain","address","contract","symbol","balance",
          "raw_balance","price_usd","observed_value_usd","risk_flag","source"]

def write_json(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")

def write_csv(path, fields, rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

def snapshot(registry_path,out,allow_candidates=False):
    raw_registry=registry_path.read_bytes()
    tasks=registry(json.loads(raw_registry))
    if not allow_candidates and any(t["attribution"]=="candidate" for t in tasks):
        raise ValueError("candidate addresses require explicit --allow-candidates; verify privacy first")
    client=Client()
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    manifest=[]
    rows=[]
    for i, task in enumerate(tasks):
        rec={"chain":task["chain"],"address":task["address"],"exchange_label":task["exchange"],
             "attribution":task["attribution"],"source":task["source"],"started_at":utc()}
        manifest.append(rec)
        try:
            raw,url,stamp=client.balance(task["address"],task["chain"])
            filename=f"response-{i:04}.json"
            (out/filename).write_bytes(raw)
            rec.update(url=url,request_timestamp=stamp,received_at=utc(),file=filename,
                       sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
            items=parse(raw,task)
            rows.extend(items)
            rec.update(status="success",records=len(items))
        except Exception as exc:
            # Avoid logging provider text or request headers that may contain secrets.
            rec.update(status="failed",error_type=type(exc).__name__)
        time.sleep(0.5)
    write_csv(out/"balances.csv",FIELDS,rows)
    failed=sum(r["status"]!="success" for r in manifest)
    write_json(out/"manifest.json",{"registry_sha256":hashlib.sha256(raw_registry).hexdigest(),
               "scope":"observed_address_balances_not_exchange_reserves","requests":manifest})
    write_json(out/"summary.json",{"wallet_chain_requests":len(tasks),"failed":failed,
               "token_rows":len(rows),"missing_prices":sum(r["price_usd"]=="" for r in rows),
               "status":"partial" if failed else "complete_for_requested_scope"})
    return int(bool(failed))

def changes(before,after):
    """Only compare matched assets; absence is unknown, never zero or netflow."""
    def index(rows):
        result={}
        for row in rows:
            key=tuple(row[k] for k in ("chain","address","contract"))
            if key in result:
                raise ValueError("duplicate snapshot asset")
            result[key]=row
        return result
    left,right=index(before),index(after)
    output=[]
    for key in sorted(left.keys()|right.keys()):
        a,b=left.get(key),right.get(key)
        comparable=a is not None and b is not None and all(a[k]==b[k] for k in ("exchange_label","attribution"))
        output.append(dict(zip(("chain","address","contract"),key),
                           exchange_label=(b or a)["exchange_label"],
                           before=a["balance"] if a else "",after=b["balance"] if b else "",
                           balance_change=str(decimal(b["balance"])-decimal(a["balance"])) if comparable else "",
                           status="matched" if comparable else "unknown_or_changed_attribution"))
    return output

class Tests(unittest.TestCase):
    addr="0x"+"1"*40
    def row(self):
        return {"exchange":"synthetic","address":self.addr,"chains":["1"],"source":"synthetic",
                "attribution":"candidate","status":"unknown"}
    def test_registry(self):
        self.assertEqual(len(registry([self.row()])),1)
        with self.assertRaises(ValueError): registry([self.row(),self.row()])
    def test_signature(self):
        self.assertEqual(signature("key","2026-01-01T00:00:00.000Z","/x?a=1"),
                         base64.b64encode(hmac.digest(b"key",b"2026-01-01T00:00:00.000ZGET/x?a=1","sha256")).decode())
        self.assertNotEqual(signature("key","t","/x?a=1"),signature("key","t","/x?a=2"))
    def asset(self):
        return dict(chainIndex="1",address=self.addr,tokenContractAddress="",symbol="ETH",
                    balance="2.5",tokenPrice="100",isRiskToken=False)
    def test_parse(self):
        task=registry([self.row()])[0]
        raw=json.dumps({"code":"0","data":[{"tokenAssets":[self.asset()]}]})
        self.assertEqual(parse(raw,task)[0]["observed_value_usd"],"250.0")
    def test_invalid_response(self):
        task=registry([self.row()])[0]
        for data in [{"code":"500"},{"code":"0","data":[]},
                     {"code":"0","data":[{"tokenAssets":[self.asset(),self.asset()]}]}]:
            with self.assertRaises(ValueError): parse(json.dumps(data),task)
    def test_missing_price(self):
        a=self.asset(); a["tokenPrice"]=""
        self.assertEqual(parse(json.dumps({"code":"0","data":[{"tokenAssets":[a]}]}),registry([self.row()])[0])[0]["observed_value_usd"],"")
    def test_changes(self):
        a=dict(chain="1",address=self.addr,contract="",exchange_label="synthetic",attribution="candidate",balance="2")
        self.assertEqual(changes([a],[dict(a,balance="3")])[0]["balance_change"],"1")
        self.assertEqual(changes([a],[])[0]["balance_change"],"")
    def test_tron(self):
        payload=bytes([65])+bytes(20)
        raw=payload+hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
        n=int.from_bytes(raw,"big"); chars=""
        while n:
            n,r=divmod(n,58); chars=B58[r]+chars
        self.assertEqual(norm(chars,"195"),chars)
        with self.assertRaises(ValueError): norm(chars[:-1]+("1" if chars[-1]!="1" else "2"),"195")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("snapshot")
    s.add_argument("--registry",type=Path,required=True)
    s.add_argument("--out",type=Path,required=True)
    s.add_argument("--allow-candidates",action="store_true")
    c=sub.add_parser("compare")
    c.add_argument("--before",type=Path,required=True)
    c.add_argument("--after",type=Path,required=True)
    c.add_argument("--out",type=Path,required=True)
    sub.add_parser("test")
    args=p.parse_args()
    if args.cmd=="test":
        unittest.main(argv=["tests"])
    elif args.cmd=="snapshot":
        raise SystemExit(snapshot(args.registry,args.out,args.allow_candidates))
    else:
        with args.before.open(newline="",encoding="utf-8") as f: before=list(csv.DictReader(f))
        with args.after.open(newline="",encoding="utf-8") as f: after=list(csv.DictReader(f))
        with args.out.open("x",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=["chain","address","contract","exchange_label","before","after","balance_change","status"])
            w.writeheader(); w.writerows(changes(before,after))
