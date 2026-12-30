"""Local end-to-end checks after a completed finagent_refresh DAG run."""

import hashlib
import subprocess
from pathlib import Path

import requests


def check(ok, label):
    if not ok:
        raise RuntimeError(label)
    print("PASS", label, flush=True)


env = dict(
    line.split("=", 1) for line in Path(".env").read_text().splitlines() if "=" in line
)
api = int(env.get("API_PORT", 8765))
session = requests.Session()
session.trust_env = False
session.verify = ".runtime/tls/ca.crt"
url = f"https://127.0.0.1:{api}"
check(session.get(url + "/api/data", timeout=8).status_code == 401, "anonymous denied")
check(
    session.post(
        url + "/api/ask", auth=("viewer", env["VIEWER_PASSWORD"]), timeout=8
    ).status_code
    == 403,
    "viewer write denied",
)
check(
    session.get(
        url + "/metrics", auth=("analyst", env["ANALYST_PASSWORD"]), timeout=8
    ).status_code
    == 403,
    "analyst metrics denied",
)


def call(port, path, **kwargs):
    if port in (5055, 9090):
        kwargs["auth"] = ("admin", env["ADMIN_PASSWORD"])
    if port == api:
        kwargs["auth"] = ("analyst", env["ANALYST_PASSWORD"])
    r = session.request(
        "POST" if "json" in kwargs else "GET",
        f"https://127.0.0.1:{port}" + path,
        timeout=90,
        allow_redirects=False,
        **kwargs,
    )
    r.raise_for_status()
    return r


check(
    call(api, "/api/ready").json()
    == dict(redis=True, postgres=True, minio=True, qdrant=True),
    "all storage probes",
)
rows = call(api, "/api/data").json()["rows"]
check(
    len(rows) == 52 and all(r["currency"] == "RUB" for r in rows),
    "52 MOEX financial statements",
)
digests = {r["sha256"] for r in rows if r.get("sha256")}
check(
    len(digests) == 4
    and all(
        hashlib.sha256(call(api, "/api/pdf/" + d).content).hexdigest() == d
        for d in digests
    ),
    "four MOEX MinIO PDF hashes",
)


def ask(q):
    return call(
        api, "/api/ask", json=dict(q=q, ticker="X5", standard="МСФО", year=2025)
    ).json()


check(ask("Выручка X5 за 2025 год по МСФО")["verified"], "financial calculation")
check(ask("Найди в PDF X5 описание рисков")["notes"], "Qdrant and ONNX document search")
a = call(api, "/api/live/X5").json()
check(call(api, "/api/live/X5").json()["cache_hit"], "Redis response cache")
check(
    a["mode"] in ["delayed", "previous_close"] or bool(a.get("error")),
    "quote provenance",
)
health = call(8085, "/health").json()
check(
    all(health[k]["status"] == "healthy" for k in ("scheduler", "metadatabase")),
    "Airflow and metadata DB",
)
state = subprocess.check_output(
    [
        "docker",
        "compose",
        "exec",
        "-T",
        "airdb",
        "psql",
        "-U",
        "airflow",
        "-Atc",
        "SELECT state FROM dag_run WHERE dag_id='finagent_refresh' ORDER BY start_date DESC LIMIT 1",
    ],
    text=True,
).strip()
check(state == "success", "latest Airflow DAG")
runs = call(
    5055, "/api/2.0/mlflow/runs/search", json=dict(experiment_ids=["0"], max_results=1)
).json()["runs"]
metrics = runs[0]["data"]["metrics"]
check(
    runs[0]["info"]["status"] == "FINISHED"
    and any(x["key"] == "retrieval_recall" for x in metrics),
    f"MLflow with {len(metrics)} metrics",
)
check(
    call(9090, "/api/v1/query", params={"query": 'up{job="finagent"}'}).json()["data"][
        "result"
    ][0]["value"][1]
    == "1",
    "Prometheus scrape",
)
check(
    call(
        3000, "/api/dashboards/uid/finagent", auth=("admin", env["GRAFANA_PASSWORD"])
    ).json()["dashboard"]["panels"],
    "Grafana dashboard",
)
check(
    call(
        3000,
        "/api/datasources/uid/prom/health",
        auth=("admin", env["GRAFANA_PASSWORD"]),
    ).json()["status"]
    == "OK",
    "Grafana to Prometheus",
)
for k, x in call(api, "/api/sources").json().items():
    print(k, x["mode"], x.get("error", ""), x.get("asof", ""))
