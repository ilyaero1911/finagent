from types import SimpleNamespace
import time

import numpy as np
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from finagent import copilot, distress, studio, tft, intelligence, sentiment


@pytest.fixture()
def memory(monkeypatch, tmp_path):
    monkeypatch.setattr(copilot, "LIVE", tmp_path)
    monkeypatch.setattr(copilot, "context", lambda s, _: [dict(ticker=t) for t in s])

    def submit(uid="a", remember=True):
        job = copilot.enqueue(uid, "Какие риски?", ["X5"], "МСФО", remember)["job"]
        return copilot.read("prompt-" + job, {})

    return submit


def test_memory_latest_and_isolation(memory):
    for i in range(4):
        task = memory()
        copilot.complete(task, "Снизилась прибыль X5.")
        assert copilot.result("a", task["job"])["status"] == "ok"
        assert not copilot.result("b", task["job"])
    assert not copilot.memories("b")
    assert len(memory()["history"]) == 3
    assert not memory(remember=False)["history"]
    assert copilot.result("a", "../../.env") is None


def test_forget_while_in_flight(memory):
    a = memory()
    b = memory("b")
    copilot.complete(b, "Отчётность")
    copilot.forget("a")
    copilot.complete(a, "Текст")
    assert not copilot.result("a", a["job"])
    assert not copilot.memories("a")
    assert len(copilot.memories("b")) == 1


def test_guard_and_expiry(memory):
    a = memory()
    copilot.complete(a, "X5 выросла на 77%.")
    assert copilot.result("a", a["job"])["status"] == "review"
    assert not copilot.memories("a")
    assert copilot.unverified("https://example.org", [])
    b = memory(remember=False)
    copilot.complete(b, "Текст")
    assert not copilot.memories("a")
    copilot.save("memo-a-older", {"created": time.time() - 91 * 86400})
    assert not copilot.memories("a")
    with pytest.raises(HTTPException):
        studio.account(SimpleNamespace(state=SimpleNamespace()))


def test_time_split_and_forward_targets():
    dates = np.arange("2020-01-01", "2021-01-01", dtype="datetime64[D]")
    bars = [[str(d), 100 + i, 100 + i, 99 + i, 101 + i] for i, d in enumerate(dates)]
    days, end, x, y, last = tft.samples(bars)
    assert days[0] == dates[24] and end[0] == dates[34]
    assert y[0, 9] == pytest.approx(100 * (134 / 124 - 1))
    tr, va, te = tft.cut(days, end)
    assert end[tr].max() < days[va].min()
    assert end[va].max() < days[te].min()
    bars[25][2] *= 1.005
    np.testing.assert_array_equal(x[0], tft.samples(bars)[2][0])
    assert last.shape == (24, 4)
    with pytest.raises(ValueError):
        tft.samples(bars[::-1])


def test_freshness(monkeypatch, tmp_path):
    day = intelligence.datetime.now(intelligence.MSK).date().isoformat()
    source = tmp_path / "series"
    source.touch()
    monkeypatch.setattr(
        intelligence.research, "directory", lambda: {"X5": {"ticker": "X5"}}
    )
    monkeypatch.setattr(intelligence.research, "series_path", lambda t: source)
    monkeypatch.setattr(intelligence.research, "statements", lambda *a: [])
    monkeypatch.setattr(intelligence, "technical", lambda *a: dict(day=day))
    m = dict(scores={"X5": dict(day=day)}, loss=1, base=2)
    monkeypatch.setattr(
        intelligence, "read", lambda k, default: m if k == "tft" else default
    )
    assert intelligence.scan()["items"][0]["tft"]
    m["loss"] = 3
    assert not intelligence.scan()["items"][0]["tft"]
    m["loss"] = 1
    m["scores"]["X5"]["day"] = "2020-01-01"
    assert not intelligence.scan()["items"][0]["tft"]


def test_rank_limits_and_fallback(tmp_path, monkeypatch):
    assert distress.rank([500] * 6)["percentile"] is None
    with pytest.raises(ValueError):
        distress.rank([float("nan")] * 6)
    body = dict(
        assets=100, ca=40, cl=24, profit=6, revenue=150, cash=4, equity=35, sector="C"
    )
    with pytest.raises(ValidationError):
        studio.Balance(**(body | dict(sector="B")))
    with pytest.raises(HTTPException):
        studio.distress(studio.Balance(**(body | dict(cash=99))))
    key = tmp_path / "token"
    key.write_text("test")
    monkeypatch.setattr(studio, "RISK_KEY", key)

    def post(self, url, **kwargs):
        assert len(kwargs["json"]) == 6 and not self.trust_env
        return SimpleNamespace(status_code=200, json=lambda: dict(version="other"))

    monkeypatch.setattr(studio.requests.Session, "post", post)
    result = studio.distress(studio.Balance(**body))
    assert result["backend"].startswith("Резервный")
    assert 0 <= result["percentile"] <= 99 and "probability" not in result


def test_ownership(monkeypatch):
    monkeypatch.setattr(studio, "RU", set(intelligence.HOLDINGS))
    monkeypatch.setattr(intelligence, "graph", lambda _: dict(edges=[]))
    monkeypatch.setattr(studio, "read", lambda _, fallback: fallback)
    edges = studio.graph("ROSN")["edges"]
    assert any(
        e.get("asof") == "2021-07-01" and e["kind"] == "Цепочка владения" for e in edges
    )
    assert any(
        e.get("ticker") == "SBER" and e["other"].startswith("https://") for e in edges
    )
    assert all(x["url"].startswith("https://") for x in edges)


def test_news_key_and_disagreement(monkeypatch):
    title = "ЦБ опубликовал обзор"
    data = {
        "headlines": {
            "items": [
                dict(
                    title=title,
                    url="https://www.cbr.ru",
                    date="Tue, 12 May 2026 12:00:00 GMT",
                )
            ]
        },
        "semantic-news": {"items": {sentiment.key(title): dict(consensus=None)}},
    }
    monkeypatch.setattr(intelligence, "read", lambda k, f: data.get(k, f))
    assert intelligence.news()[0]["nlp"]["consensus"] is None
