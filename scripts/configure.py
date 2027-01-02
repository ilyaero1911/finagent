"""Generate private per-install credentials, preserving any existing entries."""

import os
import secrets
from pathlib import Path

p = Path(".env")
if p.is_symlink():
    raise RuntimeError("Refusing to edit a symlink")
p.touch(mode=0o600, exist_ok=True)
os.chmod(p, 0o600)
previous = p.read_text()
known = {line.split("=", 1)[0] for line in previous.splitlines()}
with p.open("a") as f:
    if previous and not previous.endswith("\n"):
        f.write("\n")
    for name in [
        "PG_PASSWORD",
        "MINIO_PASSWORD",
        "S3_READER",
        "S3_WRITER",
        "GRAFANA_PASSWORD",
        "AIRFLOW_PASSWORD",
        "AIRFLOW_DB_PASSWORD",
        "AIRFLOW_SECRET",
        "INTERNAL_TOKEN",
        "REDIS_PASSWORD",
        "QDRANT_KEY",
        "VIEWER_PASSWORD",
        "ANALYST_PASSWORD",
        "ADMIN_PASSWORD",
        "READER_PASSWORD",
        "WRITER_PASSWORD",
        "QDRANT_READ_KEY",
        "SCRAPE_PASSWORD",
    ]:
        if name not in known:
            f.write(f"{name}={secrets.token_hex(24)}\n")
for name in [".cache/live", ".cache/pdf", ".cache/models"]:
    Path(name).mkdir(parents=True, exist_ok=True)
import subprocess
import sys

subprocess.run([sys.executable, "scripts/tls.py"], check=True)
env = dict(line.split("=", 1) for line in p.read_text().splitlines() if "=" in line)
Path(".runtime/scrape-password").write_text(env["SCRAPE_PASSWORD"])
subprocess.run([sys.executable, "scripts/identity.py"], check=True)
graph = Path(".runtime/graph-secret/auth")
graph.parent.mkdir(exist_ok=True, mode=0o700)
if not graph.exists():
    with graph.open("x") as handle:
        graph.chmod(0o444)
        handle.write("neo4j/" + secrets.token_hex(24))
