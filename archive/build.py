"""Build a link-only, local static archive preview; no network or publishing."""
import argparse
import html
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
CANONICAL = "https://xiaojibc.be-passive.com/"

def validate(data):
    if data.get("schema_version") != 1 or data.get("canonical_site") != CANONICAL:
        raise ValueError("unsupported archive contract")
    seen = set()
    for row in data["records"]:
        if row["id"] in seen:
            raise ValueError("duplicate id")
        seen.add(row["id"])
        url = urlsplit(row["original_url"])
        if url.scheme != "https" or url.netloc != "medium.com":
            raise ValueError("unexpected source link")
        if row["publication_mode"] != "link_only" or row["rights_status"] != "unreviewed":
            raise ValueError("this preview only permits unreviewed link metadata")
        if row["language"] not in ("zh-Hant", "ja"):
            raise ValueError("unknown language")
        if row["published_date"] is not None:
            date.fromisoformat(row["published_date"])
    return data["records"]

def render(data):
    rows = validate(data)
    esc = lambda x: html.escape(str(x), quote=True)
    sections = []
    for lang, title in (("zh-Hant", "繁體中文"), ("ja", "日本語")):
        items = []
        for row in sorted(rows, key=lambda r: (r["published_date"] or "", r["episode"]), reverse=True):
            if row["language"] != lang:
                continue
            status = {"web_reader_opened":"來源頁曾讀取", "web_reader_failed":"來源頁讀取失敗", "not_opened":"尚未直接讀取"}[row["article_access"]]
            items.append('<li><span class="date">'+esc(row["published_date"] or "日期待核實")+'</span> <a rel="noopener noreferrer" href="'+esc(row["original_url"])+'">'+esc(row["episode"]+" · "+row["label"])+'</a> <small>'+esc(status)+'</small></li>')
        sections.append('<section lang="'+lang+'"><h2>'+title+'</h2><ul>'+"".join(items)+'</ul></section>')
    return """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>小吉｜歷史文章索引</title><style>body{font:16px/1.7 system-ui,sans-serif;max-width:760px;padding:24px;margin:auto;color:#20252b}a{color:#17604f}h1{line-height:1.2}li{padding:8px 0;border-bottom:1px solid #ddd}small,.date{color:#555}ul{padding-left:20px}</style></head><body><main><h1>小吉 · 歷史知識索引</h1><p>每週50在幣圈｜初步遷移預覽</p><p>這是部分原始連結索引，非原文重刊。主題標籤為編輯整理；歷史金融內容並非現行建議。日期與權利待審查的資料不會被視為完整復原。</p>"""+ "".join(sections)+"""<footer><p>來源：<a href="https://medium.com/@xiaojibc">Medium</a> · <a href="https://blog.jjqiu66.com/">歷史 Blog</a> · <a href="https://github.com/metaverse-digital-creative/xiaojibc/issues/9">遷移進度</a></p></footer></main></body></html>"""

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"preview")
    args=p.parse_args()
    data=json.loads((ROOT/"inventory.json").read_text(encoding="utf-8"))
    output=render(data)
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"index.html").write_text(output,encoding="utf-8")
    print(f"Generated {len(data['records'])} link-only records in {args.out}")
if __name__=="__main__":
    main()
