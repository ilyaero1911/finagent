"""Publish reviewed local snapshots into the optional lab profile."""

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


def publish():
    client = Minio(
        "127.0.0.1:9000",
        access_key="finagent",
        secret_key=os.getenv("MINIO_PASSWORD", "local-demo-only"),
        secure=False,
    )
    if not client.bucket_exists("filings"):
        client.make_bucket("filings")
    for p in Path(".cache/pdf").glob("*.pdf"):
        key = hashlib.sha256(p.read_bytes()).hexdigest()
        if key not in {r.get("sha256") for r in rows}:
            raise ValueError(p)
        client.fput_object("filings", key + ".pdf", str(p))
    with psycopg.connect(
        host="127.0.0.1",
        port=5438,
        user="postgres",
        dbname="finagent",
        password=os.getenv("PG_PASSWORD", "local-demo-only"),
    ) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS statements(ticker text, fy int, standard text, body jsonb NOT NULL, PRIMARY KEY(ticker,fy,standard))"
        )
        for r in rows:
            db.execute(
                "INSERT INTO statements VALUES(%s,%s,%s,%s) ON CONFLICT(ticker,fy,standard) DO UPDATE SET body=EXCLUDED.body",
                (r["ticker"], r["year"], r["standard"], Jsonb(r)),
            )
        db.execute("""CREATE OR REPLACE VIEW growth AS WITH t AS (SELECT ticker,fy,standard,(body->'values'->>'revenue')::numeric AS sales FROM statements)
  SELECT a.*,a.sales/nullif(b.sales,0)-1 AS yoy FROM t a LEFT JOIN t b ON a.ticker=b.ticker AND a.standard=b.standard AND a.fy=b.fy+1""")
    vectors(QdrantClient(url="http://127.0.0.1:6333"))


def vectors(q):
    src = Path(".cache/index56.json").read_bytes()
    name = "finagent_" + hashlib.sha256(src).hexdigest()[:12]
    if not q.collection_exists(name):
        q.create_collection(
            name,
            vectors_config=models.VectorParams(
                size=384, distance=models.Distance.COSINE
            ),
        )
    data = json.loads(src)
    v = np.load(".cache/index56.npy")
    if len(data) != len(v):
        raise ValueError("Index length mismatch")
    q.upload_collection(
        name, vectors=v, payload=data, ids=list(range(len(v))), wait=True
    )
    print(name, q.count(name, exact=True).count)


if __name__ == "__main__":
    publish()
