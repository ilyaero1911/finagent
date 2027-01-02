from datetime import datetime, timezone, timedelta
from io import BytesIO
from zipfile import ZipFile
import numpy as np
import pytest
from finagent import panel, portfolio, depth, intelligence, briefing, studio
from finagent.access import required


def test_book_timestamp_prices_and_board():
    now = datetime.now(timezone.utc)
    row = dict(
        ticker="SBER",
        classCode="TQBR",
        responseType="OrderBook",
        dateTime=now.isoformat(),
        bids=[dict(price=101, quantity=10), dict(price=102, quantity=1)],
        asks=[dict(price=103, quantity=2)],
    )
    assert depth.decode(row, {"SBER"}, now)["bids"][0][0] == 102
    assert not depth.decode(row, {"SBER"}, now + timedelta(seconds=11))
    assert not depth.decode(row, {"X5"}, now)
    assert not depth.decode(dict(row, classCode="other"), {"SBER"}, now)
    row["asks"][0]["price"] = float("nan")
    assert not depth.decode(row, {"SBER"}, now)


def test_purged_periods():
    day = np.arange("2020-01-01", "2023-02-01", dtype="datetime64[D]")
    end = day + np.timedelta64(5, "D")
    for train, test in panel.walk(day, end):
        assert end[train].max() < day[test].min()


def test_basket_uses_no_future(monkeypatch):
    rng = np.random.default_rng(42)
    a = np.exp(rng.normal(0, 0.01, (500, 3)).cumsum(0))

    def prices(t):
        return {str(i).zfill(4): v for i, v in enumerate(a[:, int(t)])}

    monkeypatch.setattr(portfolio, "prices", prices)

    def run():
        return portfolio.simulate(["0", "1", "2"], [1, 2, 3], "min", 500, 5)

    before = run()
    a[-1] *= 2
    after = run()
    assert before["weights"] == pytest.approx(after["weights"])
    assert after["stats"]["total"] > before["stats"]["total"]
    assert sum(before["weights"]) == pytest.approx(1)
    assert before["stats"]["cvar"] >= before["stats"]["var"]
    assert all(w >= 0 for w in before["weights"])


def test_risk_contributions():
    cov = np.diag([0.01, 0.04])
    w = portfolio.optimize(cov, np.array([0.1, 0.2]), "parity")
    assert w == pytest.approx([2 / 3, 1 / 3], abs=0.001)
    nav, fees = portfolio.path(np.zeros((44, 2)), w, 0.001)
    assert nav[-1] == pytest.approx(0.999)
    assert fees == pytest.approx(0.1)


def test_duplicates():
    with pytest.raises(ValueError):
        portfolio.simulate(["X5", "X5"], [1, 1], "equal", 500, 10)


def test_local_documents():
    from openpyxl import Workbook
    from pptx import Presentation
    import pymupdf

    x = BytesIO()
    book = Workbook()
    book.active.append(["Выручка", 1234])
    book.save(x)
    assert "1234" in briefing.retrieve(x.getvalue(), "xlsx", "выручка")[0]["text"]
    f = BytesIO()
    with ZipFile(f, "w") as archive:
        archive.writestr(
            "word/document.xml", "<root><p><t>Чистая прибыль</t></p></root>"
        )
    assert (
        briefing.retrieve(f.getvalue(), "docx", "прибыль")[0]["location"] == "Абзац 1"
    )
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((20, 50), "revenue 1234")
        assert (
            briefing.retrieve(pdf.tobytes(), "pdf", "revenue")[0]["location"]
            == "Страница 1"
        )
    deck = Presentation(
        BytesIO(briefing.presentation(briefing.build(["X5", "YDEX"], "МСФО", 5)))
    )
    assert len(deck.slides) == 3
    assert any(shape.has_chart for shape in deck.slides[1].shapes)


def test_signals_respect_periods():
    rows = [
        dict(values={"debt": 130, "margin": 10}, year=2025),
        dict(values={"debt": 100, "margin": 15}, year=2024),
    ]
    assert len(intelligence.signals(rows)) == 2
    rows[1]["year"] = 2023
    assert not intelligence.signals(rows)


def test_graph_and_roles():
    links = intelligence.graph("YDEX")["edges"]
    assert len([r for r in links if r.get("share")]) == 8
    assert all(r["url"].endswith("#page=12") for r in links if r.get("share"))
    assert required("/api/studio/document/pdf") == "analyst"
    with pytest.raises(studio.HTTPException):
        studio.depth("../../private")


def test_news_and_sentiment(monkeypatch):
    monkeypatch.setattr(
        intelligence,
        "read",
        lambda k, d: (
            {
                "news": [
                    dict(
                        title="X5 рост прибыли",
                        date="Wed, 30 Dec 2026 10:00:00 +0300",
                        url="https://example.org",
                    )
                ]
                * 2
            }
            if k == "news"
            else {}
        ),
    )
    data = intelligence.news()
    assert len(data) == 1 and data[0]["tone"] == 1 and "X5" in data[0]["tickers"]
    assert intelligence.classify("Банкротство")[1] == -1


def test_research_plan_explicit():
    result = briefing.plan("Сравни X5 и Яндекс по МСФО за 3 года", "РСБУ", 5)
    assert result["years"] == 3 and result["standard"] == "МСФО"
    assert result["symbols"] == ["X5", "YDEX"]
