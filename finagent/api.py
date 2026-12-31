import json
import os
from pathlib import Path

import redis
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field

from .agents import ask
from .finance import labels, read, risk, summary
from .finance import moex_rows as rows
from .sources import ALLOWED, update
from .status import feed_health, probes, sources

cache = (
    redis.Redis.from_url(
        os.environ["REDIS_URL"], socket_timeout=0.5, socket_connect_timeout=0.5
    )
    if os.getenv("REDIS_URL")
    else None
)
app = FastAPI(title="FinAgent", version="1.0")
if os.getenv("ACCESS_CONTROL") == "required":
    from .access import authorize

    app.middleware("http")(authorize)
    if os.getenv("SSO_PORT"):
        from .sso import register

        app.state.cache = cache
        register(app, cache)
count = Counter("finagent_questions", "Research requests", ["outcome"])
latency = Histogram("finagent_seconds", "Research duration")


class Query(BaseModel):
    q: str = Field(min_length=2, max_length=400)
    ticker: str = Field(pattern="^[A-Z0-9]{1,10}$")
    standard: str = Field(max_length=16)
    year: int = Field(ge=1900, le=2100)


@app.get("/api/health")
def health():
    return dict(
        ok=True,
        market="MOEX",
        rows=len(rows),
        index=Path(".cache/index56.json").exists(),
    )


@app.get("/api/data")
def data():
    current = rows
    if os.getenv("PGHOST"):
        import psycopg

        try:
            with psycopg.connect(connect_timeout=3) as db:
                records = {
                    (t, y, s): body
                    for t, y, s, body in db.execute(
                        "SELECT ticker,fy,standard,body FROM statements WHERE body->>'currency'='RUB' AND standard IN ('РСБУ','МСФО')"
                    )
                }
            current = [records[r["ticker"], r["year"], r["standard"]] for r in rows]
            if current != rows or len(records) != len(rows):
                raise ValueError()
        except (psycopg.Error, KeyError, ValueError):
            raise HTTPException(503, "Хранилище не синхронизировано с индексом")

    return dict(
        rows=[summary(r) for r in current],
        labels=labels,
        risk=risk,
        health=health(),
        retrieval=read("reports/retrieval.json"),
        router={k: v["accuracy"] for k, v in read("reports/router.json").items()},
    )


@app.get("/api/history/{ticker}")
def price_history(ticker: str):
    """Daily MOEX candles [Moscow date, open, close, low, high] of the risk snapshot."""
    from .sources import LIVE, RU

    if ticker not in RU:
        raise HTTPException(404, "Неизвестный тикер Мосбиржи")
    path = LIVE / "history" / risk["revision"] / (ticker + ".json")
    try:
        return Response(path.read_bytes(), media_type="application/json")
    except FileNotFoundError:
        return []


@app.post("/api/ask")
def query(s: Query):
    if s.ticker not in {r["ticker"] for r in rows} or s.standard not in {
        "МСФО",
        "РСБУ",
    }:
        raise HTTPException(404, "Доступна только отчётность эмитентов Мосбиржи")
    with latency.time():
        a = ask(moex_only=True, **s.model_dump())
    count.labels("verified" if a["verified"] else "abstain").inc()
    return a


live_count = Counter("finagent_external", "Outbound responses", ["provider", "outcome"])


@app.get("/api/sources")
def states():
    return sources()


feed_up = Gauge(
    "finagent_feed_up",
    "Last scheduled or manual transport check within 96 h",
    ["provider"],
)


@app.get("/api/feeds/ready")
def feeds():
    result = feed_health()
    if not all(result.values()):
        raise HTTPException(503, result)
    return result


@app.get("/api/ready")
def ready():
    checks = (
        probes(cache) if os.getenv("PGHOST") and cache else {"snapshot": bool(rows)}
    )
    if not all(checks.values()):
        raise HTTPException(503, checks)
    return checks


@app.get("/api/pdf/{digest}")
def pdf(digest: str):
    if not os.getenv("MINIO_ENDPOINT") or digest not in {r.get("sha256") for r in rows}:
        raise HTTPException(404)
    from .publish import read_document

    return Response(read_document(digest), media_type="application/pdf")


@app.get("/api/quotes")
def quotes():
    from .quotes import board

    return board()


@app.get("/api/quotes/events")
async def events(ticker: str | None = None):
    import asyncio
    from datetime import datetime, timezone

    from fastapi.responses import StreamingResponse

    from .quotes import LIVE, RU, board, instrument

    if ticker is not None and ticker not in RU:
        raise HTTPException(404, "Неизвестный тикер Мосбиржи")

    async def data():
        last = None
        # Short sessions re-check authorization on reconnect. Signal a brief
        # retry interval so browsers do not fall behind during the handoff.
        yield "retry: 300\n\n"
        previous = None
        for n in range(1200):
            try:
                revision = (LIVE / "broker.json").stat().st_mtime_ns
            except FileNotFoundError:
                revision = 0
            if revision != last or n % 20 == 0:
                last = revision
                if ticker:
                    payload = await asyncio.to_thread(
                        instrument, ticker, datetime.now(timezone.utc)
                    )
                else:
                    payload = await asyncio.to_thread(board)
                if payload != previous or n % 20 == 0:
                    previous = payload
                    yield "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
            await asyncio.sleep(0.05)

    return StreamingResponse(
        data(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )


@app.get("/api/live/{key}")
def live(key: str):
    if key not in ALLOWED:
        raise HTTPException(404, "Эмитент не найден")
    from datetime import datetime, timezone

    from .quotes import broker

    tick = broker(datetime.now(timezone.utc)).get(key)
    if tick:
        return dict(tick, cache_hit=False)
    name = "finagent:live:v3:" + key
    if cache:
        try:
            payload = cache.get(name)
            if payload:
                return dict(json.loads(payload), cache_hit=True)
        except redis.RedisError:
            pass
    value = update(key)
    live_count.labels(
        "cbr" if key == "news" else "moex",
        value.get("error", "ok"),
    ).inc()
    if cache:
        try:
            cache.setex(name, 120 if value.get("error") else 60, json.dumps(value))
        except redis.RedisError:
            pass
    return dict(value, cache_hit=False)


@app.get("/api/admin", include_in_schema=False)
def admin():
    return Response(status_code=204)


@app.get("/metrics")
def metrics():
    for key, value in feed_health().items():
        feed_up.labels(key).set(int(value))
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


if Path("web/dist").is_dir():
    app.mount("/", StaticFiles(directory="web/dist", html=True), name="terminal")
