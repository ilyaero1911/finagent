"""Delayed quotes for local viewing, with strict exchange and timestamp checks."""

import json
import math
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

from .sources import LIVE, RU, now, save

URL = "https://investfunds.ru/stocks/"
MSK = timezone(timedelta(hours=3))
FRESH = 3600


def parse(text, clock):
    m = re.search(r"\bstocksForTreemap\s*=\s*", text)
    if not m:
        raise ValueError("No market table")
    rows, _ = json.JSONDecoder().raw_decode(text, m.end())
    out = {}
    for r in rows:
        try:
            t = r["ticker"]
            if (
                t not in RU
                or r["trading_ground_acronym"] != "MOEX"
                or r["currency_name"] != "RUB"
            ):
                continue
            stamp = datetime.strptime(
                r["last_price_date"], "%d.%m.%Y %H:%M:%S"
            ).replace(tzinfo=MSK)
            price = r["last_price.numeric"]
            if (
                type(price) not in (int, float)
                or not math.isfinite(price)
                or price <= 0
                or stamp > clock + timedelta(seconds=30)
            ):
                continue
            if t in out and out[t]["asof"] >= stamp.isoformat():
                continue
            out[t] = dict(
                ticker=t,
                source="InvestFunds · MOEX",
                mode="delayed",
                url=URL,
                last=price,
                field="last_price",
                asof=stamp.isoformat(),
                received=clock.isoformat(timespec="seconds"),
            )
        except (KeyError, ValueError, TypeError):
            continue
    if not out:
        raise ValueError("No matching MOEX data")
    return out


def snapshot():
    p = LIVE / "quotes.json"
    return json.loads(p.read_bytes()) if p.is_file() else {}


