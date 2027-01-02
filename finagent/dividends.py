"""Private record-date history. Projections are deliberately excluded."""

import html
import re
import subprocess
import time
from datetime import datetime

from .filings import read
from .quotes import MSK
from .sources import now, save

BASE = "https://www.dohod.ru/ik/analytics/dividend/"


def extract(text, ticker, today):
    url = BASE + ticker.lower()
    if not re.fullmatch("[A-Z0-9]{1,12}", ticker) or f'href="{url}"' not in text:
        raise ValueError()
    records = []
    for table in re.findall(r"<table\b.*?</table>", text, re.IGNORECASE | re.DOTALL):
        if "Дата закрытия реестра" not in table:
            continue
        for line in re.findall(
            r"<tr[^>]*>(.*?)</tr>", table, re.DOTALL | re.IGNORECASE
        ):
            cells = [
                " ".join(html.unescape(re.sub("<[^>]+>", "", x)).split())
                for x in re.findall(
                    r"<td[^>]*>(.*?)</td>", line, re.DOTALL | re.IGNORECASE
                )
            ]
            if len(cells) != 4 or "прогноз" in " ".join(cells).lower():
                continue
            try:
                day = datetime.strptime(cells[1], "%d.%m.%Y").date()
                amount = float(cells[3].replace(",", ".").replace(" ", ""))
            except ValueError:
                continue
            if (today - day).days in range(3654) and 0 < amount < 1e8:
                records.append(dict(day=day.isoformat(), rub=amount))
    if not records:
        raise ValueError()
    return dict(
        ticker=ticker,
        at=now(),
        source=url,
        items=sorted(records, key=lambda x: x["day"], reverse=True),
    )


def collect(limit=15):
    run = read("dividend-scan", {}).get("checks", {})
    tickers = read("tqbr", {}).get("items", {})
    done = 0
    for t in sorted(
        tickers, key=lambda t: (run.get(t, ""), t not in ("X5", "YDEX", "SBER"), t)
    )[:limit]:
        if not re.fullmatch("[A-Z0-9]{1,12}", t):
            continue
        try:
            txt = subprocess.check_output(
                [
                    "curl",
                    "-q",
                    "-fsS",
                    "--max-time",
                    "8",
                    "--max-filesize",
                    "1500000",
                    BASE + t.lower(),
                ],
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
            save("dividends-" + t, extract(txt.decode(), t, datetime.now(MSK).date()))
            done += 1
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
        run[t] = now()
        save("dividend-scan", dict(checks=run))
        time.sleep(1.25)
    return dict(loaded=done)


if __name__ == "__main__":
    print(collect(500))
