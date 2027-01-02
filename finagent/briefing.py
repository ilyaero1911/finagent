"""Source-bound research packets and local slide generation."""

import re
import zipfile
from io import BytesIO
from pathlib import Path

from . import research
from .intelligence import signals


def build(symbols, standard, years):
    companies = research.directory()
    result = []
    missing = []
    for t in dict.fromkeys(symbols):
        if t not in companies:
            raise ValueError("Неизвестная бумага")
        rows = [
            r
            for r in research.statements(t, companies[t].get("inn"))
            if r["standard"] == standard
        ]
        if not rows:
            missing.append(t)
            continue
        rows = [r for r in rows if r["year"] > rows[0]["year"] - years]
        result.append(
            dict(
                ticker=t,
                name=companies[t]["name"],
                rows=rows,
                notes=research.movement(rows),
                alerts=signals(rows),
            )
        )
    return dict(items=result, missing=missing, standard=standard, years=years)


def presentation(report):
    from pptx import Presentation
    from pptx.chart.data import ChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt

    deck = Presentation()
    deck.slide_width = Inches(13.333)
    deck.slide_height = Inches(7.5)

    def slide(title, tag):
        nonlocal page
        page = deck.slides.add_slide(deck.slide_layouts[6])
        box(0, 0, 13.333, 7.5, "F6F7FC")
        box(0, 0, 0.14, 7.5, "6946ED")
        text(0.56, 0.28, 12, 0.45, "FINAGENT     /     " + tag, 13, "6845DF", True)
        text(0.56, 0.85, 12, 0.8, title, 30, "20223B", True)
        text(
            0.56,
            7,
            12,
            0.3,
            "MOEX    /    "
            + report["standard"]
            + "    /    млн ₽                                         "
            + str(len(deck.slides)).zfill(2),
            11,
        )

    def box(x, y, w, h, color):
        s = page.shapes.add_shape(MSO_SHAPE.RECTANGLE, *map(Inches, (x, y, w, h)))
        s.fill.solid()
        s.fill.fore_color.rgb = RGBColor.from_string(color)
        s.line.fill.background()

    def text(x, y, w, h, s, size, color="505571", bold=False, url=None):
        f = page.shapes.add_textbox(*map(Inches, (x, y, w, h))).text_frame
        f.word_wrap = True
        r = f.paragraphs[0].add_run()
        r.text = str(s)
        r.font.name = "Arial"
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = RGBColor.from_string(color)
        if url:
            r.hyperlink.address = url

    page = None

    def fmt(x):
        return "—" if x is None else f"{x:,.1f}".replace(",", " ")

    slide("Финансовый профиль эмитентов", "ИССЛЕДОВАНИЕ")
    for j, row in enumerate(
        [["Бумага", "Год", "Выручка", "Прибыль", "Долг", "Сигналы"]]
        + [
            [
                a["ticker"],
                a["rows"][0]["year"],
                *[
                    fmt(a["rows"][0]["values"].get(k))
                    for k in ("revenue", "profit", "debt")
                ],
                len(a["alerts"]),
            ]
            for a in report["items"]
        ]
    ):
        y = 1.85 + j * 0.58
        box(0.62, y, 12, 0.54, "E9E5FE" if not j else "FFFFFF")
        for i, value in enumerate(row):
            text(
                [0.7, 2.4, 3.8, 6.1, 8.4, 10.8][i],
                y + 0.04,
                2.3,
                0.44,
                value,
                14,
                "292C47",
                i == 0 or j == 0,
            )
    text(
        0.62,
        6.25,
        12,
        0.62,
        "Нет форм за выбранный стандарт — " + ", ".join(report["missing"])
        if report["missing"]
        else "Последняя доступная форма каждого эмитента. Годы могут различаться.",
        14,
    )
    for a in report["items"]:
        rows = a["rows"]
        slide(
            a["ticker"] + "   ·   " + a["name"][:42],
            "ДИНАМИКА   /   " + str(rows[0]["year"]),
        )
        chart = ChartData()
        chart.categories = [str(r["year"]) for r in reversed(rows)]
        chart.add_series(
            "Чистая прибыль", [r["values"].get("profit") for r in reversed(rows)]
        )
        graph = page.shapes.add_chart(
            XL_CHART_TYPE.COLUMN_CLUSTERED,
            Inches(0.65),
            Inches(2),
            Inches(5.85),
            Inches(3.8),
            chart,
        ).chart
        graph.has_title = True
        graph.chart_title.text_frame.text = "Чистая прибыль"
        graph.font.size = Pt(12)
        graph.series[0].format.fill.solid()
        graph.series[0].format.fill.fore_color.rgb = RGBColor.from_string("7758EC")
        text(
            6.7,
            1.9,
            5.9,
            2.6,
            " ".join(a["notes"][:2]) or "Нет сопоставимых данных за соседние годы.",
            15,
        )
        text(
            6.7,
            4.4,
            5.9,
            1.65,
            "\n".join(x["text"] for x in a["alerts"][:3])
            or "Правила не выявили сигналов. Полнота данных ограничена.",
            14,
            "84425C",
        )
        for i, r in enumerate(rows):
            text(
                0.7 + i * 2.35,
                6.22,
                2.3,
                0.6,
                "Источник " + str(r["year"]),
                13,
                url=r["url"],
            )
    output = BytesIO()
    deck.save(output)
    return output.getvalue()


