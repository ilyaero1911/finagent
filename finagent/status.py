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
    return {
        key: json.loads(p.read_text())
        for key in sorted(ALLOWED)
        if (p := LIVE / f"status-{key}.json").exists()
    }
