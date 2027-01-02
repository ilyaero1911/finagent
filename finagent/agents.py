import functools
import re
import threading
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .finance import cite, intent, labels, numbers, universe, series, unit
from .search import CACHE, Search


class State(TypedDict, total=False):
    q: str
    ticker: str
    standard: str
    year: int
    moex_only: bool
    selection: list
    fields: list
    facts: list
    notes: list
    risks: list
    verified: bool
    answer: str
    trace: list


def plan(s):
    q = s["q"].lower()
    fields = intent(q)
    if "почему" in q and "прибыл" in q:
        fields = ["profit", "revenue", "margin", "operating", "sales_profit"]
    if re.search("сколько (заработал|получил)", q) and not re.search(
        "квартал|полугод|прогноз", q
    ):
        fields = ["profit"]
    if ("обзор" in q or "отчёт по" in q) and "найди в pdf" not in q:
        fields = ["revenue", "growth", "profit", "margin", "liquidity", "net"]
    if "выруч" in q and "чист" in q and "прибыл" in q and fields == ["profit"]:
        fields = ["revenue", "profit"]
    return dict(fields=fields)


def research(s):
    q = s["q"].lower()
    aliases = {
        "X5": "икс 5|х5",
        "YDEX": "яндекс|yandex",
        "MTSS": "мтс",
        "MSFT": "microsoft",
        "AAPL": "apple",
    }
    ru = {
        "MGNT": "магнит",
        "AFLT": "аэрофлот",
        "PIKK": r"\bпик(?:а|у|ом)?\b",
        "GAZP": "газпром",
        "SMLT": "самол[её]т",
        "LKOH": "лукойл",
        "TATN": "татнефт",
        "NLMK": "нлмк|новолипецк",
        "PHOR": "фосагро",
    }
    ru.update(
        {
            "SBER": "сбер",
            "ROSN": "роснефт",
            "CHMF": "северстал",
            "VTBR": "втб",
            "OZON": "озон",
        }
    )
    for r in universe.get():
        t = r["ticker"]
        aliases.setdefault(t, ru.get(t, r"\b" + re.escape(t.lower()) + r"\b"))
    names = [
        t for t, p in aliases.items() if re.search(r"\b" + t.lower() + r"\b|" + p, q)
    ]
    if (
        not names
        and re.search(r"сбер|роснефт|озон|tesla|amazon|nvidia|втб|татнефт|северстал", q)
    ) or any(
        t not in aliases and t not in ("US", "GAAP", "PDF", "RUB", "USD", "IFRS")
        for t in re.findall(r"\b[A-Z]{2,6}\b", s["q"])
    ):
        return dict(selection=[])
    if s.get("moex_only") and (set(names) & {"AAPL", "MSFT"} or "gaap" in q):
        return dict(selection=[])
    years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", q)] or [s["year"]]
    if len(years) == 2 and re.search(r"\d{4}\s*[-–—]\s*\d{4}", q):
        years = range(min(years), max(years) + 1)
    selected = []
    for t in names or [s["ticker"]]:
        default = (
            s["standard"]
            if t == s["ticker"]
            else next(r["standard"] for r in universe.get() if r["ticker"] == t)
        )
        standards = [
            k
            for k, p in [
                ("МСФО", "мсфо|ifrs"),
                ("РСБУ", "рсбу|фнс"),
                ("US GAAP", "gaap"),
            ]
            if re.search(p, q)
        ] or [default]
        for standard in standards:
            selected.extend(r for r in series(t, standard) if r["year"] in years)
    return dict(selection=selected)


@functools.lru_cache
def index():
    return Search(56)


lock = threading.Lock()


def document(s):
    notes = []
    if (
        (not s["fields"] or "почему" in s["q"].lower())
        and (CACHE / "index56.json").exists()
        and (
            "pdf" in s["q"].lower()
            or not re.search("прогноз|завтра|рекоменд|купить", s["q"].lower())
        )
    ):
        for r in s["selection"][:3]:
            if "income_page" not in r:
                continue
            doc = f"{r['ticker']}-{max(2024, max(x['year'] for x in universe.get() if x['url'] == r['url']))}"
            with lock:
                hits = (
                    index()
                    .rank(re.sub("найди в pdf", "", s["q"], flags=re.I), doc)
                    .get("rerank", [])
                )
            for h in hits[:3]:
                notes.append({**h, "url": r["url"] + "#page=" + str(h["page"])})
    from .generation import choose

    pick = choose(s["q"], notes)
    if pick is not None:
        notes[pick]["selected"] = True
    return dict(notes=notes)


def calculate(s):
    facts = []
    for r in s["selection"]:
        v = numbers(r)
        for k in s["fields"]:
            if k in v:
                facts.append(
                    dict(
                        ticker=r["ticker"],
                        year=r["year"],
                        standard=r["standard"],
                        metric=k,
                        value=v[k],
                        unit=unit(r, k),
                        sources=cite(r, k),
                    )
                )
    return dict(facts=facts)


def risk_review(s):
    warnings = []
    for r in s["selection"]:
        v = numbers(r)
        if v.get("liquidity", 1) < 1:
            warnings.append(
                f"{r['ticker']} {r['standard']} {r['year']} · Оборотные активы ниже краткосрочных обязательств. Учитывайте цикл оборота и отрасль."
            )
    if len({r["standard"] for r in s["selection"]}) > 1:
        warnings.append("Разные стандарты и периметры. Суммы не агрегируются.")
    if any(f["metric"] == "net" for f in s["facts"]):
        warnings.append("Чистый долг здесь исключает аренду и краткосрочные вложения.")
    return dict(risks=warnings)


def check(s):
    for f in s["facts"]:
        r = next(
            (
                x
                for x in universe.get()
                if all(x[k] == f[k] for k in ["ticker", "standard", "year"])
            ),
            None,
        )
        if (
            not r
            or not f["sources"]
            or f["sources"] != cite(r, f["metric"])
            or f["value"] != numbers(r).get(f["metric"])
            or f["unit"] != unit(r, f["metric"])
        ):
            return dict(verified=False)
    return dict(verified=bool(s["facts"]))


def report(s):
    if not s["verified"]:
        return dict(
            facts=[],
            answer="В выдаче фрагменты для ручной проверки. Подтверждённого числового ответа нет."
            if s["notes"]
            else "Нет подтверждённых данных. Проверьте эмитента, год, стандарт и показатель.",
        )
    lines = []
    for f in s["facts"]:
        lines.append(
            f"{f['ticker']} · {f['standard']} · {f['year']} — {labels[f['metric']]} {f['value']:,} {f['unit']}".replace(
                ",", " "
            )
        )
    return dict(answer="\n".join(lines))


def graph():
    g = StateGraph(State)
    last = START
    for fn in [plan, research, document, calculate, risk_review, check, report]:

        def run(s, fn=fn):
            return {**fn(s), "trace": s.get("trace", []) + [fn.__name__]}

        g.add_node(fn.__name__, run)
        g.add_edge(last, fn.__name__)
        last = fn.__name__
    g.add_edge(last, END)
    return g.compile()


pipeline = graph()


def ask(**kwargs):
    result = pipeline.invoke(kwargs)
    return {
        k: result[k] for k in ["answer", "facts", "notes", "risks", "verified", "trace"]
    }
