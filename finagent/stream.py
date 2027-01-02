"""Read-only market session. Manual mode keeps credentials in memory."""

import asyncio
import getpass
import json
import math
import ssl
import sys
import time
import uuid
from datetime import datetime, timezone

import certifi
import requests

from .quotes import MSK
from .sources import RU, now, save

BCS = "wss://ws.broker.ru/trade-api-market-data-connector/api/v1/market-data/ws"
ALOR = "wss://api.alor.ru/ws"
TOKEN = "https://be.broker.ru/trade-api-keycloak/realms/tradeapi/protocol/openid-connect/token"


class MarketUnauthorized(Exception):
    """The market stream rejected a short-lived access credential."""


class BrokerUnavailable(requests.RequestException):
    """Transport, edge response or service incident. Never contains a response."""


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
        # A proxy/edge HTML 403 is not evidence that the refresh token expired.
        try:
            result = r.json()
            if not isinstance(result, dict):
                raise ValueError()
            if r.status_code in (400, 401, 403) and result.get("error") in (
                "invalid_grant",
                "invalid_client",
                "unauthorized_client",
                "access_denied",
            ):
                raise PermissionError()
            if r.status_code != 200:
                raise BrokerUnavailable()
            access = result["access_token"]
            updated = result.get("refresh_token") or secret
            lifetime = int(result["expires_in"])
        except (ValueError, KeyError, TypeError, OverflowError):
            raise BrokerUnavailable() from None
        if (
            not all(
                isinstance(t, str)
                and t
                and t.isascii()
                and t.isprintable()
                and " " not in t
                for t in (access, updated)
            )
            or lifetime <= 0
        ):
            raise requests.RequestException()
        return access, updated, lifetime


def subscriptions(provider, token, symbols=None):
    if provider == "bcs":
        return [
            (
                None,
                dict(
                    subscribeType=0,
                    dataType=2,
                    instruments=[
                        dict(ticker=k, classCode="TQBR")
                        for k in sorted(RU if symbols is None else symbols)
                    ],
                ),
            )
        ]
    return [
        (
            t,
            dict(
                opcode="AllTradesGetAndSubscribe",
                exchange="MOEX",
                code=t,
                instrumentGroup="TQBR",
                depth=1,
                includeVirtualTrades=False,
                format="Simple",
                guid=str(uuid.uuid4()),
                token=token,
            ),
        )
        for t in sorted(RU)
    ]


def decode(provider, msg, ids, clock):
    try:
        field = "trade"
        if provider == "bcs":
            t = msg["ticker"]
            if msg["classCode"] != "TQBR":
                return
            stamp = datetime.fromisoformat(msg["dateTime"])
            if msg["responseType"] == "LastTrades":
                price = msg["price"]
            elif (
                msg["responseType"] == "Quotes"
                and msg.get("currency") == "RUB"
                and msg.get("securityTradingStatus") == 17
            ):
                price, field = msg["last"], "quote"
            else:
                return
        elif provider == "alor":
            data = msg["data"]
            t = data["symbol"]
            if not t or ids.get(msg["guid"]) != t:
                return
            if "timestamp" in data:
                if (
                    data["board"] != "TQBR"
                    or data.get("exchange", "MOEX") != "MOEX"
                    or data.get("existing", False)
                ):
                    return
                price = data["price"]
                stamp = datetime.fromtimestamp(data["timestamp"] / 1000, timezone.utc)
            elif data["exchange"] == "MOEX":
                price = data["last_price"]
                stamp = datetime.fromtimestamp(
                    data["last_price_timestamp"], timezone.utc
                )
            else:
                return
        else:
            return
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
    save("broker", dict(heartbeat=now(), items=rows or {}, active=rows is not None))


