"""No broker traffic or access to existing credentials."""

import asyncio
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("cryptography")
pytest.importorskip("filelock")
from finagent import desktop, desktop_ui, quotes, stream, vault


class MemoryStore:
    def __init__(self):
        self.items = {}

    def set_password(self, service, account, key):
        self.items[service, account] = key

    def get_password(self, service, account):
        return self.items.get((service, account))

    def delete_password(self, service, account):
        del self.items[service, account]


@pytest.fixture
def local(tmp_path, monkeypatch):
    from finagent import sources
    monkeypatch.setattr(sources, "LIVE", tmp_path)
    store = MemoryStore()
    monkeypatch.setattr(vault, "backend", lambda: store)
    monkeypatch.setattr(desktop, "ROOT", tmp_path)
    monkeypatch.setattr(desktop, "VAULT", vault.Vault(tmp_path))
    return store, desktop.VAULT, tmp_path / "example.finagent-key"


def test_file_access_and_rotation(local, monkeypatch, tmp_path):
    store, vault_, path = local
    secret = secrets.token_urlsafe(2048)
    vault_.enroll(path, secret)
    assert vault_.load() == secret
    assert len(store.items) == 1
    key = next(iter(store.items.values()))
    assert secret not in key and key not in secret
    for f in tmp_path.iterdir():
        assert key.encode() not in f.read_bytes()
        assert secret.encode() not in f.read_bytes()
        if os.name == "posix":
            assert f.stat().st_mode & 0o077 == 0
    updated = secrets.token_urlsafe(250)
    monkeypatch.setattr(stream, "exchange", lambda _: ("transient", updated, 300))
    stream.refresh(secret, vault_.replace)
    assert vault_.load() == updated
    assert updated.encode() not in path.read_bytes()
    assert vault_.forget()
    assert not list(tmp_path.iterdir()) and not store.items


def test_refuse_new_file_without_permission_or_valid_format(local, monkeypatch):
    store, vault_, path = local
    monkeypatch.setattr(desktop, "spawn", lambda _: pytest.fail("unexpected start"))
    desktop_ui.configure(path, "demo", False)
    desktop_ui.configure(path, "has spaces", True)
    assert not store.items and not vault_.configured() and not path.exists()


def test_explicit_approval_enrolls_offline_and_starts(local, monkeypatch):
    store, vault_, path = local
    calls = []
    monkeypatch.setattr(
        stream, "exchange", lambda _: pytest.fail("network during enrollment")
    )
    monkeypatch.setattr(desktop, "spawn", calls.append)
    result = desktop_ui.configure(path, "one-time", True)
    assert "Файл зашифрован и сохранён" in result
    assert calls == ["feed"] and vault_.load() == "one-time"
    desktop_ui.forget()
    assert not store.items and not vault_.configured()
    desktop.start()
    assert calls == ["feed"]


@pytest.mark.parametrize("error", [PermissionError(), stream.requests.Timeout()])
def test_unsuccessful_replacement_keeps_old_key_and_worker(local, monkeypatch, error):
    _, vault_, path = local
    vault_.enroll(path, "first")

    def fail(_):
        raise error

    monkeypatch.setattr(stream, "exchange", fail)
    monkeypatch.setattr(desktop, "stop", lambda _: pytest.fail("unexpected stop"))
    desktop_ui.configure(path, "replacement", True)
    assert vault_.load() == "first"


def test_tampering_never_overwrites_or_deletes_another_file(local):
    store, vault_, path = local
    path.write_bytes(b"existing")
    with pytest.raises(vault.StorageError):
        vault_.enroll(path, "demo")
    assert path.read_bytes() == b"existing"
    path.unlink()
    vault_.enroll(path, "demo")
    path.write_bytes(b"some other file")
    with pytest.raises(vault.StorageError):
        vault_.load()
    with pytest.raises(vault.StorageError):
        vault_.replace("new")
    assert not vault_.forget()
    assert path.read_bytes() == b"some other file" and not store.items


def test_missing_store_never_falls_back_to_plaintext(local, monkeypatch, capsys):
    _, vault_, path = local

    def unavailable():
        raise RuntimeError("sensitive-example")

    monkeypatch.setattr(vault, "backend", unavailable)
    with pytest.raises(vault.StorageError) as error:
        vault_.enroll(path, "sensitive-example")
    assert "sensitive-example" not in str(error.value)
    assert "sensitive-example" not in str(capsys.readouterr())
    assert not path.exists() and not vault_.configured()


def test_lost_session_key_and_wrong_key(local):
    store, vault_, path = local
    vault_.enroll(path, "demo")
    store.items[next(iter(store.items))] = vault.Fernet.generate_key().decode()
    with pytest.raises(vault.StorageError):
        vault_.load()
    store.items.clear()
    with pytest.raises(vault.StorageError):
        vault_.load()


def test_declined_refresh_is_terminal_and_redacted(local, monkeypatch):
    _, vault_, path = local
    vault_.enroll(path, "sensitive-example")
    monkeypatch.setattr(quotes, "broker_state", lambda _: ({}, False))

    async def reject(provider, secret, **kwargs):
        assert provider == "bcs" and secret == "sensitive-example"
        raise PermissionError(secret)

    monkeypatch.setattr(stream, "run", reject)
    asyncio.run(desktop.feed())
    assert desktop.status() == "denied"
    assert (desktop.ROOT / "state").read_bytes() == b"denied"


