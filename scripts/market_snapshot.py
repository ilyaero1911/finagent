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
    folder = Path(".cache/live/history") / rev
    folder.mkdir(exist_ok=True, parents=True)
    for f in files:
        t = Path(f).stem
        candles = []
        for row in csv.DictReader(io.StringIO(a.read(f).decode())):
            day = row["datetime_msk"][:10]
            o, c, lo, hi = (float(row[k]) for k in ("open", "close", "low", "high"))
            if not (0 < lo <= min(o, c) <= max(o, c) <= hi):
                raise ValueError(f"Invalid candle for {t} on {day}")
            candles.append([day, o, c, lo, hi])
        candles.sort()
        if len({c[0] for c in candles}) != len(candles):
            raise ValueError(f"Duplicate session for {t}")
        pending = folder / (t + ".tmp")
        pending.write_text(json.dumps(candles, allow_nan=False, separators=(",", ":")))
        pending.replace(folder / (t + ".json"))
        output[t] = dict(
            ticker=t,
            last=candles[-1][2],
            asof=candles[-1][0],
            field="CLOSE",
            source="T-Investments · TQBR",
            url=f"https://github.com/vitalio1895/moex-candles/tree/{rev}",
            mode="archive",
        )
Path(".cache/live").mkdir(exist_ok=True, parents=True)
Path(".cache/live/archive.json").write_text(json.dumps(output))
print(len(output), "local prices")
