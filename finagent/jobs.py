"""Internal ingestion worker. Only fixed tasks are callable with the scheduler token."""

import os
import secrets
import threading
import time

import requests
from fastapi import FastAPI, Header, HTTPException

from .finance import read, risk, rows
from .publish import publish, validate
from .sources import sync

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
lock = threading.Lock()


def track():
    base = os.environ["TRACKING_URL"] + "/api/2.0/mlflow/"

    def post(endpoint, body):
        r = requests.post(base + endpoint, json=body, timeout=12, verify="/ca.crt")
        r.raise_for_status()
        return r.json()

    start = int(time.time() * 1000)
    run = post(
        "runs/create",
        dict(
            experiment_id="0", start_time=start, run_name="FinAgent · snapshot checks"
        ),
    )["run"]["info"]["run_id"]
    try:
        scores = {
            "rows": len(rows),
            "retrieval_recall": read("reports/retrieval.json")["56"]["rerank"][
                "recall5"
            ],
            "router_accuracy": read("reports/router.json")["lora"]["accuracy"],
        }
        from .filings import read as saved

        data = saved("data-quality", {})
        for name in ("models", "brier", "bars", "firms", "statements", "better"):
            if data.get(name) is not None:
                scores["tqbr_" + name] = data[name]
        tft = saved("tft", {})
        for h, row in tft.get("horizons", {}).items():
            for metric in ("loss", "base", "coverage"):
                scores[f"tft_{h}_{metric}"] = row[metric]
        news = saved("semantic-news", {})
        scores["sentiment_titles"] = len(news.get("items", {}))
        scores["sentiment_consensus"] = sum(
            bool(v["consensus"]) for v in news.get("items", {}).values()
        )
        distress = read("finagent/distress.json")
        for name, value in distress["metrics"].items():
            scores["distress_" + name] = value
        panel = saved("panel", {})
        for i, fold in enumerate(panel.get("folds", [])):
            for name, m in fold["metrics"].items():
                label = name.replace(" ", "_") if name != "Частота" else "base"
                for metric in ("brier", "ap"):
                    scores[f"panel_{label}_{metric}_{i + 1}"] = m[metric]
        for i, f in enumerate(risk["folds"]):
            for k, v in f["models"].items():
                scores[f"ap_{k}_fold{i + 1}"] = v["ap"]
        post(
            "runs/log-batch",
            dict(
                run_id=run,
                metrics=[
                    dict(key=k, value=float(v), timestamp=start, step=0)
                    for k, v in scores.items()
                ],
                params=[
                    dict(key="tft_revision", value=tft.get("revision", "unavailable")),
                    dict(key="distress_version", value=distress["version"]),
                    *[
                        dict(key="sentiment_" + k, value=v)
                        for k, v in news.get("revisions", {}).items()
                    ],
                    dict(key="market_revision", value=risk["revision"]),
                    dict(
                        key="panel_revision", value=panel.get("revision", "unavailable")
                    ),
                    dict(key="panel_active", value=panel.get("active", "unavailable")),
                    dict(key="mode", value="saved experiment metrics"),
                ],
            ),
        )
    except Exception:
        post(
            "runs/update",
            dict(run_id=run, status="FAILED", end_time=int(time.time() * 1000)),
        )
        raise
    post(
        "runs/update",
        dict(run_id=run, status="FINISHED", end_time=int(time.time() * 1000)),
    )
    return dict(run_id=run, metrics=len(scores))


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/run/{operation}")
def run(operation: str, authorization: str = Header(default="")):
    if not secrets.compare_digest(
        "Bearer " + os.environ["INTERNAL_TOKEN"], authorization
    ):
        raise HTTPException(401)
    if operation in ("accounts", "dividends", "quality", "registry"):
        from . import filings, dividends, operations, registry

        return {
            "accounts": lambda: filings.collect(10),
            "dividends": lambda: dividends.collect(15),
            "quality": operations.quality,
            "registry": registry.collect,
        }[operation]()
    if operation == "relations":
        from .relations import sync as sync_relations

        return sync_relations()
    if operation == "headlines":
        from .intelligence import headlines

        return {"received": headlines()}
    if operation == "validate":
        return dict(documents=len(validate()), statements=len(rows))
    if operation == "sources":
        return sync()
    if operation == "track":
        return track()
    if operation == "publish":
        with lock:
            return publish()
    raise HTTPException(404)
