"""Cross-issuer research over versioned base statements and private rolling updates."""

import re
from datetime import datetime
from statistics import median

from . import forecast
from .filings import read
from .finance import derive, labels, moex_rows, risk
from .fns import INNS
from .quotes import MSK
from .sources import LIVE, RU

X5_DIVS = {
    "source": "https://www.x5.ru/ru/investors/dividends/",
    "items": [
        {"day": "2026-12-11", "rub": 204},
        {"day": "2026-07-07", "rub": 245},
        {"day": "2026-01-06", "rub": 368},
        {"day": "2025-07-09", "rub": 648},
    ],
}
YANDEX_DIVS = {
    "source": "https://ir.yandex.ru/dividends",
    "items": [
        {"period": "1П 2026", "rub": 110},
        {"period": "Итог 2025", "rub": 110},
        {"period": "1П 2025", "rub": 80},
        {"period": "Итог 2024", "rub": 80},
        {"period": "1П 2024", "rub": 80},
    ],
}


def directory():
    items = read("tqbr", {}).get("items", {})
    ids = read("cbr-issuers", {}).get("items", {})
    base = {t: dict(ticker=t, name=t) for t in RU}
    for r in moex_rows:
        base[r["ticker"]].update(name=r["name"])
    for t, item in items.items():
        if t in base:
            base[t].update(item)
    for t, item in base.items():
        legal = ids.get(t, {})
        if legal and legal.get("isin") == item.get("isin"):
            item.update(legal)
        if not item.get("inn") and t in INNS:
            item["inn"] = INNS[t]
    return base


def statements(ticker, inn=None):
    rows = {(r["standard"], r["year"]): r for r in moex_rows if r["ticker"] == ticker}
    if inn:
        for r in read("filing-" + inn, {}).get("rows", []):
            if r.get("inn") == inn and r.get("standard") == "РСБУ":
                rows["РСБУ", r["year"]] = {**r, "ticker": ticker}
    out = []
    for (std, y), row in sorted(rows.items(), reverse=True):
        prev = rows.get((std, y - 1), {}).get("values")
        out.append({**row, "values": derive(row["values"], prev)})
    return out


def series_path(t):
    current = LIVE / ("daily-" + t + ".json")
    return (
        current
        if current.is_file()
        else LIVE / "history" / risk["revision"] / (t + ".json")
    )


def catalogue():
    directory_rows = directory()
    result = []
    accounts = set()
    covered = set()
    for t, meta in sorted(directory_rows.items()):
        records = statements(t, meta.get("inn"))
        for r in records:
            identity = meta.get("inn") or t
            accounts.add((identity, r["year"], r["standard"]))
            covered.add(identity)
        result.append(
            dict(
                **meta,
                periods=len(records),
                daily=series_path(t).is_file(),
                dividends=(LIVE / ("dividends-" + t + ".json")).is_file()
                or t in ("X5", "YDEX"),
            )
        )
    return dict(
        items=result,
        periods=len(accounts),
        firms=len(covered),
        registry=read("cbr-issuers", {}).get("source"),
        asof=read("tqbr", {}).get("asof"),
    )


def money(n):
    return f"{n:,.1f}".replace(",", " ").replace(".", ",") + " млн ₽"


def movement(rows):
    if not rows:
        return []
    latest = rows[0]
    v = latest["values"]
    prior = next((x["values"] for x in rows if x["year"] == latest["year"] - 1), {})
    notes = []
    if all(d.get("revenue", 0) > 0 and "profit" in d for d in (v, prior)):
        delta = v["profit"] - prior["profit"]
        sales = (v["revenue"] - prior["revenue"]) * prior["profit"] / prior["revenue"]
        margin = delta - sales
        verb = "выросла" if delta > 0 else "снизилась" if delta < 0 else "не изменилась"
        notes.append(
            f"Чистая прибыль за {latest['year']} год {verb}. Изменение к предыдущему году составило {money(delta)}."
        )
        notes.append(
            f"При прежней марже изменение выручки дало бы {money(sales)}. Вклад изменения маржи при новой выручке составил {money(margin)}."
        )
        notes.append(
            "Это арифметическое разложение. Для вывода о причинах проверьте расходы, налоги и разовые операции в примечаниях."
        )
    if "net" in prior and "net" in v:
        notes.append(
            "Изменение чистого долга за год составило "
            + money(v["net"] - prior["net"])
            + ". Расчёт исключает аренду."
        )
    return notes


def flags(rows):
    if not rows:
        return []
    v = rows[0]["values"]
    alerts = []
    for field, test, caption in (
        ("profit", lambda x: x < 0, "Чистый убыток"),
        ("equity", lambda x: x < 0, "Отрицательный капитал"),
        (
            "liquidity",
            lambda x: x < 1,
            "Оборотных активов меньше, чем краткосрочных обязательств",
        ),
        ("growth", lambda x: x <= -15, "Снижение выручки не менее чем на 15%"),
    ):
        if field in v and test(v[field]):
            alerts.append(dict(text=caption, metric=field, value=v[field]))
    for k in ("revenue", "profit", "debt"):
        past = [r["values"][k] for r in rows[1:] if k in r["values"]]
        if len(past) < 3 or k not in v:
            continue
        middle = median(past)
        scale = median(abs(x - middle) for x in past)
        if scale > 0 and abs(v[k] - middle) > 4.5 * scale:
            alerts.append(
                dict(
                    text=labels[k] + " заметно отклоняется от медианы прошлых лет",
                    metric=k,
                    value=v[k],
                )
            )
    return alerts


