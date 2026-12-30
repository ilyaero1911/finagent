"""Stop one API at a time and verify authenticated queries through the gateway."""

import subprocess
import time
from pathlib import Path

import requests

env = dict(x.split("=", 1) for x in Path(".env").read_text().splitlines() if "=" in x)
url = "https://127.0.0.1:" + env.get("API_PORT", "8765") + "/api/data"


def run(*args):
    return subprocess.run(
        ["docker", "compose", *args], check=True, stdout=subprocess.PIPE, text=True
    ).stdout


def healthy():
    for _ in range(45):
        if all(
            run("ps", "--format", "{{.Health}}", n).strip() == "healthy"
            for n in ("api", "replica")
        ):
            return
        time.sleep(1)
    raise RuntimeError("Need two healthy replicas")


def query():
    r = requests.get(
        url,
        timeout=8,
        auth=("viewer", env["VIEWER_PASSWORD"]),
        verify=".runtime/tls/ca.crt",
    )
    r.raise_for_status()
    if len(r.json()["rows"]) != 56:
        raise RuntimeError("Incomplete data")


healthy()
query()
for name in ["replica", "api"]:
    try:
        run("stop", name)
        for _ in range(8):
            query()
        print("PASS 8 reads without", name)
    finally:
        run("start", name)
        healthy()
        # Allow DNS and the passive failure window to expire before a second outage.
        time.sleep(8)
query()