def passages(raw, ext):
    if ext == "pdf":
        import pymupdf

        path = Path(".cache/tessdata")
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            for i in range(min(60, len(doc))):
                p = doc[i]
                txt = p.get_text()
                if (
                    len(txt.strip()) < 20
                    and i < 6
                    and path.joinpath("rus.traineddata").exists()
                    and p.rect.get_area() < 1200000
                ):
                    txt += " " + p.get_text(
                        textpage=p.get_textpage_ocr(
                            language="rus", tessdata=str(path), dpi=140, full=True
                        )
                    )
                for start in range(0, min(25000, len(txt)), 520):
                    yield f"Страница {i + 1}", txt[start : start + 640]
        return
    with zipfile.ZipFile(BytesIO(raw)) as z:
        if (
            len(z.infolist()) > 1000
            or sum(i.file_size for i in z.infolist()) > 32_000_000
        ):
            raise ValueError()
        if ext == "docx":
            from defusedxml.ElementTree import fromstring

            root = fromstring(z.read("word/document.xml"))
            for i, p in enumerate(root.findall(".//{*}p")[:5000]):
                yield (
                    f"Абзац {i + 1}",
                    " ".join(e.text or "" for e in p.findall(".//{*}t"))[:1200],
                )
            return
    if ext != "xlsx":
        raise ValueError()
    import openpyxl

    book = openpyxl.load_workbook(
        BytesIO(raw), read_only=True, data_only=True, keep_links=False
    )
    try:
        for ws in book.worksheets[:6]:
            for i, row in enumerate(
                ws.iter_rows(
                    max_row=min(ws.max_row or 1500, 1500), max_col=24, values_only=True
                )
            ):
                yield (
                    f"{ws.title} · строка {i + 1}",
                    " | ".join(str(x)[:60] for x in row if x is not None),
                )
    finally:
        book.close()


def retrieve(raw, ext, query):
    words = {w[:6] for w in re.findall(r"\w{3,}", query.lower())}
    snippets = []
    for loc, txt in passages(raw, ext):
        txt = " ".join(txt.split())
        hits = sum(w in txt.lower() for w in words)
        if hits:
            snippets.append(dict(location=loc, text=txt, matched=hits))
    return sorted(snippets, key=lambda x: -x["matched"])[:6]


def plan(question, standard, years):
    """Select explicit tickers or find the largest available revenue in one sector."""
    text = question.lower()
    if "мсфо" in text:
        standard = "МСФО"
    if "рсбу" in text:
        standard = "РСБУ"
    period = re.search(r"([1-5])\s*(?:год|лет)", text)
    if period:
        years = int(period[1])
    companies = research.directory()
    explicit = list(
        dict.fromkeys(
            t
            for t in re.findall(r"\b[A-Z][A-Z0-9]{0,11}\b", question.upper())
            if t in companies
        )
    )
    aliases = {
        "яндекс": "YDEX",
        "газпром": "GAZP",
        "лукойл": "LKOH",
        "татнефт": "TATN",
        "магнит": "MGNT",
        "аэрофлот": "AFLT",
        "сбербанк": "SBER",
        "роснефть": "ROSN",
        "икс 5": "X5",
        "северсталь": "CHMF",
    }
    for word, t in aliases.items():
        if word in text and t not in explicit and t in companies:
            explicit.append(t)
    if len(explicit) > 6:
        raise ValueError("Можно выбрать до шести бумаг")
    if explicit:
        return dict(
            symbols=explicit,
            standard=standard,
            years=years,
            note="Выбор по упоминанию эмитентов",
        )
    sectors = {
        "нефт": "Нефть и газ",
        "энергет": "Энергетика",
        "потребительск": "Потребительский сектор",
        "телеком": "Телеком",
        "недвижим": "Недвижимость",
        "финансового сектор": "Финансы",
        "металлург": "Добыча и переработка",
    }
    sector = next((v for k, v in sectors.items() if k in text), None)
    if not sector:
        raise ValueError("Укажите тикеры или отрасль")
    candidates = {}
    for t, item in sorted(companies.items()):
        if item.get("sector") != sector:
            continue
        for row in research.statements(t, item.get("inn")):
            if row["standard"] == standard and row["values"].get("revenue") is not None:
                candidates.setdefault(row["year"], {}).setdefault(
                    item.get("inn") or t, (row["values"]["revenue"], t)
                )
    if not candidates:
        raise ValueError("Нет форм по указанной отрасли и стандарту")
    end = max(candidates)
    n = re.search(r"\b([1-6])\s+(?:круп|компан|эмитент)", text)
    limit = int(n[1]) if n else 5
    chosen = sorted(candidates[end].values(), reverse=True)[:limit]
    return dict(
        symbols=[t for _, t in chosen],
        standard=standard,
        years=years,
        note=f"{sector} · отбор по выручке за {end} г. среди доступных форм. Найдено {len(chosen)} из запрошенных {limit}.",
    )
