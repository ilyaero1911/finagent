"""On-demand read-only order books, independent of last-trade sockets."""

import asyncio
import json
import math
import ssl
import time
from datetime import datetime, timezone

import certifi

from .sources import LIVE, RU, now, save


def wanted():
    result = []
    for path in LIVE.glob("watch-*.json"):
        ticker = path.stem[6:]
        if ticker not in RU:
            continue
        try:
            stamp = path.stat().st_mtime
            if -2 <= time.time() - stamp < 22:
                result.append((stamp, ticker))
        except OSError:
            pass
    return {t for _, t in sorted(result, reverse=True)[:12]}


def decode(msg, symbols, clock):
    try:
        if (
            msg["ticker"] not in symbols
            or msg["classCode"] != "TQBR"
            or msg["responseType"] != "OrderBook"
        ):
            return
        lag = (clock - datetime.fromisoformat(msg["dateTime"])).total_seconds()
        if not 0 <= lag <= 10:
            return
        out = dict(asof=msg["dateTime"], lag_ms=round(lag * 1000), ticker=msg["ticker"])
        for side in ("asks", "bids"):
            levels = []
            for row in msg[side][:20]:
                p, q = float(row["price"]), float(row["quantity"])
                if not (math.isfinite(p) and math.isfinite(q) and p > 0 and q > 0):
                    return
                levels.append([p, q])
            out[side] = sorted(levels, reverse=side == "bids")
        return out
    except (TypeError, ValueError, KeyError, OverflowError):
        return


async def run(access):
    from websockets.asyncio.client import connect

    from .stream import BCS

    class Direct(connect):
        def process_redirect(self, exc):
            return exc

    while True:
        try:
            if not wanted():
                await asyncio.sleep(1)
                continue
            async with Direct(
                BCS,
                additional_headers={"Authorization": "Bearer " + access},
                proxy=None,
                ssl=ssl.create_default_context(cafile=certifi.where()),
                open_timeout=10,
                close_timeout=2,
            ) as ws:
                active = set()
                confirmed = set()
                after = 0
                writes = {}
                while True:
                    if time.monotonic() >= after:
                        targets = wanted()
                        if not targets:
                            break
                        for kind, subset in (
                            (1, active - targets),
                            (0, targets - active),
                        ):
                            if subset:
                                await ws.send(
                                    json.dumps(
                                        dict(
                                            subscribeType=kind,
                                            dataType=0,
                                            depth=20,
                                            instruments=[
                                                dict(ticker=t, classCode="TQBR")
                                                for t in sorted(subset)
                                            ],
                                        )
                                    )
                                )
                        active = targets
                        confirmed &= active
                        save(
                            "depth-service", dict(at=now(), confirmed=sorted(confirmed))
                        )
                        after = time.monotonic() + 2
                    try:
                        msg = json.loads(await asyncio.wait_for(ws.recv(), 1))
                    except asyncio.TimeoutError:
                        continue
                    if msg.get("errors"):
                        raise ValueError()
                    if (
                        msg.get("responseType") == "OrderBookSuccess"
                        and msg.get("subscribeType") == 0
                        and msg.get("ticker") in active
                    ):
                        confirmed.add(msg["ticker"])
                    row = decode(msg, active, datetime.now(timezone.utc))
                    if row and time.monotonic() > writes.get(row["ticker"], 0):
                        save("depth-" + row["ticker"], row)
                        writes[row["ticker"]] = time.monotonic() + 0.2
        except Exception:
            save("depth-service", dict(at=now(), confirmed=[], retry=True))
            await asyncio.sleep(15)
