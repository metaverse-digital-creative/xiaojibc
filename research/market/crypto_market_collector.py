#!/usr/bin/env python3
"""Evidence-first crypto market collector. Python 3.10+, standard library only."""
import argparse
import csv
import hashlib
import json
import math
import os
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

CG = 'https://api.coingecko.com/api/v3'
LL = 'https://stablecoins.llama.fi'
PERIODS = (7, 30, 90, 365)
WATCH = {'bitcoin', 'binancecoin', 'hyperliquid', 'leo-token', 'whitebit',
         'crypto-com-chain', 'okb', 'htx-dao', 'bitget-token',
         'gatechain-token', 'kucoin-shares', 'mx-token'}

def now():
    return datetime.now(timezone.utc).isoformat()

def number(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None

def pct(current, previous):
    a, b = number(current), number(previous)
    return (a / b - 1) * 100 if a is not None and b is not None and b > 0 else None

def add_known(xs):
    vals = [x for x in xs if number(x) is not None]
    return sum(vals) if vals else None

def nested(d, key, peg):
    return number((d.get(key) or {}).get(peg))

def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')

def csvout(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', encoding='utf-8', newline='') as f:
        if keys:
            w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)

class Client:
    def __init__(self, folder):
        self.folder = folder
        self.manifest = []
        self.errors = []
        self.key = os.environ.get('CG_DEMO_API_KEY', '')
        self.raw = folder / 'raw'; self.raw.mkdir(parents=True)

    def get(self, name, base, path, **params):
        url = base + path + ('?' + urlencode(params) if params else '')
        headers = {'Accept': 'application/json', 'User-Agent': 'crypto-market-collector/1.0'}
        if base == CG and self.key:
            headers['x-cg-demo-api-key'] = self.key
        last_error = 'unknown error'
        for i in range(4):
            try:
                with urlopen(Request(url, headers=headers), timeout=35) as res:
                    raw = res.read()
                obj = json.loads(raw)
                if not isinstance(obj, (dict, list)) or isinstance(obj, dict) and ('error' in obj or 'status' in obj and isinstance(obj['status'], dict) and obj['status'].get('error_code')):
                    raise ValueError('Unexpected API response')
                file = self.raw / (name + '.json'); file.write_bytes(raw)
                self.manifest.append({'name': name, 'url': url, 'retrieved_utc': now(), 'file': str(file.relative_to(self.folder)), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)})
                if base == CG: time.sleep(2.2)
                return obj
            except (HTTPError, URLError, TimeoutError, OSError, ValueError) as e:
                last_error = f'{type(e).__name__}: {e}'
                if isinstance(e, HTTPError) and e.code not in (429, 500, 502, 503, 504): break
                if i < 3:
                    retry = e.headers.get('Retry-After', '') if isinstance(e, HTTPError) else ''
                    time.sleep(max(2**(i+1), min(120, int(retry))) if retry.isdigit() else 2**(i+1))
        self.errors.append({'name': name, 'url': url, 'error': last_error})
        print(f'FAILED: {name}', file=sys.stderr)
        return None

    def markets(self, name, **filters):
        seen = {}; page = 1
        while True:
            data = self.get(f'{name}_{page:03}', CG, '/coins/markets', vs_currency='usd', order='market_cap_desc', per_page=250, page=page, sparkline='false', price_change_percentage='1h,24h,7d,14d,30d,200d,1y', **filters)
            if not isinstance(data, list):
                if data is not None: self.errors.append({'name': name, 'error': 'Expected array'})
                break
            new = {x['id']: x for x in data if isinstance(x, dict) and x.get('id') and x['id'] not in seen}
            seen.update(new)
            if len(data) < 250: break
            if not new or page >= 100:
                self.errors.append({'name': name, 'error': 'Pagination stopped: repeated page or safety cap'}); break
            page += 1
        return list(seen.values())

def market_row(x):
    out = {k:x.get(k) for k in ('id','symbol','name','market_cap_rank','current_price','market_cap','total_volume','circulating_supply','total_supply','max_supply','fully_diluted_valuation','high_24h','low_24h','ath','ath_date','ath_change_percentage','atl','atl_date','last_updated')}
    for p in ('1h','24h','7d','14d','30d','200d','1y'):
        v=x.get(f'price_change_percentage_{p}_in_currency')
        if v is None and p == '24h': v=x.get('price_change_percentage_24h')
        out[f'price_change_{p}_pct']=v
    return out

