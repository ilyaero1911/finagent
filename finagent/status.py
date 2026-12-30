import json
from contextlib import closing

from .finance import rows
from .sources import ALLOWED, LIVE


def probes(cache):
    import psycopg

    from .publish import collection, objects, vector_store

    def warehouse():
        with psycopg.connect(connect_timeout=3) as db:
            return db.execute("SELECT count(*) FROM growth").fetchone()[0] == len(rows)

    def storage():
        return len(list(objects().list_objects("filings"))) == len(
            {r["sha256"] for r in rows if "sha256" in r}
        )

    def vectors():
        with closing(vector_store()) as client:
            return client.count(collection(), exact=True).count == len(
                json.loads(open(".cache/index56.json").read())
            )

    result = {}
    for name, check in [
        ("redis", cache.ping),
        ("postgres", warehouse),
        ("minio", storage),
        ("qdrant", vectors),
    ]:
        try:
            result[name] = bool(check())
        except Exception:
            result[name] = False
    return result


def sources():
    from .quotes import board

    state = {
        key: json.loads(p.read_text())
        for key in sorted(ALLOWED)
        if (p := LIVE / f"status-{key}.json").exists()
    }

    for quote in board()["items"]:
        key = quote["ticker"]
        if key not in ("X5", "YDEX"):
            continue
        existing = state.get(key, {})
        if quote["mode"] in ("delayed", "stream") or quote["asof"] >= existing.get(
            "asof", ""
        ):
            state[key] = dict(quote, checked=quote["received"])
    return state


def feed_health():
    """Report transport success separately from the age of the financial period."""
    from datetime import datetime, timezone

    state = sources()
    result = {}
    for provider, keys in {
        "moex": ["X5", "YDEX"],
        "cbr": ["news"],
    }.items():
        ok = True
        for key in keys:
            record = state.get(key, {})
            try:
                age = (
                    datetime.now(timezone.utc)
                    - datetime.fromisoformat(record["checked"])
                ).total_seconds()
                valid = (
                    0 <= age <= 96 * 3600
                    and not record.get("error")
                    and record.get("mode")
                    in ("delayed", "previous_close", "filing", "feed", "stream")
                )
            except (ValueError, TypeError, KeyError):
                valid = False
            ok = ok and valid
        result[provider] = ok
    return result
