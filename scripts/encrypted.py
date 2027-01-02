"""Take a private local snapshot with restic, then verify an actual restore."""

import json
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from recovery import backup, verify

root = Path(".runtime").resolve()
os.umask(0o077)
password = root / "restic-password"
repository = root / "restic"
if not password.exists():
    if repository.exists():
        raise RuntimeError("Need original restic key")
    with password.open("x") as f:
        f.write(secrets.token_urlsafe(48))


def restic(*args, cwd=None):
    return subprocess.run(
        [
            "restic",
            "--no-cache",
            "-r",
            str(repository),
            "--password-file",
            str(password),
            *args,
        ],
        check=True,
        cwd=cwd,
        stdout=subprocess.PIPE,
        text=True,
    ).stdout


if not (repository / "config").exists():
    restic("init")
with tempfile.TemporaryDirectory(dir=root) as tmp:
    source = Path(tmp) / "snapshot"
    backup(source)
    # Keep the protected configuration and application data in separate subdirectories.
    private = Path(tmp) / "private"
    private.mkdir()
    import shutil

    for p in (Path(".env"), root / "sso-password", root / "realm.json"):
        shutil.copyfile(p, private / p.name)
    graph = root / "graph-secret" / "auth"
    if graph.is_file():
        shutil.copyfile(graph, private / "graph-auth")
    out = restic("backup", "--json", "snapshot", "private", cwd=tmp)
    sid = json.loads(out.splitlines()[-1])["snapshot_id"]
    print("Encrypted snapshot", sid, flush=True)
    restic("check", "--read-data")
    dest = Path(tmp) / "restore"
    restic("restore", sid, "--verify", "--target", str(dest))
    verify(dest / "snapshot")
    if (dest / "private/.env").read_bytes() != Path(".env").read_bytes():
        raise ValueError("Configuration mismatch")
    if (
        graph.is_file()
        and (dest / "private/graph-auth").read_bytes() != graph.read_bytes()
    ):
        raise ValueError("Graph configuration mismatch")
    print("PASS restored encrypted snapshot and configuration")