def llama_rows(assets):
    rows=[]
    for a in assets:
        peg=a.get('pegType'); supply=nested(a,'circulating',peg); price=number(a.get('price'))
        row={'id':a.get('id'),'gecko_id':a.get('gecko_id'),'symbol':a.get('symbol'),'name':a.get('name'),'peg_type':peg,'peg_mechanism':a.get('pegMechanism'),'price_usd':price,'circulating_native':supply,'estimated_market_value_usd':supply*price if supply is not None and price is not None else None,'depeg_pct':pct(price,1) if peg=='peggedUSD' else None,'chains': '|'.join(a.get('chains') or [])}
        for days,key in [(1,'circulatingPrevDay'),(7,'circulatingPrevWeek'),(30,'circulatingPrevMonth')]:
            prev=nested(a,key,peg)
            row[f'circulating_prev_{days}d_native']=prev
            row[f'supply_change_{days}d_pct']=pct(supply,prev)
            row[f'supply_change_{days}d_native']=supply-prev if supply is not None and prev is not None else None
        rows.append(row)
    return rows

def history_rows(data):
    rows={}
    for x in data:
        ts=int(x['date']); usd=x.get('totalCirculatingUSD') or {}; native=x.get('totalCirculating') or {}
        # Never add unlike native currencies. USD totals only from USD-valued map.
        rows[ts]={'timestamp':ts,'date_utc':datetime.fromtimestamp(ts,timezone.utc).date().isoformat(),'all_pegs_market_value_usd':add_known(usd.values()),'usd_peg_supply_native':number(native.get('peggedUSD')),'usd_peg_market_value_usd':number(usd.get('peggedUSD'))}
    return [rows[k] for k in sorted(rows)]

def history_changes(rows, field):
    valid=[r for r in rows if number(r[field]) is not None]
    if not valid: return None
    latest=valid[-1]; result={'as_of_utc':latest['date_utc'],'value':latest[field]}
    for d in PERIODS:
        target=latest['timestamp']-d*86400
        prior=next((r for r in reversed(valid) if r['timestamp']<=target),None)
        if prior and target-prior['timestamp']>3*86400: prior=None
        result[f'change_{d}d_pct']=pct(latest[field],prior[field]) if prior else None
        result[f'change_{d}d_absolute']=latest[field]-prior[field] if prior else None
        result[f'baseline_{d}d_utc']=prior['date_utc'] if prior else None
    # Consecutive declining weekly intervals, anchored at latest chart date.
    streak=0; last=latest
    for w in range(1,53):
        target=latest['timestamp']-w*7*86400
        prior=next((r for r in reversed(valid) if r['timestamp']<=target),None)
        if not prior or target-prior['timestamp']>86400 or prior[field]<=last[field]: break
        streak+=1; last=prior
    result['consecutive_declining_weeks']=streak
    return result

