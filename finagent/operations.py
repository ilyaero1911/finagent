"""Non-sensitive operational signals, validation and reproducible model monitoring."""

import json
import math
import statistics
import uuid
from collections import Counter
from datetime import datetime, timezone

from . import forecast, quotes, research
from .filings import read
from .sources import LIVE, now, save


def audit(who, role, method, resource, status):
    # Store only fixed resource families, never questions, INNs or request bodies.
    if resource not in (
        "studio",
        "ask",
        "company",
        "monitor",
        "research",
        "live",
        "admin",
        "reports",
    ):
        return
    stamp = now()
    record = dict(
        at=stamp, actor=who, role=role, method=method, resource=resource, status=status
    )
    folder = LIVE / "audit" / stamp[:10]
    folder.mkdir(exist_ok=True, parents=True, mode=0o700)
    path = folder / (uuid.uuid4().hex + ".tmp")
    path.write_text(json.dumps(record))
    path.replace(path.with_suffix(".json"))


def recent():
    folder = LIVE / "audit"
    entries = []
    for day in sorted(folder.glob("????-??-??"), reverse=True)[:7]:
        for path in sorted(
            day.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )[:40]:
            try:
                entries.append(json.loads(path.read_bytes()))
            except (ValueError, OSError):
                pass
        if len(entries) >= 40:
            break
    return entries[:40]


def broker():
    clock = datetime.now(timezone.utc)
    active = quotes.broker_state(clock)[1]
    service = read("broker-service", {})
    ack = read("broker-subscriptions", {})
    requested = ack.get("requested", 0)
    count = len(ack.get("confirmed", [])) if active else 0
    code = service.get("state", "disabled")
    if active:
        code = "connected" if not requested or count == requested else "partial"
    elif code == "connected":
        code = "stale"
    return dict(
        active=active,
        state=code,
        changed=service.get("at"),
        confirmed=count,
        requested=requested,
        heartbeat=read("broker", {}).get("heartbeat"),
    )


def quality():
    from .intelligence import checkpoint

    warnings = checkpoint()
    listing = research.catalogue()
    alerts = []
    values = []
    stale = []
    invalid = []
    histories = bars = 0
    for item in listing["items"]:
        t = item["ticker"]
        path = research.series_path(t)
        if not path.exists():
            continue
        try:
            raw = json.loads(path.read_bytes())
            series = raw["bars"] if isinstance(raw, dict) else raw
            if (
                not series
                or any(x[0] >= y[0] for x, y in zip(series, series[1:]))
                or any(
                    not (
                        0 < r[3] <= min(r[1], r[2]) <= max(r[1], r[2]) <= r[4]
                        and math.isfinite(r[4])
                    )
                    for r in series
                )
            ):
                raise ValueError()
            last = datetime.fromisoformat(series[-1][0]).date()
            age = (datetime.now(quotes.MSK).date() - last).days
            if age < 0:
                raise ValueError()
            if age > 7:
                stale.append(t)
            histories += 1
            bars += len(series)
            model = forecast.from_file(str(path), path.stat().st_mtime_ns)
            if model["available"]:
                values.append(dict(ticker=t, **model))
            if model.get("drift_alarm"):
                alerts.append(t)
        except (ValueError, KeyError, TypeError, OSError, IndexError):
            invalid.append(t)
    files = Counter(
        read(p.stem, {}).get("status", "invalid") for p in LIVE.glob("filing-*.json")
    )
    result = dict(
        at=now(),
        version=forecast.MODEL,
        warnings=warnings,
        universe=len(listing["items"]),
        histories=histories,
        bars=bars,
        statements=listing["periods"],
        firms=listing["firms"],
        dividends=sum(1 for x in listing["items"] if x["dividends"]),
        stale=stale,
        invalid=invalid,
        filings=dict(files),
        drift=alerts,
        models=len(values),
        baseline=sum(x["method"] == "frequency" for x in values),
        better=sum(x["validation"]["better"] for x in values),
        brier=round(statistics.mean(x["validation"]["brier"] for x in values), 6)
        if values
        else None,
    )
    if values:
        save(
            "model-results", dict(at=result["at"], version=forecast.MODEL, items=values)
        )
    save("data-quality", result)
    key = "quality-" + result["at"][:10]
    save(key, result)
    return result


def overview():
    b = broker()
    q = read("data-quality", {})
    alerts = []
    if not b["active"]:
        alerts.append("Нет подтверждения связи с брокером")
    elif b["confirmed"] != b["requested"]:
        alerts.append("Часть подписок не подтверждена")
    if q.get("invalid"):
        alerts.append("Обнаружены некорректные свечи")
    if q.get("stale"):
        alerts.append("Для части инструментов последняя свеча старше недели")
    if q.get("drift"):
        alerts.append("Есть сдвиг распределения признаков модели")
    if q.get("filings", {}).get("network"):
        alerts.append("Есть ошибки доступа к ГИР БО")
    if (
        not q
        or (
            datetime.now(timezone.utc) - datetime.fromisoformat(q["at"])
        ).total_seconds()
        > 36 * 3600
    ):
        alerts.append("Нужна новая проверка качества данных")
    return dict(broker=b, quality=q, alerts=alerts, scan=read("filings-status", {}))


if __name__ == "__main__":
    print(quality())
