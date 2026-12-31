"""An explicitly approved, local BCS refresh file. Only the OS holds its key."""

import json
import os
import stat
import sys
import tempfile
import uuid
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

ACCOUNT = "trade-api-read"
SUFFIX = ".finagent-key"
MAX_TOKEN = 32768


class StorageError(Exception):
    """No plaintext fallback. Do not expose OS exception text."""


def backend():
    # Select explicitly. Never fall through to a third-party or plaintext backend.
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
    elif sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring as Keyring
    elif sys.platform == "linux":
        from keyring.backends.SecretService import Keyring
    else:
        raise StorageError()
    vault = Keyring()
    if sys.platform == "win32":
        vault.persist = "local machine"
    return vault


def valid(value):
    return (
        isinstance(value, str)
        and 0 < len(value) <= MAX_TOKEN
        and value.isascii()
        and value.isprintable()
        and not any(c.isspace() for c in value)
    )


def write_private(path, data, *, create=False):
    """Publish a complete file. Never replace another file at initial enrollment."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            if create:
                os.link(temp, path)
            else:
                os.replace(temp, path)
        finally:
            handle.close()
            temp.unlink(missing_ok=True)


class Vault:
    def __init__(self, directory):
        self.grant = directory / "grant.json"

    def configured(self):
        return self.grant.is_file()

    def details(self):
        try:
            grant = json.loads(self.grant.read_bytes())
            path = Path(grant["file"])
            if not path.is_absolute() or path.suffix != SUFFIX:
                raise ValueError()
            return path, "FinAgent.BCS." + uuid.UUID(grant["id"]).hex
        except Exception:
            raise StorageError() from None

    @staticmethod
    def _key(service, *, create=False):
        try:
            store = backend()
            if create:
                key = Fernet.generate_key()
                store.set_password(service, ACCOUNT, key.decode("ascii"))
            saved = store.get_password(service, ACCOUNT)
            if not saved or (create and saved.encode("ascii") != key):
                raise StorageError()
            return Fernet(saved.encode("ascii"))
        except Exception:
            raise StorageError() from None

    @staticmethod
    def _delete(service):
        try:
            store = backend()
            if store.get_password(service, ACCOUNT) is not None:
                store.delete_password(service, ACCOUNT)
            if store.get_password(service, ACCOUNT) is not None:
                raise StorageError()
        except Exception:
            raise StorageError() from None

    def enroll(self, path, secret):
        if self.configured() or not valid(secret):
            raise StorageError()
        path = path.absolute()
        if path.suffix != SUFFIX or path.is_symlink() or path.exists():
            raise StorageError()
        if path.parent.resolve() != path.parent:
            path = path.parent.resolve() / path.name
        identity = uuid.uuid4().hex
        service = "FinAgent.BCS." + identity
        created = False
        try:
            cipher = self._key(service, create=True)
            data = cipher.encrypt(secret.encode("ascii"))
            write_private(path, data, create=True)
            created = True
            grant = json.dumps({"file": str(path), "id": identity}).encode()
            write_private(self.grant, grant, create=True)
        except Exception:
            if created:
                path.unlink(missing_ok=True)
            self._delete(service)
            raise StorageError() from None

    def _read(self):
        path, service = self.details()
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
                raise ValueError()
            if os.name == "posix" and (
                info.st_uid != os.getuid() or info.st_mode & 0o077
            ):
                raise ValueError()
            cipher = self._key(service)
            secret = cipher.decrypt(path.read_bytes()).decode("ascii")
            if not valid(secret):
                raise ValueError()
            return path, cipher, secret
        except (ValueError, InvalidToken, OSError):
            raise StorageError() from None

    def load(self):
        return self._read()[2]

    def replace(self, value):
        if not valid(value):
            raise StorageError()
        path, cipher, old = self._read()
        if old != value:
            try:
                write_private(path, cipher.encrypt(value.encode("ascii")))
            except OSError:
                raise StorageError() from None

    def forget(self):
        path, service = self.details()
        # Never unlink a foreign file swapped into an approved path.
        try:
            self._read()
            verified = True
        except StorageError:
            verified = False
        self._delete(service)
        self.grant.unlink()
        if verified:
            path.unlink(missing_ok=True)
        return not path.exists()
