"""Loopback-only smoke benchmark, warm workers, no external traffic."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import httpx
import numpy as np

url = "http://127.0.0.1:8765/api/ask"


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


with httpx.Client(timeout=12, trust_env=False) as client, ThreadPoolExecutor(8) as pool:
    if not one(0)[0]:
        raise RuntimeError("Start API on port 8765")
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
    Path("reports/load.json").write_text(json.dumps(report, indent=2))
