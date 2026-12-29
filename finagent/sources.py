"""Optional live adapters. No remote URL supplied by clients."""

import json
import os
import time
from pathlib import Path

import requests

from .finance import market, rows

CIK = {"AAPL": "0000320193", "MSFT": "0000789019"}


def daily(t):
    if t not in market and t not in {
        r["ticker"] for r in rows if r["currency"] == "RUB"
    }:
        raise ValueError(t)
    url = f"https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities/{t}.json"
    res = requests.get(
        url, params={"iss.meta": "off", "iss.only": "marketdata"}, timeout=6
    )
    res.raise_for_status()
    block = res.json()["marketdata"]
    row = dict(zip(block["columns"], block["data"][0], strict=True))
    if row.get("SECID") != t or not row.get("LAST"):
        raise ValueError("Missing trade")
    return dict(ticker=t, last=row["LAST"], asof=row.get("SYSTIME"), url=url)


def annual(facts):
    out = {}
    for name in [
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "NetIncomeLoss",
        "Assets",
        "Liabilities",
        "StockholdersEquity",
    ]:
        rows = facts["facts"]["us-gaap"].get(name, {}).get("units", {}).get("USD", [])
        for r in sorted(rows, key=lambda x: x["filed"]):
            if r["form"] != "10-K" or r.get("fp") != "FY":
                continue
            if "start" in r:
                from datetime import date

                if (
                    not 350
                    <= (
                        date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])
                    ).days
                    <= 380
                ):
                    continue
            out[(name, r["end"])] = dict(
                metric=name,
                end=r["end"],
                filed=r["filed"],
                usd=r["val"],
                accession=r["accn"],
            )
    return list(out.values())


def sec(t):
    agent = os.environ.get("SEC_USER_AGENT", "")
    if "@" not in agent:
        raise ValueError("SEC_USER_AGENT must include contact email")
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK[t]}.json"
    res = requests.get(url, headers={"User-Agent": agent}, timeout=12)
    res.raise_for_status()
    return dict(ticker=t, url=url, items=annual(res.json()))


def news():
    import xml.etree.ElementTree as ET

    r = requests.get("https://www.cbr.ru/rss/RssNews", timeout=10)
    r.raise_for_status()
    return [
        dict(
            title=x.findtext("title"),
            url=x.findtext("link"),
            date=x.findtext("pubDate"),
        )
        for x in ET.fromstring(r.content).findall(".//item")[:8]
        if (x.findtext("link") or "").startswith(
            ("https://www.cbr.ru/", "https://cbr.ru/")
        )
    ]


if __name__ == "__main__":
    path = Path(".cache/live")
    path.mkdir(parents=True, exist_ok=True)
    for name, fn in [
        ("cbr", news),
        ("X5", lambda: daily("X5")),
        ("YDEX", lambda: daily("YDEX")),
    ] + [(t, lambda t=t: sec(t)) for t in CIK]:
        try:
            obj = fn()
            (path / (name + ".json")).write_text(json.dumps(obj, ensure_ascii=False))
        except Exception as e:
            print(name, type(e).__name__)
        time.sleep(1)
