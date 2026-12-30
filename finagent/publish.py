from contextlib import closing

"""Publish an immutable document index and transactionally replace the validated snapshot."""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import psycopg
from minio import Minio
from psycopg.types.json import Jsonb
from qdrant_client import QdrantClient, models

from .finance import rows


def objects():
    return Minio(
        os.environ["MINIO_ENDPOINT"],
        access_key=os.environ["MINIO_USER"],
        secret_key=os.environ["MINIO_PASSWORD"],
        secure=True,
        cert_check=True,
    )


def vector_store():
    return QdrantClient(
        url=os.environ["QDRANT_URL"],
        api_key=os.environ["QDRANT_KEY"],
        timeout=30,
        prefer_grpc=False,
        verify="/ca.crt",
    )


def collection():
    h = hashlib.sha256()
    for f in (".cache/index56.json", ".cache/index56.npy"):
        h.update(Path(f).read_bytes())
    return "finagent_" + h.hexdigest()[:16]


def validate():
    keys = {(r["ticker"], r["year"], r["standard"]) for r in rows}
    if not rows or len(keys) != len(rows):
        raise ValueError("Invalid primary key")
    wanted = {r["sha256"] for r in rows if r.get("sha256")}
    files = {
        hashlib.sha256(p.read_bytes()).hexdigest(): p
        for p in Path(".cache/pdf").glob("*.pdf")
    }
    if set(files) != wanted or not files:
        raise ValueError("PDF inventory mismatch. Run make index.")
    data = json.loads(Path(".cache/index56.json").read_text())
    v = np.load(".cache/index56.npy")
    if v.shape != (len(data), 384) or not np.isfinite(v).all() or not len(data):
        raise ValueError("Invalid vector index")
    if {x["doc"] for x in data} != {p.stem for p in files.values()}:
        raise ValueError("Unexpected index documents")
    return files


def vectors(q):
    name = collection()
    data = json.loads(Path(".cache/index56.json").read_bytes())
    v = np.load(".cache/index56.npy")
    if not q.collection_exists(name):
        q.create_collection(
            name,
            vectors_config=models.VectorParams(
                size=384, distance=models.Distance.COSINE
            ),
        )
    if q.count(name, exact=True).count != len(data):
        q.upload_collection(
            name, vectors=v, payload=data, ids=list(range(len(v))), wait=True
        )
    n = q.count(name, exact=True).count
    if n != len(data):
        raise RuntimeError("Incomplete Qdrant commit")
    return n


def read_document(digest):
    if digest not in {r.get("sha256") for r in rows}:
        raise KeyError(digest)
    response = objects().get_object("filings", digest + ".pdf")
    try:
        blob = response.read()
    finally:
        response.close()
        response.release_conn()
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError("Stored document failed SHA-256")
    return blob


def publish():
    files = validate()
    client = objects()
    if not client.bucket_exists("filings"):
        client.make_bucket("filings")
    existing = {x.object_name for x in client.list_objects("filings")}
    for key, p in files.items():
        if key + ".pdf" not in existing:
            client.fput_object(
                "filings", key + ".pdf", str(p), content_type="application/pdf"
            )
        read_document(key)
    with closing(vector_store()) as client:
        n = vectors(client)
    with psycopg.connect(connect_timeout=5) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS statements(ticker text, fy int, standard text, body jsonb NOT NULL, PRIMARY KEY(ticker,fy,standard))"
        )
        db.execute(
            "CREATE TEMP TABLE staged (LIKE statements INCLUDING ALL) ON COMMIT DROP"
        )
        with db.cursor() as cur:
            cur.executemany(
                "INSERT INTO staged VALUES(%s,%s,%s,%s)",
                [(r["ticker"], r["year"], r["standard"], Jsonb(r)) for r in rows],
            )
        db.execute("LOCK TABLE statements IN SHARE ROW EXCLUSIVE MODE")
        db.execute(
            "INSERT INTO statements SELECT * FROM staged ON CONFLICT(ticker,fy,standard) DO UPDATE SET body=EXCLUDED.body WHERE statements.body IS DISTINCT FROM EXCLUDED.body"
        )
        db.execute(
            "DELETE FROM statements a WHERE NOT EXISTS (SELECT 1 FROM staged b WHERE (a.ticker,a.fy,a.standard)=(b.ticker,b.fy,b.standard))"
        )
        db.execute("""CREATE OR REPLACE VIEW growth AS WITH t AS (SELECT ticker,fy,standard,(body->'values'->>'revenue')::numeric AS sales FROM statements)
  SELECT a.*,a.sales/nullif(b.sales,0)-1 AS yoy FROM t a LEFT JOIN t b ON a.ticker=b.ticker AND a.standard=b.standard AND a.fy=b.fy+1""")
        count = db.execute("SELECT count(*) FROM growth").fetchone()[0]
        if count != len(rows):
            raise ValueError("Warehouse row mismatch")
    return dict(
        statements=count, documents=len(files), vectors=n, collection=collection()
    )


if __name__ == "__main__":
    print(publish())