class Minutes:
    """Keep the forming bar with the quote and checkpoint completed bars separately."""

    def __init__(self, checkpoint=save):
        self.session = uuid.uuid4().hex
        self.completed = {}
        self.checkpoint = checkpoint

    def append(self, row, previous):
        ticker, price = row["ticker"], row["last"]
        minute = row["asof"][:16]
        old = (previous or {}).get("bar")
        if old and minute == old[0]:
            bar = [minute, old[1], price, min(price, old[3]), max(price, old[4])]
        else:
            bar = [minute, price, price, price, price]
            if old and old[0][:10] == minute[:10]:
                bars = self.completed.setdefault(ticker, [])
                bars.append(old)
                del bars[:-239]
                self.checkpoint(
                    "minutes-" + ticker, dict(session=self.session, bars=bars)
                )
            else:
                self.completed[ticker] = []
        return dict(row, session=self.session, bar=bar)


async def consume(
    ws,
    provider,
    token,
    write=publish,
    *,
    admit=None,
    renew_at=None,
    symbols=None,
    ack=None,
):
    ids = {}
    for ticker, sub in subscriptions(provider, token, symbols):
        if ticker:
            ids[sub["guid"]] = ticker
        await ws.send(json.dumps(sub))
        if ticker:
            await asyncio.sleep(0.05)
    rows = {}
    minutes = Minutes()
    tape = {}
    watched = set()
    refresh_watch = 0
    dirty = False
    confirmed = False
    sent = 0
    first = True
    deadline = time.monotonic() + 30
    while True:
        if renew_at is not None and time.time() >= renew_at:
            raise TimeoutError()
        if not (confirmed or rows) and time.monotonic() > deadline:
            raise TimeoutError()
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=0.05 if dirty else 1)
        except asyncio.TimeoutError:
            raw = None
        row = None
        if raw:
            msg = json.loads(raw)
            if msg.get("httpCode") in (401, 403) or any(
                err.get("code") == "UNAUTHORIZED" for err in msg.get("errors") or []
            ):
                if provider == "bcs":
                    raise MarketUnauthorized()
                raise PermissionError()
            if symbols is not None and msg.get("ticker") not in symbols:
                continue
            if (
                provider == "bcs"
                and msg.get("responseType") == "LastTradesSuccess"
                and msg.get("classCode") == "TQBR"
                and msg.get("ticker") in RU
            ) or (provider == "alor" and msg.get("httpCode") == 200):
                confirmed = True
            row = decode(provider, msg, ids, datetime.now(timezone.utc))
            if ack is not None and (
                row or msg.get("responseType") == "LastTradesSuccess"
            ):
                ack.add(msg["ticker"])
            confirmed = confirmed or row is not None
        # A standby connection must not write either the heartbeat or minute bars.
        if confirmed and admit is not None:
            if not admit():
                continue
            admit = None
        if row and row["asof"] >= rows.get(row["ticker"], {}).get("asof", ""):
            t = row["ticker"]
            if provider == "bcs" and row["time_kind"] == "trade":
                if time.monotonic() >= refresh_watch:
                    from .depth import wanted

                    watched = wanted()
                    refresh_watch = time.monotonic() + 2
                if t in watched:
                    recent = tape.setdefault(t, [])
                    recent.append([row["asof"], row["last"], row["lag_ms"]])
                    del recent[:-40]
                    row["tape"] = list(recent)
            rows[t] = minutes.append(row, rows.get(t))
            dirty = True
            if first:
                print(
                    "Получена первая свежая котировка",
                    row["ticker"],
                    row["asof"],
                    flush=True,
                )
                first = False
        if (confirmed or rows) and time.monotonic() - sent >= (0.05 if dirty else 1):
            write(rows.copy())
            dirty = False
            sent = time.monotonic()


async def multiplex(channel, write, admit, symbols):
    """The broker caps each WebSocket at 100 instruments. One publisher per worker."""
    groups = [set(symbols[i : i + 100]) for i in range(0, len(symbols), 100)]
    snapshots = {}
    granted = False

    def guard():
        nonlocal granted
        if not granted:
            granted = admit is None or admit()
        return granted

    def publish_group(i, rows):
        snapshots[i] = rows
        if len(snapshots) == len(groups):
            write({k: v for batch in snapshots.values() for k, v in batch.items()})

    tasks = [
        asyncio.create_task(
            channel(group, lambda rows, i=i: publish_group(i, rows), guard)
        )
        for i, group in enumerate(groups)
    ]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def refresh(secret, remember):
    access, updated, lifetime = exchange(secret)
    if remember and updated != secret:
        remember(updated)
    return access, updated, lifetime


