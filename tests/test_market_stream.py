import asyncio
import json
from datetime import datetime, timedelta, timezone

from finagent import quotes, stream

clock = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)


def quote(ts):
    return dict(
        ticker="X5",
        classCode="TQBR",
        responseType="Quotes",
        securityTradingStatus=17,
        currency="RUB",
        dateTime=ts.isoformat(),
        last=123.4,
    )


def test_bcs_rules():
    row = stream.decode("bcs", quote(clock - timedelta(milliseconds=200)), {}, clock)
    assert row["lag_ms"] == 200 and row["time_kind"] == "quote"
    for patch in [
        {"securityTradingStatus": 18},
        {"ticker": "UNKNOWN"},
        {"classCode": "OTHER"},
        {"currency": "USD"},
        {"last": float("nan")},
        {"last": -1},
        {"dateTime": (clock - timedelta(minutes=15)).isoformat()},
        {"dateTime": (clock + timedelta(seconds=5)).isoformat()},
    ]:
        assert stream.decode("bcs", {**quote(clock), **patch}, {}, clock) is None


def test_alor_identity():
    msg = {
        "guid": "abc",
        "data": dict(
            symbol="X5",
            exchange="MOEX",
            last_price=123,
            last_price_timestamp=int(clock.timestamp()) - 1,
        ),
    }
    assert not stream.decode("alor", msg, {}, clock)
    assert stream.decode("alor", msg, {"abc": "X5"}, clock)["time_kind"] == "trade"
    assert not stream.decode("alor", msg, {"abc": "X5"}, clock + timedelta(seconds=11))


def test_dead_and_old_feeds(tmp_path, monkeypatch):
    monkeypatch.setattr(quotes, "LIVE", tmp_path)
    row = stream.decode("bcs", quote(clock), {}, clock)

    def store(t):
        (tmp_path / "broker.json").write_text(
            json.dumps(dict(heartbeat=t.isoformat(), items={"X5": row}))
        )

    store(clock)
    assert quotes.broker(clock)["X5"]["mode"] == "stream"
    assert not quotes.broker(clock + timedelta(seconds=5))
    store(clock + timedelta(seconds=11))
    assert not quotes.broker(clock + timedelta(seconds=11))


def test_session_on_loopback():
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve
    from websockets.exceptions import ConnectionClosed

    async def run():
        messages = []

        async def handle(socket):
            sub = json.loads(await socket.recv())
            assert sub["dataType"] == 2 and sub["subscribeType"] == 0
            assert {i["ticker"] for i in sub["instruments"]} == stream.RU
            await socket.send(json.dumps(quote(datetime.now(timezone.utc))))

        async with serve(handle, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}", proxy=None) as conn:
                try:
                    await stream.consume(
                        conn, "bcs", "local-test", write=messages.append
                    )
                except ConnectionClosed:
                    pass
        assert messages[0]["X5"]["last"] == 123.4
        assert "local-test" not in str(messages)

    asyncio.run(run())


def test_auth_rejection_stops_without_retry(monkeypatch):
    import pytest

    attempts = []

    def reject(secret):
        attempts.append(1)
        raise PermissionError()

    monkeypatch.setattr(stream, "exchange", reject)
    monkeypatch.setattr(stream, "publish", lambda rows: None)
    with pytest.raises(PermissionError):
        asyncio.run(stream.run("bcs", "test"))
    assert attempts == [1]


def trade(at, price=102.5):
    return dict(
        ticker="X5",
        classCode="TQBR",
        responseType="LastTrades",
        dateTime=at.isoformat(),
        price=price,
    )


def test_tqbr_trades_and_rejections():
    msg = trade(clock)
    row = stream.decode("bcs", msg, {}, clock)
    assert row["time_kind"] == "trade" and row["last"] == 102.5
    for bad in [
        {"classCode": "TQTD"},
        {"ticker": "US"},
        {"price": 0},
        {"price": float("inf")},
        {"dateTime": "none"},
        {"price": False},
    ]:
        assert stream.decode("bcs", {**msg, **bad}, {}, clock) is None
    t, sub = stream.subscriptions("alor", "test")[0]
    assert (
        sub["opcode"] == "AllTradesGetAndSubscribe" and not sub["includeVirtualTrades"]
    )
    data = dict(
        board="TQBR",
        symbol=t,
        price=42.5,
        timestamp=int(clock.timestamp() * 1000) - 70,
        existing=False,
    )

    def parse(**change):
        return stream.decode(
            "alor", dict(guid="abc", data={**data, **change}), {"abc": t}, clock
        )

    assert parse()["lag_ms"] == 70
    assert not parse(board="OTHER") and not parse(exchange="NASDAQ")
    assert not parse(existing=True) and not parse(symbol="OTHER")
    assert not parse(timestamp=int(clock.timestamp()) * 1000 - 11000)


def test_minute_chart_and_session_boundaries(tmp_path, monkeypatch):
    from finagent import sources

    monkeypatch.setattr(sources, "LIVE", tmp_path)
    monkeypatch.setattr(quotes, "LIVE", tmp_path)
    store = stream.Minutes()
    previous = None
    for i, price in enumerate([20, 22, 17, 21]):
        at = clock + timedelta(seconds=i)
        previous = store.append(
            stream.decode("bcs", trade(at, price), {}, at), previous
        )
    assert previous["bar"] == ["2026-01-01T13:00", 20, 21, 17, 22]
    at = clock + timedelta(seconds=61)
    final = store.append(stream.decode("bcs", trade(at, 30), {}, at), previous)
    sources.save(
        "broker", {"items": {"X5": final}, "heartbeat": at.isoformat(), "active": True}
    )
    payload = quotes.instrument("X5", at)
    assert payload["bars"] == [previous["bar"], ["2026-01-01T13:01", 30, 30, 30, 30]]
    assert quotes.instrument("YDEX", at)["bars"] == []
    assert payload["connected"] and payload["latest"]["mode"] == "stream"
    sources.save(
        "quotes",
        {
            "X5": dict(
                ticker="X5", last=33, asof=(clock - timedelta(minutes=40)).isoformat()
            )
        },
    )
    delayed = quotes.instrument("X5", at + timedelta(seconds=5))
    assert (
        not delayed["bars"]
        and delayed["latest"]["mode"] == "delayed"
        and not delayed["connected"]
    )
    sources.save(
        "broker",
        {
            "items": {"X5": {**final, "session": "different"}},
            "heartbeat": at.isoformat(),
        },
    )
    assert quotes.instrument("X5", at)["bars"] == [final["bar"]]
    day = at + timedelta(days=1)
    first = store.append(stream.decode("bcs", trade(day), {}, day), final)
    sources.save("broker", {"items": {"X5": first}, "heartbeat": day.isoformat()})
    assert quotes.instrument("X5", day)["bars"] == [first["bar"]]


def test_scoped_sse_and_unsupported_instrument(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException

    from finagent.api import events

    monkeypatch.setattr(quotes, "LIVE", tmp_path)

    async def verify():
        with pytest.raises(HTTPException) as exc:
            await events("MSFT")
        assert exc.value.status_code == 404
        response = await events("X5")
        iterator = response.body_iterator
        assert (await anext(iterator)).startswith("retry:")
        frame = await anext(iterator)
        assert json.loads(frame.removeprefix("data: ")) == dict(
            ticker="X5", latest=None, bars=[], connected=False
        )
        await iterator.aclose()

    asyncio.run(verify())
