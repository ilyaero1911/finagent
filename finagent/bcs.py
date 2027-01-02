"""Private, read-only exchange data. Never upload market files to Git."""

import re
import subprocess
import time
from datetime import datetime, timedelta

import requests

from .quotes import MSK
from .sources import LIVE, now, save

DIRECTORY = (
    "https://be.broker.ru/trade-api-information-service/api/v1/instruments/by-type"
)
CANDLES = "https://be.broker.ru/trade-api-market-data-connector/api/v1/candles-chart"


class Client:
    def __init__(self, token):
        self.http = requests.Session()
        self.http.trust_env = False
        self.http.headers["Authorization"] = "Bearer " + token

    def get(self, url, **params):
        if url not in (DIRECTORY, CANDLES):
            raise ValueError()
        for attempt in range(3):
            time.sleep(0.16)
            try:
                reply = self.http.get(
                    url, params=params, timeout=(5, 15), allow_redirects=False
                )
                if reply.status_code == 200:
                    return reply.json()
                if reply.status_code in (400, 401, 403, 422):
                    raise ValueError("BCS HTTP " + str(reply.status_code))
            except requests.RequestException:
                pass
            time.sleep(2**attempt)
        raise ConnectionError()

    def stocks(self):
        collected = {}
        for page in range(50):
            items = self.get(DIRECTORY, type="STOCK", size=100, page=page)
            for item in items:
                code = item["ticker"]
                if not re.fullmatch(r"[A-Z0-9]{1,12}", code) or not any(
                    b["classCode"] == "TQBR" and b["exchange"] == "MOEX"
                    for b in item.get("boards") or []
                ):
                    continue
                collected[code] = dict(
                    ticker=code,
                    name=item.get("shortName") or code,
                    issuer=item.get("issuerName") or item.get("displayName"),
                    isin=item.get("isin"),
                    sector=item.get("businessSector"),
                    lot=item.get("lotSize"),
                    kind=item.get("type"),
                )
            if len(items) < 100:
                if not collected:
                    raise ValueError("empty universe")
                return collected
        raise ValueError("pagination limit")

    def close(self):
        self.http.close()


def local_client():
    from . import desktop, stream

    with desktop.lock("control").acquire(timeout=15):
        access, _, _ = stream.refresh(desktop.VAULT.load(), desktop.VAULT.replace)
    return Client(access)


def catalog(client):
    stocks = client.stocks()
    if "X5" not in stocks or "SBER" not in stocks:
        raise ValueError("incomplete directory")
    save("tqbr", dict(asof=now(), items=stocks))
    return stocks


def normalized(data, ticker, start, end):
    import math

    if (
        data["ticker"] != ticker
        or data["classCode"] != "TQBR"
        or data["timeFrame"] != "D"
    ):
        raise ValueError("Wrong BCS instrument")
    result = {}
    for bar in data.get("bars") or []:
        ts = datetime.fromisoformat(bar["time"])
        if not ts.tzinfo:
            raise ValueError("BCS candle has no zone")
        day = ts.astimezone(MSK).date()
        if not start <= day < end:
            continue
        prices = [float(bar[k]) for k in ("open", "close", "low", "high")]
        o, c, lo, hi = prices
        if (
            not all(map(math.isfinite, prices))
            or not 0 < lo <= min(o, c) <= max(o, c) <= hi
        ):
            raise ValueError("Invalid OHLC")
        result[day.isoformat()] = [day.isoformat(), *prices]
    return result


