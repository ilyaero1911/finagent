"""Public GIR BO statements. Persist only business totals, in millions of RUB."""

import json
import re
import time
from pathlib import Path

import httpx

INNS = dict(
    X5="9722079341",
    YDEX="3900019850",
    MGNT="2309085638",
    AFLT="7712040126",
    MTSS="7740000076",
    MOEX="7702077840",
    PIKK="7713011336",
    LKOH="7708004767",
    ROSN="7706107510",
    CHMF="3528000597",
    NLMK="4823006703",
    SMLT="9731004688",
    PHOR="7736216869",
    TATN="1644003838",
    GAZP="7736050003",
)
BASE = "https://bo.nalog.gov.ru"
CODES = dict(
    revenue=2110,
    profit=2400,
    sales_profit=2200,
    assets=1600,
    equity=1300,
    ca=1200,
    cl=1500,
    cash=1250,
    short=1510,
    long=1410,
)


def parse(data, ticker, inn, oid):
    for year in data:
        for form in year.get("typeCorrections") or []:
            c = form.get("correction") or {}
            if (
                form.get("type") != 12
                or c.get("bfoOrganizationInfo", {}).get("inn") != inn
            ):
                continue
            b = c.get("balance") or {}
            f = c.get("financialResult") or {}
            if b.get("current1600") != b.get("current1700"):
                raise ValueError("Несходящийся баланс")
            values = {k: (b | f).get("current" + str(v)) for k, v in CODES.items()}
            if not values["assets"] or values["revenue"] is None:
                continue
            yield dict(
                ticker=ticker,
                year=int(year["period"]),
                inn=inn,
                name=c["bfoOrganizationInfo"]["fullName"],
                standard="РСБУ",
                currency="RUB",
                date=year.get("publishedCorrectionDate"),
                url=f"{BASE}/organizations-card/{oid}",
                values={k: v / 1000 for k, v in values.items() if v is not None},
            )


def fetch(t, inn):
    with httpx.Client(timeout=14, follow_redirects=True) as client:
        rows = (
            client.get(
                BASE + "/advanced-search/organizations/search", params={"query": inn}
            )
            .raise_for_status()
            .json()["content"]
        )
        oid = next(r["id"] for r in rows if re.sub("<[^>]+>", "", r["inn"]) == inn)
        time.sleep(0.5)
        return list(
            parse(
                client.get(f"{BASE}/nbo/organizations/{oid}/bfo/")
                .raise_for_status()
                .json(),
                t,
                inn,
                oid,
            )
        )


if __name__ == "__main__":
    path = Path("data/fns.json")
    old = json.loads(path.read_text()) if path.exists() else []
    for t, inn in INNS.items():
        try:
            rows = fetch(t, inn)
            print(t, len(rows), flush=True)
            if rows:
                old = [x for x in old if x["ticker"] != t] + rows
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(old, ensure_ascii=False, indent=2))
                tmp.replace(path)
        except Exception as e:
            print(t, type(e).__name__, flush=True)
        time.sleep(0.7)
