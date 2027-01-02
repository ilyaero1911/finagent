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

with DAG(
    "finagent_coverage",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="17 * * * *",
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 1,
        "retry_delay": timedelta(minutes=2),
        "execution_timeout": timedelta(minutes=10),
    },
) as coverage:
    accounts = PythonOperator(
        task_id="accounts", python_callable=dispatch, op_args=["accounts"]
    )
    dividends = PythonOperator(
        task_id="dividends", python_callable=dispatch, op_args=["dividends"]
    )
    quality = PythonOperator(
        task_id="quality",
        python_callable=dispatch,
        op_args=["quality"],
        trigger_rule="all_done",
    )
    headlines = PythonOperator(
        task_id="headlines", python_callable=dispatch, op_args=["headlines"]
    )
    links = PythonOperator(
        task_id="relations", python_callable=dispatch, op_args=["relations"]
    )
    [accounts, dividends, headlines, links] >> quality

with DAG(
    "finagent_registry",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="25 4 * * 1",
    catchup=False,
    max_active_runs=1,
) as registry:
    PythonOperator(task_id="registry", python_callable=dispatch, op_args=["registry"])
