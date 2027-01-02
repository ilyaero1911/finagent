"""Private market screen and attributed issuer relationships."""

import json
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache
from urllib.parse import urlparse

import numpy as np

from . import research
from .finance import read as dataset
from .sentiment import key as digest

HOLDINGS = dataset("data/ownership.json")
from .filings import read
from .quotes import MSK
from .sources import now, save


def signals(rows):
    out = research.flags(rows)
    if len(rows) > 1 and rows[0]["year"] - rows[1]["year"] == 1:
        v, p = [r["values"] for r in rows[:2]]
        for k, change, msg in [
            ("debt", 0.3, "Долг вырос минимум на 30%"),
            ("margin", -5, "Маржа снизилась минимум на 5 п.п."),
            ("liquidity", -0.3, "Ликвидность снизилась минимум на 30%"),
        ]:
            if k not in v or k not in p or (k != "margin" and p[k] <= 0):
                continue
            delta = v[k] - p[k] if k == "margin" else v[k] / p[k] - 1
            if (change < 0 and delta <= change) or (change > 0 and delta >= change):
                out.append(dict(metric=k, value=v[k], text=msg, prior=p[k]))
    return out


@lru_cache(maxsize=600)
def technical(path, revision):
    data = json.loads(path.read_bytes())
    rows = data["bars"] if isinstance(data, dict) else data
    if len(rows) < 2:
        return {}
    c = np.array([r[2] for r in rows[-61:]])
    z = np.diff(c[-15:])
    total = np.abs(z).sum()
    return dict(
        day=rows[-1][0],
        price=c[-1].item(),
        change=float(100 * (c[-1] / c[-2] - 1)),
        monthly=float(100 * (c[-1] / c[-21] - 1)) if len(c) > 20 else None,
        sma20=float(c[-20:].mean()) if len(c) >= 20 else None,
        rsi=float(100 * z.clip(min=0).sum() / total)
        if len(z) == 14 and total
        else None,
        trend=c[-30:].tolist(),
    )


def scan():
    ml = read("panel", {})
    tft = read("tft", {})
    ml["tft"] = {k: v for k, v in tft.items() if k != "scores"}
    ml["annual"] = read("annual-models", {}).get("items", {})
    items = []
    today = datetime.now(MSK).date()
    for t, meta in sorted(research.directory().items()):
        path = research.series_path(t)
        try:
            q = technical(path, path.stat().st_mtime_ns)
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            q = {}
        stale = (
            not q
            or not 0 <= (today - datetime.fromisoformat(q["day"]).date()).days <= 7
        )
        score = ml.get("scores", {}).get(t)
        if stale or score and score["day"] != q["day"]:
            score = None
        records = research.statements(t, meta.get("inn"))
        groups = []
        for std in ("МСФО", "РСБУ"):
            rows = [r for r in records if r["standard"] == std]
            if not rows:
                continue
            r = rows[0]
            groups.append(
                dict(
                    year=r["year"],
                    standard=std,
                    url=r["url"],
                    values=r["values"],
                    alerts=signals(rows),
                    old=today.year - r["year"] > 2,
                )
            )
        band = tft.get("scores", {}).get(t)
        if stale or not band or band["day"] != q["day"] or tft["loss"] >= tft["base"]:
            band = None
        items.append(
            dict(**meta, quote=q, stale=stale, score=score, accounts=groups, tft=band)
        )
    return dict(
        at=now(), items=items, model={k: v for k, v in ml.items() if k != "scores"}
    )


def checkpoint():
    snap = scan()
    previous = read("warning-log", {})
    ids = {}
    for item in snap["items"]:
        t = item["ticker"]
        for group in item["accounts"]:
            for a in group["alerts"]:
                key = f"{t}/{group['year']}/{group['standard']}/{a['text']}"
                ids[key] = previous.get("open", {}).get(key, snap["at"])
    save("warning-log", dict(at=snap["at"], open=ids))
    save("warning-" + snap["at"][:10], dict(at=snap["at"], open=ids))
    return len(ids)


def classify(title):
    text = title.lower().replace("ё", "е")
    for topic, pattern in (
        ("Дивиденды", "дивиденд|реестр владельцев"),
        ("Ставки", "ключев|ставк|ruonia"),
        ("Риски", "дефолт|банкрот|санкци|отзыв лиценз"),
        ("Отчёты", "прибыл|выручк|отчет|убыт"),
        ("Сделки", "покупк|слияни|поглоще|приобрел"),
        ("Рынок", "торг|котиров|бирж"),
    ):
        if re.search(pattern, text):
            break
    else:
        topic = "Регулирование"
    pos = bool(
        re.search(
            "рост прибыл|увеличил.{0,12}выруч|рост выруч|выросл.{0,10}прибыл|повышение рейтинг",
            text,
        )
    )
    neg = bool(
        re.search(
            "убыт|дефолт|банкрот|падение|снижение прибыл|снижение рейтинг|приостанов",
            text,
        )
    )
    return topic, int(pos) - int(neg)


