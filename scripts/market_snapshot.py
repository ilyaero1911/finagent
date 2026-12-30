"""Generate private, dated offline quotes from the same verified risk archive."""

import csv
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import requests

manifest = json.loads(Path("reports/risk.json").read_text())
rev = manifest["revision"]
if len(sys.argv) > 1:
    path = sys.argv[1]
else:
    r = requests.get(
        f"https://codeload.github.com/vitalio1895/moex-candles/zip/{rev}", timeout=120
    )
    r.raise_for_status()
    path = io.BytesIO(r.content)
with zipfile.ZipFile(path) as a:
    files = sorted(
        f for f in a.namelist() if "/data/1d_daily/" in f and f.endswith(".csv")
    )
    if (
        hashlib.sha256(b"".join(a.read(f) for f in files)).hexdigest()
        != manifest["sha256"]
    ):
        raise ValueError("Snapshot does not match model")
    output = {}
    for f in files:
        t = Path(f).stem
        record = max(
            csv.DictReader(io.StringIO(a.read(f).decode())),
            key=lambda x: x["datetime_utc"],
        )
        output[t] = dict(
            ticker=t,
            last=float(record["close"]),
            asof=record["datetime_utc"][:10],
            field="CLOSE",
            source="T-Investments · TQBR",
            url=f"https://github.com/vitalio1895/moex-candles/tree/{rev}",
            mode="archive",
        )
Path(".cache/live").mkdir(exist_ok=True, parents=True)
Path(".cache/live/archive.json").write_text(json.dumps(output))
print(len(output), "local prices")
