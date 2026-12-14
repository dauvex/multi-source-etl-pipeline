"""Airflow DAG. Import-guarded so the repo still works without Airflow installed."""
from __future__ import annotations

from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.bash import BashOperator
except ModuleNotFoundError:  # local demo / tests
    DAG = None

if DAG is not None:  # pragma: no cover - requires Airflow
    default_args = {"retries": 2, "retry_delay": timedelta(minutes=5)}

    with DAG(
        dag_id="product_price_daily",
        description="Land storefront CSV + partner feed, model, gate, publish",
        schedule="0 4 * * *",
        start_date=datetime(2026, 1, 1),
        catchup=False,
        default_args=default_args,
        tags=["etl", "daily"],
    ) as dag:
        run_pipeline = BashOperator(
            task_id="run_pipeline",
            bash_command="cd /opt/etl && python -m scripts.run_local",
        )
else:
    dag = None