def news():
    from .portfolio import prices

    semantic = read("semantic-news", {}).get("items", {})
    aliases = {
        "т-технологии": "T",
        "тмк": "TRMK",
        "полюс": "PLZL",
        "втб": "VTBR",
        "алроса": "ALRS",
        "ozon": "OZON",
        "озон": "OZON",
        "фосагро": "PHOR",
        "мечел": "MTLR",
        "интер рао": "IRAO",
        "мтс": "MTSS",
        "яндекса": "YDEX",
        "сбербанка": "SBER",
        "газпрома": "GAZP",
        "сбербанк": "SBER",
        "яндекс": "YDEX",
        "газпром": "GAZP",
        "роснефть": "ROSN",
        "лукойл": "LKOH",
        "московская биржа": "MOEX",
        "аэрофлот": "AFLT",
        "норникель": "GMKN",
        "северсталь": "CHMF",
        "магнит": "MGNT",
        "татнефть": "TATN",
        "новатэк": "NVTK",
    }
    companies = research.directory()
    seen = set()
    out = []
    for r in read("headlines", {}).get("items", []) + read("news", {}).get("news", []):
        title = r.get("title") or ""
        url = r.get("url") or ""
        key = re.sub(r"\W", "", title.lower())
        if not key or key in seen or urlparse(url).scheme != "https":
            continue
        try:
            day = parsedate_to_datetime(r["date"]).astimezone(MSK).date().isoformat()
        except (TypeError, ValueError, KeyError):
            continue
        seen.add(key)
        tags = set(re.findall(r"\b[A-Z][A-Z0-9]{1,9}\b", title)) & companies.keys()
        tags.update(
            t
            for name, t in aliases.items()
            if re.search(r"\b" + name + r"\b", title.lower()) and t in companies
        )
        topic, tone = classify(title)
        reaction = {}
        for t in tags:
            try:
                p = prices(t)
            except ValueError:
                continue
            before = sorted(k for k in p if k < day)
            after = sorted(k for k in p if k > day)
            if (
                before
                and after
                and (
                    datetime.fromisoformat(after[0])
                    - datetime.fromisoformat(before[-1])
                ).days
                <= 10
            ):
                reaction[t] = round(100 * (p[after[0]] / p[before[-1]] - 1), 2)
        out.append(
            dict(
                title=title,
                url=url,
                day=day,
                source=urlparse(url).hostname,
                nlp=semantic.get(digest(title)),
                topic=topic,
                tone=tone,
                tickers=sorted(tags),
                reaction=reaction,
            )
        )
    return sorted(out, key=lambda a: a["day"], reverse=True)[:350]


def headlines():
    import requests
    from defusedxml.ElementTree import fromstring

    items = []
    for url, domain in [
        ("https://www.cbr.ru/rss/RssNews", "cbr.ru"),
        ("https://www.finam.ru/analysis/nslent/rsspoint/", "finam.ru"),
        ("https://www.interfax.ru/rss.asp", "interfax.ru"),
    ]:
        try:
            resp = requests.get(url, timeout=10)
            resp.raise_for_status()
            for item in fromstring(resp.content).findall(".//item")[:100]:
                link = item.findtext("link") or ""
                host = urlparse(link).hostname or ""
                if host == domain or host.endswith("." + domain):
                    items.append(
                        dict(
                            title=item.findtext("title"),
                            date=item.findtext("pubDate"),
                            url=re.sub("^http:", "https:", link),
                        )
                    )
        except Exception:
            continue
    existing = read("headlines", {}).get("items", [])
    combined = {x["url"]: x for x in reversed((items + existing)[:1000])}
    save(
        "headlines", dict(at=now(), items=list(reversed(list(combined.values())))[:500])
    )
    return len(items)


def graph(t):
    companies = research.directory()
    item = companies[t]
    inn = item.get("inn")
    edges = []
    for s, record in companies.items():
        if inn and s != t and record.get("inn") == inn:
            edges.append(
                dict(
                    label=s,
                    kind="Тот же ИНН",
                    url=read("cbr-issuers", {}).get("source"),
                    ticker=s,
                )
            )
    if item.get("sector"):
        edges.extend(
            dict(label=s, kind="Одна отрасль", ticker=s)
            for s, x in companies.items()
            if s != t
            and x.get("sector") == item["sector"]
            and (not inn or x.get("inn") != inn)
        )
    for page, subs in {
        "X5": [
            (
                13,
                [
                    "ООО Агроторг",
                    "АО Торговый дом ПЕРЕКРЕСТОК",
                    "ООО Агроаспект",
                    "ООО КОПЕЙКА-МОСКВА",
                    "АО Продторг",
                    "ООО МАЯК",
                    "ООО СМАРТ",
                    "АО АРВИАЙ (РАШЕН ВЕНЧУР ИНВЕСТМЕНТС)",
                    "ООО Агро-Авто",
                    "ООО ИКС 5 ДИДЖИТАЛ",
                    "ООО ИТ ИКС 5 Технологии",
                    "АО ИКС 5 Недвижимость",
                    "ООО Красноборское",
                    "ООО ПЕРЕКРЕСТОК-2000",
                    "ООО Бета Эстейт",
                    "ООО ИКС 5 ФИНАНС",
                ],
            )
        ],
        "YDEX": [
            (
                12,
                [
                    "ООО ЯНДЕКС",
                    "ООО Яндекс.Такси",
                    "ООО Яндекс Плюс",
                    "ООО ИТ-ИНФРА",
                    "ООО Яндекс.Еда",
                    "ООО Яндекс.Лавка",
                    "АО Яндекс Банк",
                    "ООО Яндекс Маркет",
                ],
            )
        ],
    }.get(t, []):
        source = next(
            r["url"]
            for r in research.moex_rows
            if r["ticker"] == t and r["standard"] == "МСФО" and r["year"] == 2025
        )
        for label in subs:
            edges.insert(
                0,
                dict(
                    label=label,
                    kind="Дочерняя компания",
                    share=100,
                    asof="2025-12-31",
                    url=source + f"#page={page}",
                ),
            )
    return dict(ticker=t, inn=inn, sector=item.get("sector"), edges=edges)
