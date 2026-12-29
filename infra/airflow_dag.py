"""Airflow 2.10+, installed separately. Set FINAGENT_HOME on the worker."""

from datetime import datetime, timezone

from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG(
    "finagent_refresh",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="30 5 * * 1-5",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2},
) as dag:

    def step(name, module):
        return BashOperator(
            task_id=name,
            bash_command='cd "${FINAGENT_HOME:?}" && .venv/bin/python -m ' + module,
        )

    fns = step("gir_bo", "finagent.fns")
    sources = step("external_snapshots", "finagent.sources")
    index = step("reports", "finagent.search")
    publish = step("snapshot", "finagent.publish")
    [fns, index, sources] >> publish
