"""Private logical backup and isolated restore rehearsal. Never target a live DB."""

import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

os.umask(0o077)


def run(*args, **kw):
    return subprocess.run(["docker", "compose", "exec", "-T", *args], check=True, **kw)


def manifest(base):
    return {
        str(p.relative_to(base)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(base.rglob("*"))
        if p.is_file() and p != base / "manifest.json"
    }


dbs = [("warehouse", "postgres", "finagent"), ("airdb", "airflow", "airflow")]


def backup(base):
    base.mkdir(parents=True, exist_ok=False)
    for service, user, name in dbs:
        with (base / service).open("wb") as f:
            run(service, "pg_dump", "-U", user, "-Fc", name, stdout=f)
    with (base / "mlflow.sqlite").open("wb") as f:
        run(
            "mlflow",
            "python",
            "-c",
            "import sqlite3,sys; c=sqlite3.connect('file:/tracking/db.sqlite?mode=ro',uri=True);import tempfile; f=tempfile.NamedTemporaryFile(); c.backup(sqlite3.connect(f.name)); sys.stdout.buffer.write(f.read())",
            stdout=f,
        )
    for item in ["pdf", "live", "index56.json", "index56.npy", "models"]:
        src = Path(".cache") / item
        if src.is_dir():
            shutil.copytree(
                src,
                base / item,
                ignore=shutil.ignore_patterns(
                    "private-ai", "prompt-*.json", "answer-*.json", "memo-*.json"
                ),
            )
        else:
            shutil.copy2(src, base / item)
    (base / "manifest.json").write_text(json.dumps(manifest(base), indent=2))
    print("Backup", base, flush=True)


def verify(base):
    if manifest(base) != json.loads((base / "manifest.json").read_text()):
        raise ValueError("Backup checksum mismatch")
    with sqlite3.connect(":memory:") as con:
        con.deserialize((base / "mlflow.sqlite").read_bytes())
        if con.execute("pragma integrity_check").fetchone() != ("ok",):
            raise ValueError("SQLite integrity")
        print("MLflow runs", con.execute("select count(*) from runs").fetchone()[0])
    for service, user, name in dbs:
        scratch = "recovery_" + secrets.token_hex(8)
        run(service, "createdb", "-U", user, scratch)
        try:
            with (base / service).open("rb") as f:
                run(
                    service,
                    "pg_restore",
                    "-U",
                    user,
                    "--exit-on-error",
                    "--no-owner",
                    "--no-acl",
                    "-d",
                    scratch,
                    stdin=f,
                )
            sql = (
                "select body from statements"
                if service == "warehouse"
                else "select count(*) from dag_run"
            )
            result = run(
                service,
                "psql",
                "-U",
                user,
                "-At",
                "-d",
                scratch,
                "-c",
                sql,
                stdout=subprocess.PIPE,
            ).stdout.splitlines()
            if service == "warehouse":
                rows = [json.loads(line) for line in result]
                if len(rows) != 56 or {
                    x["sha256"] for x in rows if x.get("sha256")
                } != {
                    hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (base / "pdf").glob("*.pdf")
                }:
                    raise ValueError("Restored PDF references")
                print("Restored statements", len(rows))
            else:
                print("Restored DAG runs", int(result[0]))
        finally:
            run(service, "dropdb", "-U", user, scratch)
    import numpy as np

    vectors = np.load(base / "index56.npy", allow_pickle=False)
    if (
        vectors.shape != (len(json.loads((base / "index56.json").read_bytes())), 384)
        or not np.isfinite(vectors).all()
    ):
        raise ValueError("Vector restore")
    print("Validated rebuild input", vectors.shape)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        base = Path(".runtime/backups") / datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        backup(base)
    else:
        base = Path(sys.argv[1])
    verify(base)
