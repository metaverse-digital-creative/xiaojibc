"""Measure local build artifacts; not network transfer or billing. Python 3.10+."""
import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path

def measure(root):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("Build directory does not exist")
    totals = defaultdict(lambda: {"files": 0, "raw_bytes": 0, "gzip_proxy_bytes": 0})
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Symlinks are not allowed in benchmark artifacts")
        if path.is_file():
            data = path.read_bytes()
            kind = path.suffix.lower() or "(none)"
            item = totals[kind]
            item["files"] += 1
            item["raw_bytes"] += len(data)
            item["gzip_proxy_bytes"] += len(gzip.compress(data, mtime=0))
    if not totals:
        raise ValueError("Empty build")
    return {"by_extension": dict(totals),
            "total": {k: sum(v[k] for v in totals.values())
                      for k in ("files", "raw_bytes", "gzip_proxy_bytes")},
            "caveat": "All local artifacts compressed individually; not page-load bytes, browser HAR, CDN usage, or billing."}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.build_directory), indent=2, sort_keys=True))
