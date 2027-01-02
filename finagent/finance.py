from contextvars import ContextVar
import json
import re
from pathlib import Path

from .fns import CODES


def read(p):
    return json.loads(Path(p).read_text())


rows = read("data/groups.json") + read("data/fns.json")
# Keep the original offline benchmark corpus intact.
moex_rows = [
    r for r in rows if r["currency"] == "RUB" and r["standard"] in ("РСБУ", "МСФО")
]
risk = read("reports/risk.json")
market = {r["ticker"]: r for r in risk["scores"]}
labels = dict(
    revenue="Выручка",
    profit="Чистая прибыль",
    operating="Операционная прибыль",
    sales_profit="Прибыль от продаж",
    assets="Активы",
    equity="Капитал",
    ca="Оборотные активы",
    cl="Краткосрочные обязательства",
    cash="Денежные средства",
    short="Краткосрочный долг",
    long="Долгосрочный долг",
    margin="Чистая маржа",
    liquidity="Текущая ликвидность",
    debt="Займы и кредиты",
    net="Чистый долг",
    autonomy="Доля капитала",
    growth="Рост выручки",
)
dependencies = dict(
    margin=["profit", "revenue"],
    liquidity=["ca", "cl"],
    debt=["short", "long"],
    net=["short", "long", "cash"],
    autonomy=["equity", "assets"],
    growth=["revenue"],
)


def derive(v, prev=None):
    d = v.copy()
    for key, (a, b) in [
        ("margin", ("profit", "revenue")),
        ("liquidity", ("ca", "cl")),
        ("autonomy", ("equity", "assets")),
    ]:
        if a in v and v.get(b):
            d[key] = v[a] / v[b] * (1 if key == "liquidity" else 100)
    if "short" in v and "long" in v:
        d["debt"] = v["short"] + v["long"]
        if "cash" in v:
            d["net"] = d["debt"] - v["cash"]
    if prev and prev.get("revenue", 0) > 0:
        d["growth"] = (v["revenue"] / prev["revenue"] - 1) * 100
    return {k: round(x, 3) for k, x in d.items()}


universe = ContextVar("current_issuer_records", default=rows)


def series(t, s):
    return sorted(
        [r for r in universe.get() if r["ticker"] == t and r["standard"] == s],
        key=lambda x: x["year"],
    )


def prior(r):
    return next(
        (x for x in series(r["ticker"], r["standard"]) if x["year"] == r["year"] - 1),
        None,
    )


def numbers(r):
    p = prior(r)
    return derive(r["values"], p and p["values"])


def unit(r, k):
    return (
        "%"
        if k in ["margin", "autonomy", "growth"]
        else "×"
        if k == "liquidity"
        else "млн " + r["currency"]
    )


def cite(r, k):
    keys = dependencies.get(k, [k])
    items = []
    for a in keys:
        if a not in r["values"]:
            continue
        page = r.get(
            "income_page" if a in ["profit", "revenue", "operating"] else "balance_page"
        )
        items.append(
            dict(
                field=labels[a],
                value=r["values"][a],
                location=f"PDF · с. {page}" if page else f"ФНС · {CODES[a]}",
                url=r["url"] + (f"#page={page}" if page else ""),
                year=r["year"],
            )
        )
    if k == "growth" and prior(r):
        items += cite(prior(r), "revenue")
    return items


def summary(r):
    v = numbers(r)
    return {**r, "values": v, "evidence": {k: cite(r, k) for k in v}}


patterns = [
    ("growth", "рост.*выруч|динамик.*выруч|revenue growth"),
    ("margin", "марж|рентабельност|margin"),
    ("liquidity", "ликвид|current ratio"),
    ("autonomy", "дол[яию] капитал|автоном"),
    ("net", "чист.*долг|net debt"),
    ("debt", "долг|за[её]м|заимствован|кредит|debt"),
    ("cash", "денежн|cash"),
    ("operating", "операционн.*прибыл|operating income"),
    ("sales_profit", "прибыл.*продаж"),
    ("profit", "прибыл|profit|net income"),
    ("revenue", "выруч|оборот бизнес|оборот\\b|продаж|revenue|sales"),
    ("equity", "капитал|equity"),
    ("ca", "оборотные актив"),
    ("assets", "актив|assets"),
]


def intent(q):
    if re.search(
        "найди в pdf|дивиденд|прогноз|завтра|рекоменд|купить|акцию|акции|ebitda|квартал|полугод|валов|на акци",
        q.lower(),
    ):
        return []
    return [k for k, p in patterns if re.search(p, q.lower())][:1]
