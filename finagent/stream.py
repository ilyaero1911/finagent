"""Interactive read-only market session. Credentials live only in this process."""

import asyncio
import getpass
import json
import math
import sys
import time
import uuid
from datetime import datetime, timezone

import requests

from .quotes import MSK
from .sources import RU, now, save

BCS = "wss://ws.broker.ru/trade-api-market-data-connector/api/v1/market-data/ws"
ALOR = "wss://api.alor.ru/ws"
TOKEN = "https://be.broker.ru/trade-api-keycloak/realms/tradeapi/protocol/openid-connect/token"


def exchange(secret):
    with requests.Session() as s:
        s.trust_env = False
        r = s.post(
            TOKEN,
            data={
                "grant_type": "refresh_token",
                "client_id": "trade-api-read",
                "refresh_token": secret,
            },
            allow_redirects=False,
            timeout=12,
        )
        if r.status_code != 200:
            raise PermissionError()
        result = r.json()
        return (
            result["access_token"],
            result.get("refresh_token") or secret,
            int(result["expires_in"]),
        )


def subscriptions(provider, token):
    if provider == "bcs":
        return [
            (
                None,
                dict(
                    subscribeType=0,
                    dataType=3,
                    instruments=[dict(ticker=k, classCode="TQBR") for k in sorted(RU)],
                ),
            )
        ]
    return [
        (
            t,
            dict(
                opcode="QuotesSubscribe",
                exchange="MOEX",
                code=t,
                instrumentGroup="TQBR",
                frequency=25,
                format="Simple",
                guid=str(uuid.uuid4()),
                token=token,
            ),
        )
        for t in sorted(RU)
    ]


def decode(provider, msg, ids, clock):
    try:
        if provider == "bcs":
            t = msg["ticker"]
            if (
                msg["responseType"] != "Quotes"
                or msg["classCode"] != "TQBR"
                or msg.get("currency") != "RUB"
                or msg.get("securityTradingStatus") != 17
            ):
                return
            stamp = datetime.fromisoformat(msg["dateTime"])
            price = msg["last"]
            field = "quote"
        else:
            data = msg["data"]
            t = data["symbol"]
            if ids.get(msg["guid"]) != t or data["exchange"] != "MOEX":
                return
            price = data["last_price"]
            stamp = datetime.fromtimestamp(data["last_price_timestamp"], timezone.utc)
            field = "trade"
        if (
            t not in RU
            or type(price) not in (float, int)
            or not math.isfinite(price)
            or price <= 0
        ):
            return
        age = (clock - stamp).total_seconds()
        if not 0 <= age <= 10:
            return
        return dict(
            ticker=t,
            last=price,
            source="БКС" if provider == "bcs" else "Алор",
            asof=stamp.astimezone(MSK).isoformat(timespec="milliseconds"),
            received=clock.isoformat(timespec="milliseconds"),
            lag_ms=round(age * 1000),
            time_kind=field,
            mode="stream",
        )
    except (ValueError, TypeError, KeyError, OverflowError, OSError):
        return


def publish(rows):
    save("broker", dict(heartbeat=now(), items=rows))


async def consume(ws, provider, token, write=publish):
    ids = {}
    for ticker, sub in subscriptions(provider, token):
        if ticker:
            ids[sub["guid"]] = ticker
        await ws.send(json.dumps(sub))
        if ticker:
            await asyncio.sleep(0.05)
    rows = {}
    sent = 0
    first = True
    while True:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=1)
        except asyncio.TimeoutError:
            raw = None
        if raw:
            msg = json.loads(raw)
            if msg.get("httpCode") in (401, 403):
                raise PermissionError()
            row = decode(provider, msg, ids, datetime.now(timezone.utc))
            if row and row["asof"] >= rows.get(row["ticker"], {}).get("asof", ""):
                rows[row["ticker"]] = row
                if first:
                    print(
                        "Получена первая свежая котировка",
                        row["ticker"],
                        row["asof"],
                        flush=True,
                    )
                    first = False
        if time.monotonic() - sent >= 0.1:
            write(rows.copy())
            sent = time.monotonic()


async def run(provider, secret):
    from websockets.asyncio.client import connect
    from websockets.exceptions import ConnectionClosed, InvalidStatus

    class Direct(connect):
        def process_redirect(self, exc):
            return exc

    access = secret
    expiry = float("inf") if provider == "alor" else 0
    for attempt in range(6):
        try:
            if time.monotonic() >= expiry:
                access, secret, lifetime = await asyncio.to_thread(exchange, secret)
                expiry = time.monotonic() + max(30, lifetime - 120)
            headers = {"Authorization": "Bearer " + access} if provider == "bcs" else {}
            async with Direct(
                BCS if provider == "bcs" else ALOR,
                additional_headers=headers,
                proxy=None,
                open_timeout=12,
                close_timeout=2,
                ping_interval=10,
                ping_timeout=8,
            ) as ws:
                print(
                    "WebSocket открыт. Ожидание свежих данных. Остановка — Ctrl+C.",
                    flush=True,
                )
                await asyncio.wait_for(
                    consume(ws, provider, access),
                    timeout=None if provider == "alor" else expiry - time.monotonic(),
                )
        except PermissionError:
            raise
        except InvalidStatus as e:
            if e.response.status_code in (401, 403):
                raise PermissionError() from None
        except (ConnectionClosed, TimeoutError, OSError, requests.RequestException):
            pass
        finally:
            publish({})
        print("Соединение прервано. Повторное подключение.", flush=True)
        await asyncio.sleep(min(2**attempt, 30))
    raise RuntimeError()


if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("Запускать интерактивно из терминала")
    choice = input(
        "1 — БКС (refresh-токен только для чтения), 2 — Алор (краткосрочный access-токен). Выбор: "
    ).strip()
    if choice not in ("1", "2"):
        sys.exit("Отменено")
    token = getpass.getpass("Токен выбранного брокера (скрытый ввод): ").strip()
    if not token or not token.isascii() or any(c.isspace() for c in token):
        sys.exit("Отменено")
    try:
        asyncio.run(run("bcs" if choice == "1" else "alor", token))
    except KeyboardInterrupt:
        pass
    except PermissionError:
        sys.exit(
            "Брокер отказал в доступе. Проверьте тип токена, срок и права на данные."
        )
    except Exception as e:
        sys.exit("Нет подключения: " + type(e).__name__)
