"""Company-only diligence. Counts refer to provider records, not findings of guilt."""

import os
from datetime import datetime
from pathlib import Path

import requests

from . import filings, research
from .registry import valid_inn
from .sources import now

PROVIDER = "https://api.ofdata.ru/v2/"
SERVICES = {"cases": "legal-cases", "enforcements": "enforcements"}


def legal(inn):
    result = {k: None for k in SERVICES}
    # The mounted secret is optional. No requests to a metered provider without it.
    keyfile = Path(os.environ.get("OFDATA_KEY_FILE", "/run/secrets/ofdata"))
    if not keyfile.is_file():
        return dict(**result, status="unconfigured")
    with requests.Session() as client:
        client.trust_env = False
        for key, route in SERVICES.items():
            try:
                params = {
                    "key": keyfile.read_text().strip(),
                    "inn": inn,
                    "limit": 1,
                    "page": 1,
                }
                if not params["key"]:
                    continue
                reply = client.get(
                    PROVIDER + route,
                    params=params,
                    timeout=(3, 6),
                    allow_redirects=False,
                )
                if reply.status_code != 200:
                    continue
                payload = reply.json()
                if (
                    payload["company"]["ИНН"] != inn
                    or payload["meta"]["status"] != "ok"
                ):
                    continue
                data = payload["data"]
                # One record per page, including for the method without a total field.
                count = data.get("ЗапВсего", data.get("СтрВсего"))
                if (
                    type(count) is int
                    and count >= 0
                    and isinstance(data.get("Записи"), list)
                ):
                    if count > 0 and not data["Записи"]:
                        continue
                    result[key] = count
            except (
                requests.RequestException,
                ValueError,
                TypeError,
                KeyError,
                OSError,
            ):
                continue
    return dict(
        **result, at=now(), status="ok" if None not in result.values() else "incomplete"
    )


def check(inn, online=False):
    if not valid_inn(inn):
        raise ValueError()
    matches = [r for r in research.directory().values() if r.get("inn") == inn]
    ticker = matches[0]["ticker"] if matches else None
    status = filings.read("filing-" + inn, {})
    provider = filings.read(
        "legal-" + inn, {"status": "unchecked", "cases": None, "enforcements": None}
    )
    if online:
        status = filings.refresh(ticker or "PRIVATE", inn)
        provider = legal(inn)
        if provider["status"] == "ok":
            filings.save("legal-" + inn, provider)
    if ticker:
        series = [
            r for r in research.statements(ticker, inn) if r["standard"] == "РСБУ"
        ]
    else:
        series = []
        raw = status.get("rows", [])
        for row in raw:
            prior = next((x for x in raw if x["year"] == row["year"] - 1), None)
            series.append(
                {
                    **row,
                    "values": research.derive(row["values"], prior and prior["values"]),
                }
            )
    name = (
        series[0]["name"]
        if series
        else next((r.get("legal") or r["name"] for r in matches), None)
    )
    flags = research.flags(series)
    stale = bool(series and datetime.now().year - series[0]["year"] > 2)
    return dict(
        inn=inn,
        name=name,
        tickers=[r["ticker"] for r in matches],
        series=series,
        fiscal_status=status.get("status", "snapshot" if series else "unknown"),
        checked=status.get("checked"),
        verified=status.get("verified"),
        legal=provider,
        flags=flags,
        stale=stale,
        notes=research.movement(series),
        outcome="insufficient"
        if stale or not series
        else "review"
        if flags or provider.get("enforcements")
        else "partial"
        if provider["status"] != "ok"
        else "screened",
    )