def test_standby_waits_for_ack_and_manual_release(local, monkeypatch):
    import json
    from datetime import UTC, datetime

    _, vault_, path = local
    vault_.enroll(path, "example")
    states, published = [], []
    manual = [True]
    now = [100.0]
    monkeypatch.setattr(quotes, "broker_state", lambda _: ({}, manual[0]))
    from types import SimpleNamespace

    monkeypatch.setattr(desktop, "time", SimpleNamespace(monotonic=lambda: now[0]))

    class FakeSocket:
        async def send(self, data):
            pass

        async def recv(self):
            if states[-1] == "waiting" and manual[0]:
                assert not published
                manual[0] = False
                now[0] += 2
            if published:
                raise EOFError()
            return json.dumps(
                dict(
                    responseType="LastTrades",
                    ticker="X5",
                    classCode="TQBR",
                    dateTime=datetime.now(UTC).isoformat(),
                    price=33,
                )
            )

    async def simulated(provider, secret, *, admit, **kwargs):
        assert states == ["starting"]
        with pytest.raises(EOFError):
            await stream.consume(
                FakeSocket(), provider, secret, write=published.append, admit=admit
            )

    monkeypatch.setattr(stream, "run", simulated)
    asyncio.run(desktop.session(states.append))
    assert states == ["starting", "waiting"]
    assert len(published) == 1 and published[0]["X5"]["last"] == 33


def test_background_survives_parent_and_restarts(tmp_path, monkeypatch):
    root = Path.cwd()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(root))
    desktop.ROOT.mkdir(parents=True)
    desktop.VAULT.grant.write_bytes(b"{}")
    # Keep the child completely offline, with no broker or OS keyring access.
    script = """
import asyncio
from finagent import desktop
async def offline(report):
    report('retry')
    await asyncio.Event().wait()
desktop.session=offline
desktop.main()
"""
    try:
        # Start a detached worker in a disposable project.
        proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-c", script, "_feed"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(80):
            if desktop.status() == "retry":
                break
            time.sleep(0.05)
        for _ in range(2):
            subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "finagent.desktop", "start"],
                timeout=12,
                check=True,
                capture_output=True,
            )
            assert desktop.status() == "retry" and proc.poll() is None
    finally:
        desktop.stop("feed")
        proc.wait(timeout=10)
    assert not desktop.running("feed")


@pytest.mark.skipif(
    os.getenv("FINAGENT_TEST_VAULT") != "1",
    reason="needs an unlocked desktop test session",
)
def test_disposable_os_entry(tmp_path):
    isolated = vault.Vault(tmp_path)
    value = secrets.token_urlsafe(60)
    try:
        isolated.enroll(tmp_path / "disposable.finagent-key", value)
        assert isolated.load() == value
        isolated.replace(value + "-updated")
        assert isolated.load() == value + "-updated"
    finally:
        if isolated.configured():
            assert isolated.forget()


def test_masked_paste_is_explicit_and_never_appends(monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("No graphical session")
    try:
        root.withdraw()
        # Only the test double may supply input. Prevent the interpreter from
        # using either the native clipboard or the primary selection.
        root.tk.eval(
            "proc clipboard {args} {error blocked}; proc selection {args} {error blocked}"
        )
        calls = []
        token = "example." + "a" * 2048

        def clipboard(_):
            calls.append(1)
            return " " + token + "\r\n"

        monkeypatch.setattr(tk.Misc, "clipboard_get", clipboard)
        feedback = tk.StringVar(master=root)
        entry, button = desktop_ui.token_field(root, feedback)
        assert entry.cget("show") == "•" and not calls
        # Some Aqua releases discard synthetic events on withdrawn windows.
        # Map at zero opacity before exercising the real virtual event binding.
        root.attributes("-alpha", 0.0)
        root.deiconify()
        root.update()
        button.invoke()
        assert calls == [1] and entry.get() == token
        entry.event_generate("<<Paste>>")
        root.update()
        assert calls == [1, 1] and entry.get() == token
        assert "вставлен" in feedback.get() and token not in feedback.get()
        for key in ("v", "Cyrillic_em"):
            assert entry.bind(f"<Control-{key}>")
            if root.tk.call("tk", "windowingsystem") == "aqua":
                assert entry.bind(f"<Command-{key}>")
        entry.configure(state="disabled")
        button.invoke()
        assert len(calls) == 2
        entry.configure(state="normal")
        monkeypatch.setattr(entry, "clipboard_get", lambda: "two words")
        button.invoke()
        assert entry.get() == token and "two words" not in feedback.get()

        def unavailable():
            raise tk.TclError("Private clipboard data")

        monkeypatch.setattr(entry, "clipboard_get", unavailable)
        button.invoke()
        assert entry.get() == token and "Нет текста" in feedback.get()
        assert "Private clipboard data" not in feedback.get()
    finally:
        root.destroy()