def history(client, ticker, full=False, day=None):
    import json
    from datetime import date

    if not re.fullmatch(r"[A-Z0-9]{1,12}", ticker):
        raise ValueError()
    today = day or datetime.now(MSK).date()
    first = today - timedelta(days=3653)
    key = "daily-" + ticker
    path = LIVE / (key + ".json")
    try:
        old = json.loads(path.read_bytes())
        if old.get("ticker") != ticker:
            raise ValueError()
    except (OSError, ValueError):
        old = {}
    bars = {r[0]: r for r in old.get("bars", []) if r[0] >= first.isoformat()}
    end = today
    until = first
    if bars and not full:
        until = max(until, date.fromisoformat(max(bars)) - timedelta(days=6))

    def iso(d):
        return d.isoformat() + "T00:00:00+03:00"

    while end > until:
        start = max(until, end - timedelta(days=1300))
        data = client.get(
            CANDLES,
            ticker=ticker,
            classCode="TQBR",
            timeFrame="D",
            startDate=iso(start),
            endDate=iso(end),
        )
        chunk = normalized(data, ticker, start, end)
        bars.update(chunk)
        end = start
        if bars:
            save(
                key,
                dict(
                    ticker=ticker,
                    asof=now(),
                    source="БКС · MOEX TQBR",
                    bars=[bars[d] for d in sorted(bars)],
                ),
            )
        if not full and not chunk and not bars:
            break
    return len(bars)


def collect(client, full=False, limit=None):
    import json

    from .finance import market

    try:
        stocks = catalog(client)
    except (ValueError, ConnectionError, KeyError):
        stocks = json.loads((LIVE / "tqbr.json").read_bytes())["items"]
    tickers = sorted(
        stocks, key=lambda t: (t not in ("X5", "YDEX", "SBER"), t not in market, t)
    )
    total = 0
    failed = []
    updated = 0
    for i, ticker in enumerate(tickers[:limit]):
        try:
            n = history(client, ticker, full)
            if not n:
                failed.append(ticker)
            else:
                total += n
                updated += 1
        except (ValueError, KeyError, ConnectionError, TypeError):
            failed.append(ticker)
        if i % 10 == 0 or i + 1 == len(tickers[:limit]):
            save(
                "daily-status",
                dict(
                    at=now(),
                    processed=i + 1,
                    total=len(tickers[:limit]),
                    updated=updated,
                    bars=total,
                    failed=failed,
                ),
            )
        if len(failed) >= 8 and failed[-8:] == tickers[i - 7 : i + 1]:
            break
    return dict(updated=updated, bars=total, failed=len(failed))


def background_history(access):
    """Update closed daily candles once per Moscow day, outside the tick loop."""
    import json
    import threading

    def update():
        today = datetime.now(MSK).date()
        try:
            meta = json.loads((LIVE / "daily-status.json").read_bytes())
            last = datetime.fromisoformat(meta["at"]).astimezone(MSK)
            if last.date() == today and (
                meta["processed"] == meta["total"]
                or (datetime.now(MSK) - last).total_seconds() < 900
            ):
                return
        except (OSError, ValueError, KeyError):
            pass
        client = Client(access)
        try:
            result = collect(client)
            if result["updated"] >= 100:
                import sys, os, importlib.util
                from pathlib import Path

                if all(
                    importlib.util.find_spec(m)
                    for m in ("numpy", "catboost", "lightgbm", "sklearn")
                ):
                    env = os.environ.copy()
                    if sys.platform == "darwin":
                        env["DYLD_FALLBACK_LIBRARY_PATH"] = str(
                            Path(importlib.util.find_spec("sklearn").origin).parent
                            / ".dylibs"
                        )
                    task = subprocess.run(
                        [sys.executable, "-m", "finagent.panel", "--auto"],
                        env=env,
                        timeout=900,
                        capture_output=True,
                    )
                    save("training", dict(at=now(), ok=task.returncode == 0))
        except subprocess.TimeoutExpired:
            save("training", dict(at=now(), ok=False))
        except (OSError, ValueError, TypeError, KeyError):
            save("daily-failure", {"at": now()})
        finally:
            client.close()

    threading.Thread(target=update, daemon=True, name="moex-daily").start()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    client = local_client()
    try:
        print(collect(client, args.full, args.limit))
    finally:
        client.close()
