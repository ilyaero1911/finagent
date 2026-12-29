import functools
import json
import os
import time
from pathlib import Path

import redis
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from .agents import ask
from .finance import labels, read, risk, rows, summary
from .sources import daily, news, sec

cache = (
    redis.Redis.from_url(
        os.environ["REDIS_URL"], socket_timeout=0.5, socket_connect_timeout=0.5
    )
    if os.getenv("REDIS_URL")
    else None
)
app = FastAPI(title="FinAgent", version="1.0")
count = Counter("finagent_questions", "Research requests", ["outcome"])
latency = Histogram("finagent_seconds", "Research duration")


class Query(BaseModel):
    q: str = Field(min_length=2, max_length=400)
    ticker: str = Field(pattern="^[A-Z0-9]{1,10}$")
    standard: str = Field(max_length=16)
    year: int = Field(ge=1900, le=2100)


@app.get("/api/health")
def health():
    return dict(ok=True, rows=len(rows), index=Path(".cache/index56.json").exists())


@app.get("/api/data")
def data():
    return dict(
        rows=[summary(r) for r in rows],
        labels=labels,
        risk=risk,
        health=health(),
        retrieval=read("reports/retrieval.json"),
        router={k: v["accuracy"] for k, v in read("reports/router.json").items()},
    )


@app.post("/api/ask")
def query(s: Query):
    with latency.time():
        a = ask(**s.model_dump())
    count.labels("verified" if a["verified"] else "abstain").inc()
    return a


@functools.lru_cache(maxsize=128)
def fetch(key, minute):
    if key == "news":
        return news()
    return sec(key) if key in ["AAPL", "MSFT"] else daily(key)


@app.get("/api/live/{key}")
def live(key: str):
    try:
        name = "finagent:live:" + key
        if cache:
            try:
                payload = cache.get(name)
                if payload:
                    return json.loads(payload)
            except redis.RedisError:
                pass
        value = fetch(key, int(time.time() / 60))
        if cache:
            try:
                cache.setex(name, 45, json.dumps(value))
            except redis.RedisError:
                pass
        return value
    except Exception:
        raise HTTPException(503, "Источник недоступен. Архивные показатели сохранены.")


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


if Path("web/dist").is_dir():
    app.mount("/", StaticFiles(directory="web/dist", html=True), name="terminal")
