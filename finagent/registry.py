"""Join the official CBR issuer register to the user's local TQBR catalog."""

import io
import json
import re
import zipfile
from pathlib import Path

import requests

from .sources import LIVE, now, save

CBR = "https://www.cbr.ru/registries/rcb/reestr-cb/"


def valid_inn(n):
    return bool(
        isinstance(n, str)
        and re.fullmatch("[0-9]{10}", n)
        and n != "0000000000"
        and sum(int(a) * b for a, b in zip(n, [2, 4, 10, 3, 5, 9, 4, 6, 8])) % 11 % 10
        == int(n[-1])
    )


def decode(raw, codes):
    import openpyxl

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = [
            f
            for f in archive.infolist()
            if f.filename.endswith(".xlsx") and f.file_size <= 80000000
        ]
        if len(files) != 1:
            raise ValueError("Unexpected registry")
        content = archive.read(files[0])
    with zipfile.ZipFile(io.BytesIO(content)) as xlsx:
        if sum(f.file_size for f in xlsx.infolist()) > 500000000:
            raise ValueError()
    book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    records = {}
    try:
        table = book.active.iter_rows(values_only=True)
        header = list(next(table))
        ix = [
            header.index(k)
            for k in (
                "ISIN",
                "ИНН эмитента",
                "ОГРН эмитента",
                "Полное наименование эмитента из ЕГРЮЛ",
            )
        ]
        for row in table:
            isin, inn, ogrn, name = [row[i] for i in ix]
            if isin not in codes or not valid_inn(str(inn)):
                continue
            if isin in records and records[isin]["inn"] != str(inn):
                raise ValueError("Ambiguous ISIN")
            records[isin] = dict(isin=isin, inn=str(inn), ogrn=str(ogrn), legal=name)
    finally:
        book.close()
    return records


def collect(path=None):
    universe = json.loads((LIVE / "tqbr.json").read_bytes())["items"]
    if path:
        raw = Path(path).read_bytes()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            date = re.search("list_reestrcb_([0-9]{8})", archive.namelist()[0])[1]
        url = f"https://www.cbr.ru/vfs/registers/rcb/list_reestrcb_{date}.zip"
    else:
        page = requests.get(CBR, timeout=20)
        page.raise_for_status()
        links = re.findall(
            'href="(/vfs/registers/rcb/list_reestrcb_[0-9]{8}.zip)"', page.text
        )
        url = "https://www.cbr.ru" + max(links)
        reply = requests.get(url, timeout=90)
        reply.raise_for_status()
        raw = reply.content
    by_isin = decode(raw, {v.get("isin") for v in universe.values() if v.get("isin")})
    items = {
        k: by_isin[v["isin"]] for k, v in universe.items() if v.get("isin") in by_isin
    }
    if len(items) < 0.75 * len(universe):
        raise ValueError("Incomplete register")
    save("cbr-issuers", dict(at=now(), source=url, items=items))
    return dict(
        instruments=len(items),
        unique=len({r["inn"] for r in items.values()}),
        unmatched=sorted(set(universe) - set(items)),
    )


if __name__ == "__main__":
    import sys

    print(collect(sys.argv[1] if len(sys.argv) > 1 else None))
