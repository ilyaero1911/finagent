import asyncio
from datetime import date

import numpy as np
import pytest
import requests

from finagent import bcs, corporate, dividends, forecast, research, stream


@pytest.mark.parametrize(
    "body,error",
    [
        (b"<html>Forbidden</html>", stream.BrokerUnavailable),
        (b'{"error":"invalid_grant"}', PermissionError),
    ],
)
def test_oauth_errors(monkeypatch, body, error):
    response = requests.Response()
    response.status_code = 403
    response._content = body
    monkeypatch.setattr(requests.Session, "post", lambda *a, **k: response)
    with pytest.raises(error):
        stream.exchange("fake")


def test_channels_merge():
    snapshots, sizes, admitted = [], [], []

    async def channel(group, deliver, guard):
        assert guard()
        sizes.append(len(group))
        deliver(dict.fromkeys(group, True))

    asyncio.run(
        stream.multiplex(
            channel,
            snapshots.append,
            lambda: admitted.append(True) or True,
            list(range(259)),
        )
    )
    assert sorted(sizes) == [59, 100, 100]
    assert len(admitted) == 1
    assert snapshots == [dict.fromkeys(range(259), True)]


def test_rejected_subscription_renews(monkeypatch):
    from websockets.asyncio import client

    class Socket:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

    attempts = []

    async def consume(ws, provider, access, **kwargs):
        attempts.append(access)
        if len(attempts) == 1:
            raise stream.MarketUnauthorized()
        raise StopAsyncIteration()

    async def pause(seconds):
        pass

    monkeypatch.setattr(client, "connect", Socket)
    monkeypatch.setattr(stream, "RU", ["SBER"])
    monkeypatch.setattr(stream, "consume", consume)
    monkeypatch.setattr(stream, "exchange", lambda key: (str(len(attempts)), key, 3600))
    monkeypatch.setattr(asyncio, "sleep", pause)
    with pytest.raises(StopAsyncIteration):
        asyncio.run(stream.run("bcs", "test"))
    assert attempts == ["0", "1"]


def test_future_independent_features():
    close = np.arange(100, 300, dtype=float)
    a, original, _ = forecast.features(close)
    close[121] = 100
    b, updated, _ = forecast.features(close)
    np.testing.assert_array_equal(a[:61], b[:61])
    assert original[60] == 0 and updated[60] == 1


def test_stale_forecasts_hidden(tmp_path, monkeypatch):
    monkeypatch.setattr(research, "series_path", lambda t: tmp_path)
    monkeypatch.setattr(
        forecast, "from_file", lambda *a: dict(available=True, asof="2000-01-01")
    )
    result = research.research("X5")
    assert result["analysis"] and not result["market"]["available"]


def test_missing_provider_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("OFDATA_KEY_FILE", str(tmp_path / "missing"))
    response = corporate.legal("9722079341")
    assert response["cases"] is response["enforcements"] is None
    assert response["status"] == "unconfigured"


def test_invalid_ohlc():
    data = dict(
        ticker="SBER",
        classCode="TQBR",
        timeFrame="D",
        bars=[dict(time="2025-01-01T10:00:00Z", open=50, close=60, low=51, high=70)],
    )
    with pytest.raises(ValueError):
        bcs.normalized(data, "SBER", date(2025, 1, 1), date(2025, 2, 1))


def test_dividends_exclude_projections():
    row = "<tr><td>{}</td><td>10.01.2025</td><td>1</td><td>5,50</td></tr>"
    html = (
        f'<a href="{dividends.BASE}sber"><table>Дата закрытия реестра'
        + row.format("прогноз")
        + row.format("2024")
        + "</table>"
    )
    assert dividends.extract(html, "SBER", date(2025, 2, 1))["items"] == [
        dict(day="2025-01-10", rub=5.5)
    ]


def test_accounts_retry_only_transient_failures(monkeypatch):
    from finagent import filings

    calls = []

    def fetch(ticker, inn):
        calls.append(ticker)
        return {"status": next(outcomes)}

    outcomes = iter(["network", "unavailable", "ok"])
    monkeypatch.setattr(
        filings,
        "read",
        lambda k, d: (
            {"items": {"AAA": {"inn": "1"}, "BBB": {"inn": "2"}}}
            if k == "cbr-issuers"
            else {}
        ),
    )
    monkeypatch.setattr(filings, "refresh", fetch)
    monkeypatch.setattr(filings.time, "sleep", lambda t: None)
    monkeypatch.setattr(filings, "save", lambda *args: None)
    assert filings.collect(2) == {"network": 0, "unavailable": 1, "ok": 1}
    assert calls == ["AAA", "BBB", "AAA"]
