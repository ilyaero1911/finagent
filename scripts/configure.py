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
        "GRAFANA_PASSWORD",
        "AIRFLOW_PASSWORD",
        "AIRFLOW_DB_PASSWORD",
        "AIRFLOW_SECRET",
        "INTERNAL_TOKEN",
        "REDIS_PASSWORD",
        "QDRANT_KEY",
    ]:
        if name not in known:
            f.write(f"{name}={secrets.token_hex(24)}\n")
for name in [".cache/live", ".cache/pdf", ".cache/models"]:
    Path(name).mkdir(parents=True, exist_ok=True)
