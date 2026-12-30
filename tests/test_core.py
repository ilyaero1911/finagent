import pytest
from fastapi.testclient import TestClient

from finagent.agents import ask, check
from finagent.api import app
from finagent.finance import derive, numbers, rows, series, summary
from finagent.fns import parse
from finagent.sources import annual

client = TestClient(app)


def query(q):
    return ask(q=q, ticker="X5", year=2025, standard="МСФО")


def test_lineage():
    for r in rows:
        a = summary(r)
        for key, items in a["evidence"].items():
            assert items and all(i["url"].startswith("https://") for i in items)
            assert all(i["year"] <= r["year"] for i in items)


def test_unique():
    assert len({(x["ticker"], x["year"], x["standard"]) for x in rows}) == len(rows)


def test_scopes():
    a = query("Сравни выручку X5 по МСФО и РСБУ")
    assert [i["value"] for i in a["facts"]] == [4642034, 85661.971]
    assert len(a["trace"]) == 7


def test_division():
    assert "liquidity" not in derive({"ca": 5, "cl": 0})
    assert "margin" not in derive({"profit": 5, "revenue": 0})
    assert "net" not in derive({"short": 10, "cash": 3})


def test_period():
    assert numbers(series("YDEX", "МСФО")[-1])["net"] == 19462
    assert numbers(series("X5", "МСФО")[-1])["net"] == 226974
    assert "growth" not in numbers(series("X5", "РСБУ")[0])


def test_pages():
    a = query("Маржа Apple за 2024")
    assert a["verified"] and a["facts"][0]["sources"][0]["url"].endswith("#page=32")


@pytest.mark.parametrize(
    "q",
    [
        "Выручка за 2035",
        "Выручка TSLA",
        "Выручка Сбера",
        "Выручка Apple по РСБУ",
        "Чистая прибыль X5 за 2018",
    ],
)
def test_unavailable(q):
    assert not query(q)["verified"]


def test_tampering():
    a = query("Выручка")
    a["facts"][0]["value"] += 1
    assert not check(a)["verified"]


def test_sec():
    rows = [
        dict(
            start="2024-01-01",
            end="2024-12-31",
            filed="2025-01-01",
            form="10-K",
            fp="FY",
            accn="abc",
            val=1,
        )
    ]
    rows.append(dict(rows[0], start="2024-10-01", val=99))
    assert (
        annual({"facts": {"us-gaap": {"Assets": {"units": {"USD": rows}}}}})[0]["usd"]
        == 1
    )


def test_fns():
    c = {
        "balance": {"current1600": 3000, "current1700": 3000},
        "financialResult": {"current2110": 1101},
        "bfoOrganizationInfo": {"fullName": "Example", "inn": "123"},
    }
    payload = [{"period": "2023", "typeCorrections": [{"type": 12, "correction": c}]}]
    assert list(parse(payload, "TEST", "123", 1))[0]["values"]["revenue"] == 1.101
    assert not list(parse(payload, "TEST", "999", 1))
    c["balance"]["current1700"] = 0
    with pytest.raises(ValueError):
        list(parse(payload, "TEST", "123", 1))


def test_api():
    assert client.get("/api/data").json()["health"]["ok"]
    assert client.post("/api/ask", json={"q": "a"}).status_code == 422
    assert client.get("/metrics").status_code == 200


def test_horizon():
    from finagent.finance import risk

    assert all(f["last_label"] < f["start"] for f in risk["folds"])
    assert "target" not in risk["features"]


@pytest.mark.parametrize(
    "issuer,symbol",
    [
        ("Магнита", "MGNT"),
        ("Аэрофлота", "AFLT"),
        ("Лукойла", "LKOH"),
        ("Газпрома", "GAZP"),
        ("МТС", "MTSS"),
    ],
)
def test_russian_legal_entities(issuer, symbol):
    row = series(symbol, "РСБУ")[-1]
    answer = query(f"Выручка {issuer} за {row['year']}")
    assert answer["facts"][0]["ticker"] == symbol
    assert answer["facts"][0]["value"] == row["values"]["revenue"]


def test_moex_scope():
    payload = client.get("/api/data").json()
    assert len(payload["rows"]) == payload["health"]["rows"] == 52
    assert {r["standard"] for r in payload["rows"]} == {"МСФО", "РСБУ"}
    assert len({r["ticker"] for r in payload["rows"]}) == 12
    assert client.get("/api/live/MSFT").status_code == 404
    assert "AAPL" not in client.get("/api/sources").json()
    for r in rows:
        if r["currency"] == "USD":
            assert client.get("/api/pdf/" + r["sha256"]).status_code == 404
    for q in ["Выручка Apple за 2024", "Обзор MSFT", "Сравни X5 и Microsoft"]:
        a = client.post(
            "/api/ask", json=dict(q=q, ticker="X5", standard="МСФО", year=2024)
        ).json()
        assert not a["verified"] and not a["notes"]
    assert (
        client.post(
            "/api/ask",
            json=dict(q="Обзор", ticker="AAPL", standard="US GAAP", year=2024),
        ).status_code
        == 404
    )


def test_moex_chart_uses_only_local_revision(tmp_path, monkeypatch):
    from finagent import sources
    from finagent.finance import risk

    monkeypatch.setattr(sources, "LIVE", tmp_path)
    assert client.get("/api/history/AAPL").status_code == 404
    assert client.get("/api/history/X5").json() == []
    folder = tmp_path / "history" / risk["revision"]
    folder.mkdir(parents=True)
    (folder / "X5.json").write_text('[["2025-01-10", 2, 3, 1, 4]]')
    assert client.get("/api/history/X5").json() == [["2025-01-10", 2, 3, 1, 4]]
