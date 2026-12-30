import pytest

from finagent import sources as s


def test_board_and_previous_close():
    data = {
        "marketdata": {
            "columns": ["SECID", "BOARDID", "LAST", "SYSTIME"],
            "data": [["X5", "TEST", 2, "2025-01-01"], ["X5", "TQBR", None, None]],
        },
        "securities": {
            "columns": ["BOARDID", "SECID", "PREVDATE", "PREVPRICE"],
            "data": [["TQBR", "X5", "2025-01-01", 100]],
        },
    }
    assert s.extract_moex("X5", data)["mode"] == "previous_close"
    data["marketdata"]["data"][1][2:] = [112, "2025-01-02 10:11:12"]
    assert s.extract_moex("X5", data)["last"] == 112
    with pytest.raises(s.NoTrade):
        s.extract_moex("YDEX", data)


def test_sec_identity():
    with pytest.raises(ValueError):
        s.extract_sec("AAPL", {"cik": 789019})


def test_contact(monkeypatch, tmp_path):
    monkeypatch.setattr(s, "LIVE", tmp_path)
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    x = s.update("AAPL")
    assert (x["mode"], x["error"]) == ("archive", "contact_required")
    assert x["items"] and "SEC" not in x["source"]


def test_redis_independent_fallback(monkeypatch, tmp_path):
    monkeypatch.setattr(s, "LIVE", tmp_path)
    s.save("X5", dict(mode="delayed", last=20, asof="2024-01-01"))

    monkeypatch.setattr("finagent.quotes.snapshot",lambda:{})
    def timeout(t):
        raise s.requests.Timeout()

    monkeypatch.setattr(s, "daily", timeout)
    x = s.update("X5")
    assert (x["mode"], x["error"], x["asof"]) == ("cached", "timeout", "2024-01-01")