async def run(
    provider,
    secret,
    *,
    remember=None,
    report=None,
    admit=None,
    history=None,
    reload_secret=None,
):
    from websockets.asyncio.client import connect
    from websockets.exceptions import ConnectionClosed, InvalidStatus

    class Direct(connect):
        def process_redirect(self, exc):
            return exc

    def write(rows):
        nonlocal published, last_count, next_record
        if (
            report
            and provider == "bcs"
            and time.monotonic() >= next_record
            and last_count != len(ack)
        ):
            last_count = len(ack)
            next_record = time.monotonic() + 2
            save(
                "broker-subscriptions",
                dict(at=now(), requested=len(RU), confirmed=sorted(ack)),
            )
        publish(rows)
        published = True
        if report:
            report("connected")

    access = secret
    expires = None
    wall = None
    rejected = 0
    attempt = 0
    while True:
        started = time.monotonic()
        published = False
        ack = set()
        last_count = -1
        next_record = 0
        stage = "oauth_retry"
        unauthorized = False
        try:
            if provider == "bcs" and (
                expires is None or started >= expires or time.time() >= wall
            ):
                # CLOCK_MONOTONIC can pause during laptop sleep. Use the earlier
                # of the wall-clock and monotonic deadlines, including inside recv.
                if reload_secret is not None:
                    secret = await asyncio.to_thread(reload_secret)
                issued = time.time()
                access, secret, lifetime = await asyncio.to_thread(
                    refresh, secret, remember
                )
                if history is not None:
                    history(access)
                interval = max(1, lifetime - min(300, lifetime / 5))
                expires, wall = started + interval, issued + interval
            stage = "retry"
            headers = {"Authorization": "Bearer " + access} if provider == "bcs" else {}

            async def channel(group, deliver, guard):
                async with Direct(
                    BCS if provider == "bcs" else ALOR,
                    additional_headers=headers,
                    ssl=ssl.create_default_context(cafile=certifi.where()),
                    proxy=None,
                    open_timeout=12,
                    close_timeout=2,
                    ping_interval=10,
                    ping_timeout=8,
                ) as ws:
                    await asyncio.wait_for(
                        consume(
                            ws,
                            provider,
                            access,
                            write=deliver,
                            admit=guard,
                            renew_at=wall,
                            symbols=group,
                            ack=ack,
                        ),
                        timeout=None
                        if provider == "alor"
                        else expires - time.monotonic(),
                    )

            if provider == "bcs" and len(RU) > 100:
                await multiplex(channel, write, admit, sorted(RU))
            else:
                await channel(None, write, admit)
        except PermissionError:
            raise
        except MarketUnauthorized:
            unauthorized = True
        except InvalidStatus as e:
            unauthorized = e.response.status_code in (401, 403)
        except (ValueError, KeyError, TypeError):
            if stage != "retry":
                raise
            stage = "protocol"
        except (ConnectionClosed, TimeoutError, OSError, requests.RequestException):
            pass
        finally:
            if published:
                publish(None)
        if published:
            rejected = 0
        if unauthorized:
            if provider != "bcs":
                raise PermissionError()
            # Refresh once immediately, then back off if the feed itself
            # denies the subscription. Never discard the user's stored key.
            rejected += 1
            if rejected == 1:
                expires = None
            stage = "subscription"
        if time.monotonic() - started > 60:
            attempt = 0
        attempt += 1
        if attempt > 6 and not report:
            raise RuntimeError()
        if report:
            report(stage)
        print("Соединение прервано. Повторное подключение.", flush=True)
        delay = min(2 ** min(attempt - 1, 5), 30)
        if unauthorized and rejected > 1:
            if not report:
                raise PermissionError()
            delay = 300
        await asyncio.sleep(delay)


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
