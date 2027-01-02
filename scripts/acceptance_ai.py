"""Opt-in local checks for the fully provisioned ML stack. No saved conversations."""

import time
from pathlib import Path
import requests

env = dict(
    line.split("=", 1) for line in Path(".env").read_text().splitlines() if "=" in line
)
base = f"https://127.0.0.1:{int(env['API_PORT'])}/api/studio/"
client = requests.Session()
client.trust_env = False
client.verify = ".runtime/tls/ca.crt"


def check(ok, label):
    if not ok:
        raise RuntimeError(label)
    print("PASS", label, flush=True)


def call(path, role="analyst", body=None, status=200):
    response = client.request(
        "POST" if body else "GET",
        base + path,
        auth=(role, env[role.upper() + "_PASSWORD"]),
        json=body,
        timeout=25,
        allow_redirects=False,
    )
    if response.status_code != status:
        raise RuntimeError(f"Unexpected status {response.status_code}")
    return response.json()


call("copilot/status", "viewer", status=403)
check(call("copilot/status")["online"], "Authenticated model heartbeat")
job = call(
    "copilot",
    body=dict(
        question="Как изменилась прибыль X5 и почему?",
        standard="МСФО",
        symbols=["X5"],
        remember=False,
    ),
    status=202,
)["job"]
path = "copilot/result/" + job
call(path, "admin", status=404)
check(True, "Job isolation across principals")
for _ in range(100):
    response = call(path)
    if response["status"] != "pending":
        break
    time.sleep(1)
check(
    response["status"] == "ok"
    and response["history"] == 0
    and response["records"][0]["years"][0]["url"].startswith("https://"),
    "Generated answer with source data",
)
screen = call("screen")
check(
    any(x.get("tft") and x["tft"]["day"] == x["quote"]["day"] for x in screen["items"]),
    "Dated TFT quantiles",
)
check(
    any(
        x.get("nlp") and x["nlp"]["finbert"] and x["nlp"]["rubert"]
        for x in call("news")
    ),
    "Both sentiment models",
)
g = call("graph/ALRS")
check(
    g.get("projection") and any(x.get("other") for x in g["edges"]),
    "Neo4j holding and comparison",
)
risk = call(
    "distress",
    body=dict(
        assets=100, equity=35, profit=6, revenue=150, ca=40, cl=24, cash=4, sector="C"
    ),
)
check(
    risk["backend"] == "Kubernetes" and risk["percentile"] is not None,
    "Kubernetes and in-process agreement",
)
