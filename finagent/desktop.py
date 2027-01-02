"""Host-side FinAgent launcher. Broker credentials never enter the web process."""

import argparse
import asyncio
import contextlib
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime, timezone, UTC
from pathlib import Path

from filelock import FileLock, Timeout

from .vault import StorageError, Vault, write_private

ROOT = Path(".runtime/desktop")
VAULT = Vault(ROOT)
URL = "http://127.0.0.1:8765/"
MESSAGES = {
    "disabled": "Автоподключение не настроено.",
    "stopped": "Фоновый процесс остановлен.",
    "waiting": "БКС подтвердил фоновую подписку. Завершите старый ручной сеанс через Ctrl+C, чтобы переключиться.",
    "starting": "Подключаемся к БКС…",
    "connected": "БКС подтвердил подписку. Свежие сделки появятся на графике «Сейчас».",
    "retry": "Нет связи с БКС. Повторяем подключение автоматически.",
    "oauth_retry": "Сервис авторизации БКС недоступен. Повторяем подключение.",
    "subscription": "БКС не подтвердил доступ к потоку. Повторим подписку автоматически.",
    "protocol": "Не удалось разобрать сообщение БКС. Подключаемся заново.",
    "denied": "БКС отклонил токен. Проверьте срок действия и права на чтение.",
    "locked": "Не удалось открыть хранилище или файл. Проверьте доступ и разблокируйте хранилище.",
    "error": "Не удалось запустить котировки. Проверьте окружение и перезапустите подключение.",
}


def lock(job):
    return FileLock(ROOT / (job + ".lock"), mode=0o600, timeout=0)


def running(job):
    try:
        with lock(job):
            return False
    except Timeout:
        return True


def status():
    if not VAULT.configured():
        return "disabled"
    try:
        state = (ROOT / "state").read_text("ascii")
    except OSError:
        state = "stopped"
    if state in ("denied", "locked", "error"):
        return state
    return state if state in MESSAGES and running("feed") else "stopped"


def spawn(job):
    if running(job):
        return
    (ROOT / (job + ".stop")).unlink(missing_ok=True)
    if job == "feed":
        write_private(ROOT / "state", b"starting")
    flags = (
        {
            "creationflags": subprocess.CREATE_NO_WINDOW
            | subprocess.CREATE_NEW_PROCESS_GROUP
        }
        if os.name == "nt"
        else {"start_new_session": True}
    )
    child = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-m", "finagent.desktop", "_" + job],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        **flags,
    )
    for _ in range(100):
        if running(job):
            return
        if child.poll() is not None:
            break
        time.sleep(0.05)
    if not running(job):
        raise RuntimeError()


def stop(job):
    (ROOT / (job + ".stop")).touch(mode=0o600)
    with lock(job).acquire(timeout=22):
        pass


def start():
    if VAULT.configured():
        spawn("feed")
    return status()


async def session(report):
    from . import quotes, stream, bcs

    # Legacy interactive Docker sessions have no host lock. Wait for their
    # heartbeat to expire before publishing, even on a reconnect.
    next_check = 0.0

    def admit():
        nonlocal next_check
        if time.monotonic() < next_check:
            return False
        if not quotes.broker_state(datetime.now(UTC))[1]:
            return True
        report("waiting")
        next_check = time.monotonic() + 1
        return False

    report("starting")
    secret = await asyncio.to_thread(VAULT.load)
    book = None

    def connected(access):
        from . import depth

        nonlocal book
        if book:
            book.cancel()
        book = asyncio.create_task(depth.run(access))
        bcs.background_history(access)

    try:
        await stream.run(
            "bcs",
            secret,
            remember=VAULT.replace,
            report=report,
            admit=admit,
            history=connected,
            reload_secret=VAULT.load,
        )
    finally:
        if book:
            book.cancel()
            await asyncio.gather(book, return_exceptions=True)


async def feed():
    state = None

    def report(new):
        nonlocal state
        if new != state:
            write_private(ROOT / "state", new.encode("ascii"))
            state = new
            with contextlib.suppress(OSError):
                from .sources import now, save

                save("broker-service", {"state": new, "at": now()})

    report("starting")
    task = asyncio.create_task(session(report))
    try:
        while not task.done():
            if (ROOT / "feed.stop").exists() or not VAULT.configured():
                task.cancel()
                break
            await asyncio.wait({task}, timeout=0.4)
        with contextlib.suppress(asyncio.CancelledError):
            await task
        report("stopped")
    except PermissionError:
        report("denied")
    except StorageError:
        report("locked")
    except Exception:
        report("error")


async def server():
    import uvicorn

    instance = uvicorn.Server(
        uvicorn.Config("finagent.api:app", host="127.0.0.1", port=8765, log_config=None)
    )
    task = asyncio.create_task(instance.serve())
    while not task.done():
        if (ROOT / "web.stop").exists():
            instance.should_exit = True
        await asyncio.wait({task}, timeout=0.5)
    await task


def healthy():
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open(URL + "api/health", timeout=1) as response:
            return b'"rows"' in response.read(65536)
    except OSError:
        return False


def launch():
    if not healthy():
        spawn("web")
    for _ in range(60):
        if healthy():
            break
        if not running("web"):
            raise RuntimeError()
        time.sleep(0.5)
    else:
        raise RuntimeError()
    print(URL, flush=True)
    webbrowser.open(URL)


def main():
    parser = argparse.ArgumentParser(description="FinAgent · Московская биржа")
    parser.add_argument(
        "action",
        nargs="?",
        default="open",
        choices=["open", "setup", "start", "status", "stop", "close", "_feed", "_web"],
    )
    action = parser.parse_args().action
    if os.name != "nt":
        os.umask(0o077)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if action.startswith("_"):
        job = action[1:]
        try:
            with lock(job):
                if not (ROOT / (job + ".stop")).exists():
                    asyncio.run(feed() if job == "feed" else server())
        except Timeout:
            pass
    elif action == "setup":
        from .desktop_ui import settings

        settings()
    elif action == "status":
        print(MESSAGES[status()])
    else:
        with lock("control").acquire(timeout=30):
            if action in ("stop", "close"):
                stop("feed")
                if action == "close":
                    stop("web")
                print(MESSAGES["stopped"])
            else:
                print(MESSAGES[start()])
                if action == "open":
                    launch()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(
            "Не удалось запустить FinAgent. Проверьте установку requirements-desktop.txt и доступ к папке приложения."
        )