def peers(ticker, item, row, directory_rows):
    if not item.get("sector") or not row:
        return None
    vals = {}
    for t, peer in directory_rows.items():
        if (
            peer.get("sector") != item["sector"]
            or t == ticker
            or not peer.get("inn")
            or peer["inn"] == item.get("inn")
        ):
            continue
        match = next(
            (
                r
                for r in statements(t, peer["inn"])
                if r["standard"] == row["standard"] and r["year"] == row["year"]
            ),
            None,
        )
        if match and "margin" in match["values"]:
            vals.setdefault(
                peer["inn"],
                dict(ticker=t, margin=match["values"]["margin"], url=match["url"]),
            )
    items = sorted(vals.values(), key=lambda x: -x["margin"])
    return dict(
        items=items,
        median=round(median(v["margin"] for v in items), 2)
        if len(items) >= 3
        else None,
    )


def research(ticker, standard=None, year=None):
    companies = directory()
    item = companies[ticker]
    records = statements(ticker, item.get("inn"))
    standards = sorted({r["standard"] for r in records})
    standard = standard or ("МСФО" if "МСФО" in standards else "РСБУ")
    years = sorted(
        [r["year"] for r in records if r["standard"] == standard], reverse=True
    )
    if year and year not in years:
        raise KeyError(year)
    selected = [
        r
        for r in records
        if r["standard"] == standard and (not year or r["year"] <= year)
    ]
    recent = selected[0] if selected else None
    path = series_path(ticker)
    market = {"available": False, "reason": "История торгов недоступна"}
    if path.exists():
        try:
            market = forecast.from_file(str(path), path.stat().st_mtime_ns)
            if market["available"]:
                age = (
                    datetime.now(MSK).date()
                    - datetime.fromisoformat(market["asof"]).date()
                ).days
                if not 0 <= age <= 7:
                    market = dict(
                        available=False,
                        reason="Нет свежей закрытой свечи. Последняя дата в архиве "
                        + market["asof"],
                    )
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            market = {"available": False, "reason": "Свечи не прошли проверку"}
    divs = read("dividends-" + ticker, {}) or {"X5": X5_DIVS, "YDEX": YANDEX_DIVS}.get(
        ticker, {}
    )
    return dict(
        company=item,
        standard=standard,
        standards=standards,
        years=years,
        rows=selected,
        analysis=movement(selected),
        signals=flags(selected),
        peers=peers(ticker, item, recent, companies),
        scenario=forecast.fundamentals(selected),
        market=market,
        dividends=divs,
        registry=read("cbr-issuers", {}).get("source"),
        checked=read("filing-" + item.get("inn", ""), {}).get("checked"),
    )


def scope(query, selected):
    from .finance import rows

    directory_rows = directory()
    tickers = (
        set(re.findall(r"\b[A-Z0-9]{1,12}\b", query.upper())) | {selected}
    ) & set(directory_rows)
    for word, t in (
        ("сбер", "SBER"),
        ("втб", "VTBR"),
        ("северстал", "CHMF"),
        ("роснефт", "ROSN"),
        ("озон", "OZON"),
    ):
        if word in query.lower() and t in directory_rows:
            tickers.add(t)
    records = {(r["ticker"], r["standard"], r["year"]): r for r in rows}
    for t in sorted(tickers)[:12]:
        for row in statements(t, directory_rows[t].get("inn")):
            # Feed raw lines to the same accounting rules as the frozen benchmark.
            values = {
                k: v
                for k, v in row["values"].items()
                if k not in ("debt", "net", "margin", "liquidity", "autonomy", "growth")
            }
            records[t, row["standard"], row["year"]] = {**row, "values": values}
    return list(records.values())


def explanation(result, question):
    if not result.get("verified"):
        return []
    groups = {(f["ticker"], f["standard"]) for f in result["facts"]}
    answer = []
    for t, s in sorted(groups)[:4]:
        facts = [f for f in result["facts"] if (f["ticker"], f["standard"]) == (t, s)]
        if not any(
            f["metric"] in ("profit", "revenue", "net", "margin") for f in facts
        ):
            continue
        if not re.search(
            "почему|обзор|анализ|повлия|измен|фактор|динамик|сравни",
            question,
            re.IGNORECASE,
        ):
            continue
        y = max(f["year"] for f in facts)
        from .finance import universe

        rows = sorted(universe.get(), key=lambda x: -x["year"])
        series = [
            r
            for r in rows
            if r["ticker"] == t and r["standard"] == s and r["year"] <= y
        ]
        notes = movement(series)
        if notes:
            answer.append(
                dict(
                    ticker=t,
                    standard=s,
                    year=y,
                    notes=notes,
                    sources=[{"year": r["year"], "url": r["url"]} for r in series[:2]],
                )
            )
    return answer