def collect(args):
    folder=Path(args.output)/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'); folder.mkdir(parents=True)
    c=Client(folder); started=now(); summary={'schema_version':1,'started_utc':started}
    try:
        global_data=c.get('cg_global',CG,'/global') or {}; g=global_data.get('data') or {}
        summary['global_coingecko']={k:g.get(k) for k in ('total_market_cap','total_volume','market_cap_percentage','market_cap_change_percentage_24h_usd','updated_at','active_cryptocurrencies','markets')}
        categories=c.get('cg_categories',CG,'/coins/categories/list') or []
        stable_categories=[]; platform_categories=[]
        for x in categories:
            cid=x['category_id']; name=x['name'].lower()
            if name=='stablecoins' or cid=='stablecoins': stable_categories.append(cid)
            if ('exchange' in name and ('token' in name or 'platform' in name)) or cid in ('centralized-exchange-token-cex','decentralized-exchange','exchange-based-tokens'): platform_categories.append(cid)
        if not stable_categories:
            c.errors.append({'name':'categories','error':'Stablecoins category not discovered; attempting known ID'}); stable_categories=['stablecoins']
        if not platform_categories:
            c.errors.append({'name':'categories','error':'Platform categories not discovered; watchlist only'})
        watch=c.markets('cg_watch',ids=','.join(sorted(WATCH)))
        missing=sorted(WATCH-{x['id'] for x in watch}); summary['missing_watchlist_ids']=missing
        if missing: c.errors.append({'name':'watchlist','error':f'Missing requested IDs: {missing}'})
        platforms={x['id']:x for x in watch if x['id']!='bitcoin'}; membership={}
        for cat in sorted(set(platform_categories)):
            for x in c.markets('cg_platform_'+cat,category=cat):
                platforms.setdefault(x['id'],x); membership.setdefault(x['id'],[]).append(cat)
        stables={}
        for cat in sorted(set(stable_categories)):
            for x in c.markets('cg_stable_'+cat,category=cat): stables[x['id']]=x
        stable_rows=[market_row(x) for x in stables.values()]
        platform_rows=[dict(market_row(x),categories='|'.join(membership.get(x['id'],[])),explicit_watchlist=x['id'] in WATCH) for x in platforms.values()]
        csvout(folder/'bitcoin.csv',[market_row(x) for x in watch if x['id']=='bitcoin'])
        csvout(folder/'platform_tokens.csv',platform_rows); csvout(folder/'stablecoins_coingecko.csv',stable_rows)
        summary['coingecko_stablecoins']={'count':len(stable_rows),'market_cap_usd_sum_reported':add_known(x['market_cap'] for x in stable_rows),'volume_24h_usd_sum_reported':add_known(x['total_volume'] for x in stable_rows),'missing_market_caps':sum(x['market_cap'] is None for x in stable_rows)}
        cg_total=summary['coingecko_stablecoins']['market_cap_usd_sum_reported']
        summary['coingecko_stablecoins']['market_cap_dominance_pct']={x['symbol'].upper(): x['market_cap']/cg_total*100 if cg_total and number(x['market_cap']) is not None else None for x in stable_rows if x['id'] in ('tether','usd-coin')}
        summary['platform_categories']=sorted(set(platform_categories)); summary['platform_count']=len(platform_rows)
        source=c.get('llama_stables',LL,'/stablecoins',includePrices='true') or {}
        assets=source.get('peggedAssets',[]); rows=llama_rows(assets); csvout(folder/'stablecoins_defillama.csv',rows)
        usd_rows=[x for x in rows if x['peg_type']=='peggedUSD']; total=add_known(x['circulating_native'] for x in usd_rows)
        dominance={}
        for symbol,gecko in [('USDT','tether'),('USDC','usd-coin')]:
            vals=[x['circulating_native'] for x in usd_rows if x['gecko_id']==gecko]
            val=add_known(vals); dominance[symbol]=val/total*100 if val is not None and total else None
        summary['defillama_snapshot']={'count':len(rows),'usd_peg_supply_native':total,'usd_peg_supply_dominance_pct':dominance,'missing_prices':sum(x['price_usd'] is None for x in rows),'estimated_market_value_usd_sum_reported':add_known(x['estimated_market_value_usd'] for x in rows),'usd_peg_supply_changes_matched_cohort':{}}
        for d in (1,7,30):
            matched=[x for x in usd_rows if x['circulating_native'] is not None and x[f'circulating_prev_{d}d_native'] is not None]; curr=add_known(x['circulating_native'] for x in matched); prev=add_known(x[f'circulating_prev_{d}d_native'] for x in matched)
            summary['defillama_snapshot']['usd_peg_supply_changes_matched_cohort'][str(d)]={'count':len(matched),'change_pct':pct(curr,prev),'change_native':curr-prev if curr is not None and prev is not None else None}
        hist=c.get('llama_history',LL,'/stablecoincharts/all') or []; hr=history_rows(hist); csvout(folder/'stablecoin_history.csv',hr)
        summary['history']={k:history_changes(hr,k) for k in ('all_pegs_market_value_usd','usd_peg_supply_native','usd_peg_market_value_usd')}
        # Optional per-asset history; default USDT and USDC only, all via flag.
        selected=[a for a in assets if args.all_history or a.get('gecko_id') in ('tether','usd-coin')]
        individual=[]; detail=[]
        for a in selected:
            aid=str(a['id']); h=c.get('llama_asset_'+aid,LL,'/stablecoincharts/all',stablecoin=aid)
            if isinstance(h,list):
                rr=history_rows(h); detail.extend(dict(r,id=aid,symbol=a.get('symbol')) for r in rr)
                individual.append({'id':aid,'symbol':a.get('symbol'),'peg_type':a.get('pegType'),'market_value_usd':history_changes(rr,'all_pegs_market_value_usd'),'usd_peg_supply':history_changes(rr,'usd_peg_supply_native')})
        csvout(folder/'stablecoin_asset_history.csv',detail); summary['individual_history']=individual
        if hr and summary['history']['all_pegs_market_value_usd'] is None:
            c.errors.append({'name':'llama_history','error':'USD-valued history absent; native USD-peg supply kept separately'})
        if not rows or not hr or not stable_rows or not g: c.errors.append({'name':'coverage','error':'One or more required datasets empty'})
    except Exception as e:
        c.errors.append({'name':'collector','error':f'{type(e).__name__}: {e}'})
    finally:
        summary['completed_utc']=now(); summary['status']='partial' if c.errors else 'complete'; summary['errors']=c.errors
        dump(folder/'summary.json',summary); dump(folder/'manifest.json',c.manifest)
    print(folder); print(json.dumps({'status':summary['status'],'errors':c.errors},ensure_ascii=False))
    return 2 if c.errors else 0