def render(row, clock):
    if len(row["asof"]) == 10:
        return dict(row, age_minutes=None, mode="stale")
    age = (clock - datetime.fromisoformat(row["asof"])).total_seconds()
    if age < -30:
        return None
    return dict(
        row,
        age_minutes=max(0, int(age // 60)),
        mode="delayed" if age <= FRESH else "stale",
    )


def broker_state(clock):
    try:
        feed = json.loads((LIVE / "broker.json").read_bytes())
        age = (clock - datetime.fromisoformat(feed["heartbeat"])).total_seconds()
        if not 0 <= age <= 4 or feed.get("active") is False:
            return {}, False
        fresh = {}
        for ticker, row in feed["items"].items():
            age = (clock - datetime.fromisoformat(row["asof"])).total_seconds()
            if ticker in RU and ticker == row["ticker"] and 0 <= age <= 10:
                fresh[ticker] = dict(row, age_seconds=int(age), mode="stream")
        return fresh, bool(feed.get("active") or fresh)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}, False


def broker(clock):
    return broker_state(clock)[0]


def board():
    current = datetime.now(timezone.utc)
    items = {
        item["ticker"]: item
        for row in snapshot().values()
        if (item := render(row, current))
    }
    items.update(broker(current))
    items = list(items.values())
    return dict(
        items=sorted(items, key=lambda x: x["ticker"]),
        missing=sorted(RU - {r["ticker"] for r in items}),
        checked=now(),
    )


CARDS = {
    "MGNT": "Magnit",
    "MTLR": "Mechel",
    "MTLRP": "Mechel-pref",
    "SMLT": "Samolet-Group-of-Companies",
    "PIKK": "PIK-Specialized-Developer",
}


def card(ticker, text, clock):
    if not re.search(
        r'id="tw-ticker-value"[^>]*value="' + re.escape(ticker) + r'"', text
    ) or not re.search(r'filter_item_ttl js_switch">Московская Биржа<', text):
        raise ValueError("Wrong instrument or venue")
    match = re.search(
        r'<div class="mainPrice[^"]*">\s*([0-9 .\xa0]+) RUB[^<]*<span class="gray">LAST на\s+(?:(\d\d:\d\d) )?(\d\d\.\d\d\.\d{4})<',
        text,
    )
    if not match:
        raise ValueError("Missing trade")
    raw, hour, day = match.groups()
    price = float("".join(raw.split()))
    if not math.isfinite(price) or price <= 0:
        raise ValueError("Invalid price")
    stamp = datetime.strptime(day + " " + (hour or "00:00"), "%d.%m.%Y %H:%M").replace(
        tzinfo=MSK
    )
    if stamp > clock + timedelta(seconds=30):
        raise ValueError("Future trade")
    return dict(
        ticker=ticker,
        source="InvestFunds · MOEX",
        url=URL + CARDS[ticker] + "/",
        last=price,
        field="LAST",
        asof=stamp.isoformat() if hour else stamp.date().isoformat(),
        received=clock.isoformat(timespec="seconds"),
    )


def fetch(url):
    response = requests.get(url, timeout=(6, 13), allow_redirects=False)
    response.raise_for_status()
    return response.content.decode("utf-8")


def samples(ticker, row):
    """Last observed day of delayed prices, never interpreted as an OHLC series."""
    if ticker not in RU or row.get("source") != "InvestFunds · MOEX":
        return []
    at = row["asof"]
    if "T" not in at:
        return []
    try:
        stored = json.loads((LIVE / f"samples-{ticker}.json").read_bytes())
        points = {ts: val for ts, val in stored if at[:10] == ts[:10] and ts < at}
    except (OSError, ValueError, TypeError):
        points = {}
    points[at] = row["last"]
    return [[ts, points[ts]] for ts in sorted(points)[-288:]]


def observe(ticker, row):
    values = samples(ticker, row)
    if values:
        save("samples-" + ticker, values)


def merge(found):
    rows = snapshot()
    for key, row in found.items():
        if key not in rows or row["asof"] >= rows[key]["asof"]:
            old = rows.get(key)
            if not old or (old["asof"], old["last"]) != (row["asof"], row["last"]):
                if old and old["asof"][:10] == row["asof"][:10]:
                    observe(key, old)
                observe(key, row)
            rows[key] = row
    save("quotes", rows)


def refresh():
    found = parse(fetch(URL), datetime.now(timezone.utc))
    merge(found)
    for key, slug in CARDS.items():
        if key in found:
            continue
        time.sleep(3)
        try:
            row = card(key, fetch(URL + slug + "/"), datetime.now(timezone.utc))
            merge({key: row})
            found[key] = row
        except (requests.RequestException, ValueError) as e:
            print(now(), key, type(e).__name__, flush=True)
    print(
        now(),
        "MOEX rows",
        len(found),
        "latest",
        max(r["asof"] for r in found.values()),
        flush=True,
    )
    return found


def instrument(ticker, clock):
    """Single-ticker SSE view. Never concatenate archived, delayed and live prices."""
    if ticker not in RU:
        raise ValueError("Unsupported ticker")
    trades, connected = broker_state(clock)
    live = trades.get(ticker)
    bars = []
    if live and live.get("bar") and live.get("time_kind") == "trade":
        try:
            stored = json.loads((LIVE / f"minutes-{ticker}.json").read_bytes())
            if stored["session"] == live["session"]:
                bars = [
                    b
                    for b in stored["bars"][-239:]
                    if b[0][:10] == live["bar"][0][:10] and b[0] < live["bar"][0]
                ]
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            pass
        bars.append(live["bar"])
    if not live:
        row = snapshot().get(ticker)
        live = render(row, clock) if row else None
    result = {"ticker": ticker, "latest": live, "bars": bars, "connected": connected}
    if live and live["mode"] in ("delayed", "stale"):
        result["samples"] = samples(ticker, live)
    return result


if __name__ == "__main__":
    while True:
        try:
            refresh()
            retry = False
        except (requests.RequestException, ValueError, TypeError) as e:
            retry = True
            print(now(), type(e).__name__, flush=True)
            if "--once" in sys.argv:
                raise
        if "--once" in sys.argv:
            break
        time.sleep(60 if retry else 300 if 6 <= datetime.now(MSK).hour else 1800)
