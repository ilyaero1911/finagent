import json
from datetime import datetime, timedelta

from finagent.quotes import MSK, parse, render


def test_filter_and_expiry():
    clock = datetime(2026, 1, 1, 12, tzinfo=MSK)
    r = {
        "ticker": "X5",
        "trading_ground_acronym": "MOEX",
        "currency_name": "RUB",
        "last_price.numeric": 123.5,
        "last_price_date": "01.01.2026 11:40:00",
    }
    rows = [
        r,
        {**r, "last_price.numeric": -1},
        {**r, "currency_name": "USD", "ticker": "YDEX"},
        {**r, "last_price_date": "02.01.2026 11:40:00"},
        {**r, "trading_ground_acronym": "NYSE", "ticker": "SBER"},
    ]
    x = parse("var stocksForTreemap = " + json.dumps(rows) + ";", clock)
    assert set(x) == {"X5"}
    assert render(x["X5"], clock)["age_minutes"] == 20
    assert render(x["X5"], clock + timedelta(hours=1))["mode"] == "stale"


def test_cards_are_venue_checked():
    import pytest
    from finagent.quotes import card

    clock = datetime(2026, 1, 1, 12, tzinfo=MSK)
    text = '<input id="tw-ticker-value" value="PIKK"><div class="filter_item_ttl js_switch">Московская Биржа</div><div class="mainPrice red"> 123.00 RUB <span class="gray">LAST на  31.12.2025</span>'
    x = render(card("PIKK", text, clock), clock)
    assert x["mode"] == "stale" and x["age_minutes"] is None
    with pytest.raises(ValueError):
        card("MGNT", text, clock)
    with pytest.raises(ValueError):
        card("PIKK", text.replace("Московская Биржа", "OTHER"), clock)


def test_delayed_chart_keeps_one_day_and_no_live_label(tmp_path, monkeypatch):
    from finagent import quotes, sources

    monkeypatch.setattr(quotes, "LIVE", tmp_path)
    monkeypatch.setattr(sources, "LIVE", tmp_path)
    at = datetime(2026, 1, 1, 12, tzinfo=MSK)
    for i, price in [(0, 44), (5, 47), (5, 49), (3, 50), (10, 46)]:
        row = {
            "ticker": "X5",
            "source": "InvestFunds · MOEX",
            "last": price,
            "asof": (at + timedelta(minutes=i)).isoformat(),
        }
        quotes.merge({"X5": row})
    chart = quotes.instrument("X5", at + timedelta(minutes=20))
    assert [v for _, v in chart["samples"]] == [44, 49, 46]
    assert not chart["bars"] and not chart["connected"]
    assert chart["latest"]["mode"] == "delayed"
    assert quotes.instrument("X5", at + timedelta(hours=2))["latest"]["mode"] == "stale"
    assert quotes.samples("X5", {**row, "source": "other"}) == []
    assert quotes.samples("X5", {**row, "asof": "2026-01-02"}) == []
    next_day = (at + timedelta(days=1)).isoformat()
    quotes.merge({"X5": {**row, "asof": next_day}})
    assert quotes.instrument("X5", at + timedelta(days=1))["samples"] == [
        [next_day, 46]
    ]
