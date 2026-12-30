import asyncio
import json
from datetime import datetime, timezone, timedelta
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
    from websockets.asyncio.server import serve
    from websockets.asyncio.client import connect
    from websockets.exceptions import ConnectionClosed

    async def run():
        messages = []

        async def handle(socket):
            sub = json.loads(await socket.recv())
            assert sub["dataType"] == 3 and sub["subscribeType"] == 0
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
