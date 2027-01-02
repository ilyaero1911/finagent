"""Private rolling accounts, separate from the reproducible benchmark."""

import json
import math
import subprocess
import time
from datetime import datetime, timezone

from . import fns
from .registry import valid_inn
from .sources import LIVE, now, save


def read(key, fallback):
    try:
        return json.loads((LIVE / f"{key}.json").read_bytes())
    except (OSError, ValueError):
        return fallback


def checked(row, inn):
    values = row["values"]
    if (
        row["inn"] != inn
        or row["currency"] != "RUB"
        or row["standard"] != "РСБУ"
        or not 1990 <= row["year"] < datetime.now(timezone.utc).year
        or not all(
            type(v) in (int, float) and math.isfinite(v) for v in values.values()
        )
        or values.get("assets", 0) <= 0
        or "revenue" not in values
        or not row["url"].startswith(fns.BASE + "/organizations-card/")
    ):
        raise ValueError("invalid statement")
    return row


def refresh(ticker, inn):
    if not valid_inn(inn):
        raise ValueError("Invalid INN")
    key = "filing-" + inn
    previous = read(key, {})
    old = {r["year"]: r for r in previous.get("rows", [])}
    try:
        fetched = fns.fetch(ticker, inn)
        updated = {r["year"]: checked(r, inn) for r in fetched}
        if len(updated) != len(fetched):
            raise ValueError("duplicate fiscal year")
        state = "ok" if updated else "unavailable"
        old.update(updated)
    except StopIteration:
        state = "unavailable"
    except (KeyError, ValueError, TypeError):
        state = "invalid"
    except (subprocess.SubprocessError, OSError):
        state = "network"
    result = dict(
        checked=now(),
        verified=now() if state == "ok" else previous.get("verified"),
        inn=inn,
        status=state,
        rows=[old[y] for y in sorted(old, reverse=True)],
    )
    save(key, result)
    return result


def collect(limit=15):
    records = read("cbr-issuers", {}).get("items", {})
    pairs = {v["inn"]: k for k, v in sorted(records.items(), reverse=True)}
    for t, inn in fns.INNS.items():
        if t in records and inn == records[t]["inn"]:
            pairs[inn] = t

    def age(inn):
        item = read("filing-" + inn, {})
        return (
            item.get("checked", ""),
            pairs[inn],
        )

    todo = sorted(pairs, key=age)[:limit]
    counts = {}
    # Retry only temporary failures after the first pass, without starving new issuers.
    start = time.monotonic()
    retry = []
    for attempt, batch in enumerate((todo, retry)):
        for inn in batch:
            if attempt and time.monotonic() - start > 510:
                break
            r = refresh(pairs[inn], inn)
            if attempt:
                counts["network"] -= 1
            elif r["status"] == "network":
                retry.append(inn)
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            save("filings-status", dict(at=now(), batch=len(todo), counts=counts))
            time.sleep(1.0)
    return counts


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=15)
    print(collect(parser.parse_args().limit))
