"""Isolated scheduler. It calls a restricted worker, never the Docker daemon."""

from datetime import datetime, timedelta, timezone

from airflow import DAG
from airflow.operators.python import PythonOperator


def dispatch(operation):
    import os

    import requests

    response = requests.post(
        f"https://jobs:8787/run/{operation}",
        headers={"Authorization": "Bearer " + os.environ["INTERNAL_TOKEN"]},
        timeout=(5, 600),
        verify="/ca.crt",
    )
    response.raise_for_status()
    return response.json()


with DAG(
    "finagent_refresh",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="30 5 * * 1-5",
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 1,
        "retry_delay": timedelta(seconds=30),
        "execution_timeout": timedelta(minutes=12),
    },
) as dag:

    def step(name):
        return PythonOperator(task_id=name, python_callable=dispatch, op_args=[name])

    check = step("validate")
    external = step("sources")
    publish = step("publish")
    tracking = step("track")
    check >> [external, publish] >> tracking
