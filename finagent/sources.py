"""Optional live adapters. No remote URL supplied by clients."""

import json
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

from .finance import market, rows

CIK = {"AAPL": "0000320193", "MSFT": "0000789019"}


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


def news():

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


import math
import re
import tempfile
import threading
from datetime import datetime, timezone

LIVE = Path(os.environ.get("LIVE_DIR", ".cache/live"))
RU = set(market) | {r["ticker"] for r in rows if r["currency"] == "RUB"}
ALLOWED = RU | set(CIK) | {"news"}
SEC_LOCK = threading.Lock()


class MissingContact(Exception):
    pass


class NoTrade(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def url_for(t):
    if t in CIK:
        return f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK[t]}.json"
    if t not in RU:
        raise ValueError("Unknown instrument")
    return f"https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities/{t}.json"


def extract_moex(t, obj):
    for section, price, date in [
        ("marketdata", "LAST", "SYSTIME"),
        ("securities", "PREVPRICE", "PREVDATE"),
    ]:
        block = obj.get(section, {})
        for item in block.get("data", []):
            r = dict(zip(block["columns"], item, strict=True))
            if r.get("SECID") != t or r.get("BOARDID") != "TQBR":
                continue
            v = r.get(price)
            if (
                not isinstance(v, (int, float))
                or not math.isfinite(v)
                or v <= 0
                or not r.get(date)
            ):
                continue
            stamp = r[date]
            datetime.fromisoformat(stamp)
            return dict(
                ticker=t,
                last=v,
                asof=stamp,
                source="MOEX ISS · TQBR",
                field=price,
                url=url_for(t),
                mode="delayed" if price == "LAST" else "previous_close",
            )
    raise NoTrade()


def daily(t):
    r = requests.get(
        url_for(t),
        params={
            "iss.meta": "off",
            "iss.only": "marketdata,securities",
            "marketdata.columns": "SECID,BOARDID,LAST,SYSTIME,UPDATETIME",
            "securities.columns": "SECID,BOARDID,PREVPRICE,PREVDATE",
        },
        timeout=(7, 12),
        proxies={"https": os.environ["MOEX_HTTPS_PROXY"]}
        if os.getenv("MOEX_HTTPS_PROXY")
        else None,
        allow_redirects=False,
    )
    r.raise_for_status()
    return extract_moex(t, r.json())


def extract_sec(t, obj):
    if int(obj["cik"]) != int(CIK[t]):
        raise ValueError("CIK mismatch")
    items = sorted(annual(obj), key=lambda x: (x["end"], x["metric"]))
    if not items:
        raise ValueError("No annual USD facts")
    return dict(
        ticker=t,
        source="SEC EDGAR · Company Facts",
        mode="filing",
        asof=items[-1]["end"],
        url=url_for(t),
        items=items,
    )


def sec(t):
    agent = os.getenv("SEC_USER_AGENT", "").strip()
    if not re.fullmatch(r"[^\r\n]+\s+[^\s@]+@[^\s@]+\.[^\s@]+", agent):
        raise MissingContact()
    with SEC_LOCK:
        time.sleep(0.5)
        r = requests.get(
            url_for(t),
            headers={"User-Agent": agent},
            timeout=(7, 25),
            allow_redirects=False,
        )
        r.raise_for_status()
        return extract_sec(t, r.json())


def save(name, value):
    LIVE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=LIVE, delete=False) as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False)
    Path(f.name).replace(LIVE / (name + ".json"))


def import_file(key, filename):
    if key not in ALLOWED - {"news"}:
        raise ValueError("Unsupported import")
    obj = json.loads(Path(filename).read_bytes())
    value = extract_sec(key, obj) if key in CIK else extract_moex(key, obj)
    save(key, dict(value, mode="import", received=now()))
    return key


def reason(e):
    if isinstance(e, MissingContact):
        return "contact_required"
    if isinstance(e, NoTrade):
        return "no_trade"
    if isinstance(e, requests.HTTPError):
        return "http_" + str(e.response.status_code)
    if isinstance(e, requests.Timeout):
        return "timeout"
    if isinstance(e, requests.exceptions.SSLError):
        return "tls_error"
    if isinstance(e, requests.ConnectionError):
        return "connection_error"
    return "invalid_response"


def fallback(t):
    path = LIVE / (t + ".json")
    if path.exists():
        saved = json.loads(path.read_text())
        return dict(saved, mode="import" if saved.get("mode") == "import" else "cached")
    if t in CIK:
        series = [r for r in rows if r["ticker"] == t and r["standard"] == "US GAAP"]
        items = [
            dict(metric=k, usd=r["values"][k] * 1000000, end=str(r["year"]))
            for r in sorted(series, key=lambda x: x["year"])
            for k in ("revenue", "profit", "assets", "equity")
        ]
        return dict(
            source="AnnualReports · US GAAP PDF",
            mode="archive",
            ticker=t,
            url=series[0]["url"],
            asof=items[-1]["end"],
            items=items,
        )
    archive = LIVE / "archive.json"
    return json.loads(archive.read_text()).get(t) if archive.exists() else None


def update(key):
    if key not in ALLOWED:
        raise KeyError(key)
    try:
        if key == "news":
            data = news()
            if not data:
                raise ValueError("Empty feed")
            result = dict(source="Банк России", mode="feed", news=data)
        else:
            if key in RU:
                from .quotes import render, snapshot

                row = snapshot().get(key)
                alternative = render(row, datetime.now(timezone.utc)) if row else None
                if alternative and alternative["mode"] == "delayed":
                    return dict(alternative, checked=now())
                try:
                    result = daily(key)
                except (
                    requests.RequestException,
                    NoTrade,
                    ValueError,
                    KeyError,
                    TypeError,
                ):
                    if (
                        alternative
                        and alternative["asof"][:10]
                        > (fallback(key) or {}).get("asof", "")[:10]
                    ):
                        return dict(alternative, checked=now(), error="stale")
                    raise
            else:
                result = sec(key)
    except (
        ET.ParseError,
        requests.RequestException,
        MissingContact,
        NoTrade,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
    ) as e:
        problem = reason(e)
        result = fallback(key) or dict(mode="unavailable")
        result.update(error=problem, checked=now())
    else:
        result.update(received=now(), checked=now())
        save(key, result)
    save(
        "status-" + key,
        {
            k: v
            for k, v in result.items()
            if k in ["source", "mode", "checked", "asof", "error", "received"]
        },
    )
    return result


def sync():
    status = {}
    for key in ["news", "X5", "YDEX", "AAPL", "MSFT"]:
        response = update(key)
        status[key] = response.get("error", response["mode"])
    return status


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 3:
        print(import_file(*sys.argv[1:]))
    else:
        print(sync())
