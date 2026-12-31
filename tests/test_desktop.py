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


def test_refuse_new_file_without_permission_or_validation(local, monkeypatch):
    store, vault_, path = local
    calls = []

    def denied(_):
        calls.append(True)
        raise PermissionError()

    monkeypatch.setattr(stream, "exchange", denied)
    desktop_ui.configure(path, "demo", False)
    desktop_ui.configure(path, "has spaces", True)
    assert not calls
    assert desktop_ui.configure(path, "demo", True) == desktop.MESSAGES["denied"]
    assert calls == [True] and not store.items and not vault_.configured()
    assert not path.exists()


def test_explicit_approval_enrolls_and_starts(local, monkeypatch):
    store, vault_, path = local
    calls = []
    monkeypatch.setattr(stream, "exchange", lambda _: ("access", "rotated", 300))
    monkeypatch.setattr(desktop, "spawn", calls.append)
    desktop_ui.configure(path, "one-time", True)
    assert calls == ["feed"] and vault_.load() == "rotated"
    desktop_ui.forget()
    assert not store.items and not vault_.configured()
    desktop.start()
    assert calls == ["feed"]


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


def test_background_waits_for_manual_feed_and_survives_parent(tmp_path, monkeypatch):
    # A missing data directory is okay for this test only after imports, so run
    # a separate launcher pointing its private state at a disposable project.
    import json
    from datetime import UTC, datetime

    import shutil

    root = Path.cwd()
    for filename in ["data/groups.json", "data/fns.json", "reports/risk.json"]:
        target = tmp_path / filename
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(root / filename, target)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(root))
    monkeypatch.setenv("LIVE_DIR", str(tmp_path))
    desktop.ROOT.mkdir(parents=True)
    # No usable key or token. A failure to wait exits with locked, never connects.
    desktop.VAULT.grant.write_bytes(b"{}")
    manual = tmp_path / "broker.json"
    payload = json.dumps(
        {"active": True, "heartbeat": datetime.now(UTC).isoformat(), "items": {}}
    )
    manual.write_text(payload)
    try:
        for _ in range(2):
            subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "finagent.desktop", "start"],
                timeout=12,
                check=True,
                capture_output=True,
            )
            for _ in range(40):
                if desktop.status() == "waiting":
                    break
                time.sleep(0.05)
            assert desktop.status() == "waiting"
        assert manual.read_text() == payload
        manual.unlink()
        for _ in range(40):
            if desktop.status() == "locked":
                break
            time.sleep(0.05)
        assert desktop.status() == "locked"
    finally:
        desktop.stop("feed")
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
        button.invoke()
        entry.event_generate("<<Paste>>")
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
