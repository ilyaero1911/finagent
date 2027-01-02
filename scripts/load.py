"""Loopback-only smoke benchmark, warm workers, no external traffic."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import httpx
import numpy as np

port = int(os.getenv("API_PORT", "8765"))
options = {}
protocol = "http"
if os.getenv("API_PORT"):
    import ssl

    protocol = "https"
    env = dict(
        line.split("=", 1)
        for line in Path(".env").read_text().splitlines()
        if "=" in line
    )
    options = dict(
        verify=ssl.create_default_context(cafile=".runtime/tls/ca.crt"),
        auth=("analyst", env["ANALYST_PASSWORD"]),
    )
url = f"{protocol}://127.0.0.1:{port}/api/ask"


def one(i):
    t = perf_counter()
    try:
        r = client.post(
            url,
            json=dict(
                ticker="X5",
                standard="МСФО",
                year=2025,
                q=[
                    "Сравни выручку X5 по МСФО и РСБУ",
                    "Чистый долг",
                    "Маржа Яндекса",
                    "Обзор X5",
                ][i % 4],
            ),
        )
        ok = r.status_code == 200 and r.json()["verified"]
    except httpx.HTTPError:
        ok = False
    return ok, (perf_counter() - t) * 1000


with (
    httpx.Client(timeout=12, trust_env=False, **options) as client,
    ThreadPoolExecutor(8) as pool,
):
    if not one(0)[0]:
        raise RuntimeError(f"Start API on port {port}")
    start = perf_counter()
    results = list(pool.map(one, range(400)))
    elapsed = perf_counter() - start
    report = dict(
        requests=len(results),
        concurrency=8,
        seconds=elapsed,
        errors=sum(not ok for ok, _ in results),
        rps=len(results) / elapsed,
        latency_ms=dict(
            zip(
                ["p50", "p95", "p99"],
                np.percentile([ms for ok, ms in results], [50, 95, 99]).tolist(),
            )
        ),
    )
    print(report)
    Path(
        os.getenv("FINAGENT_LOAD_REPORT")
        or ("reports/load.json" if port == 8765 else "reports/load-tls.json")
    ).write_text(json.dumps(report, indent=2))
