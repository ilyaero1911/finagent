"""Audit whether numeric inputs occur on cited pages. This cannot verify row semantics."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import pymupdf
import requests

folder = Path(".cache/tessdata")
folder.mkdir(exist_ok=True, parents=True)
model = folder / "rus.traineddata"
if not model.exists():
    r = requests.get(
        "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/rus.traineddata",
        timeout=40,
    )
    r.raise_for_status()
    model.write_bytes(r.content)
if (
    hashlib.sha256(model.read_bytes()).hexdigest()
    != "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225"
):
    raise ValueError("Check OCR model version")
records = json.loads(Path("data/groups.json").read_text())
docs = {
    hashlib.sha256(p.read_bytes()).hexdigest(): p
    for p in Path(".cache/pdf").glob("*.pdf")
}
components = {
    ("AAPL", 2024): [9967, 10912],
    ("AAPL", 2023): [5985, 9822],
    ("MSFT", 2024): [6693, 2249],
}
audit = []
cache = {}


def contains(text, v):
    patt = r"[ ,\u00a0\u202f]?".join(f"{v:,}".split(","))
    return bool(re.search(r"(?<!\d)" + patt + r"(?!\d)", text))


for r in records:
    with pymupdf.open(docs[r["sha256"]]) as pdf:
        for k, v in r["values"].items():
            page = (
                r["income_page"]
                if k in ["profit", "revenue", "operating"]
                else r["balance_page"]
            )
            p = pdf[page - 1]
            text = p.get_text()
            key = (r["sha256"], page)
            parts = (
                components.get((r["ticker"], r["year"]), [v]) if k == "short" else [v]
            )
            assert sum(parts) == v
            if text.strip():
                status = "text" if all(contains(text, n) for n in parts) else "manual"
            else:
                status = "manual"
                for dpi in [220, 300]:
                    if (key, dpi) not in cache:
                        tp = p.get_textpage_ocr(
                            language="rus", dpi=dpi, full=True, tessdata=str(folder)
                        )
                        cache[key, dpi] = p.get_text(textpage=tp)
                    if all(contains(cache[key, dpi], n) for n in parts):
                        status = "ocr"
                        break
            audit.append(
                dict(
                    ticker=r["ticker"],
                    year=r["year"],
                    page=page,
                    key=k,
                    status=status,
                    inputs=parts,
                )
            )
Path("reports/pdf_audit.json").write_text(json.dumps(audit, indent=2))
print(Counter(a["status"] for a in audit))
print([a for a in audit if a["status"] == "manual"])