class Tests(unittest.TestCase):
    def test_pct(self):
        self.assertAlmostEqual(pct(96,100),-4); self.assertIsNone(pct(3,0)); self.assertIsNone(pct(None,100)); self.assertEqual(pct(0,100),-100)
    def test_pegs(self):
        rows=llama_rows([{'pegType':'peggedEUR','price':1.1,'circulating':{'peggedEUR':100}}, {'pegType':'peggedUSD','price':0.98,'circulating':{'peggedUSD':100},'circulatingPrevMonth':{'peggedUSD':125}}, {'pegType':'peggedUSD','circulating':{'peggedUSD':5}}])
        self.assertIsNone(rows[0]['depeg_pct']); self.assertAlmostEqual(rows[0]['estimated_market_value_usd'],110); self.assertAlmostEqual(rows[1]['depeg_pct'],-2); self.assertAlmostEqual(rows[1]['supply_change_30d_pct'],-20); self.assertIsNone(rows[2]['estimated_market_value_usd'])
    def test_history(self):
        data=[{'date':str(1700000000+i*86400),'totalCirculating':{'peggedUSD':100-i/10,'peggedEUR':300},'totalCirculatingUSD':{'peggedUSD':100-i/10,'peggedEUR':330}} for i in range(31)]
        rr=history_rows(data); self.assertEqual(rr[-1]['all_pegs_market_value_usd'],427); self.assertEqual(rr[-1]['usd_peg_supply_native'],97); self.assertAlmostEqual(history_changes(rr,'usd_peg_supply_native')['change_30d_pct'],-3); self.assertEqual(history_changes(rr,'usd_peg_supply_native')['consecutive_declining_weeks'],4); self.assertIsNone(history_changes(rr,'usd_peg_supply_native')['change_90d_pct'])
    def test_missing_usd_map(self):
        rr=history_rows([{'date':'1700000000','totalCirculating':{'peggedEUR':10,'peggedUSD':100}}]); self.assertIsNone(rr[0]['all_pegs_market_value_usd']); self.assertEqual(rr[0]['usd_peg_supply_native'],100)
    def test_market(self):
        r=market_row({'id':'bitcoin','price_change_percentage_24h':-3}); self.assertEqual(r['price_change_24h_pct'],-3); self.assertIsNone(r['price_change_30d_pct'])

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--output',default='market_data'); p.add_argument('--all-history',action='store_true',help='Fetch daily history of every DefiLlama asset (many requests)'); p.add_argument('--self-test',action='store_true'); args=p.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    return collect(args)

if __name__=='__main__': sys.exit(main())
