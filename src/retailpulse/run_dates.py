"""Helpers for resolving deterministic dates from Airflow 3 task contexts."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any


def resolve_batch_date(context: Mapping[str, Any]) -> date:
    """Resolve the date used to identify a batch for a scheduled or manual run.

    Scheduled runs normally provide ``logical_date``. Airflow 3 manual runs
    triggered without an explicit logical date may omit that context key; for
    those runs, ``dag_run.run_after`` is a stable timestamp for the DagRun and
    therefore keeps a task retry on the same batch date.
    """
    run_timestamp = context.get("logical_date")

    if run_timestamp is None:
        dag_run = context.get("dag_run")
        run_timestamp = getattr(dag_run, "run_after", None)

    if run_timestamp is None:
        raise ValueError(
            "Cannot determine a batch date: this DagRun has neither "
            "logical_date nor dag_run.run_after. Trigger a time-based DagRun "
            "or provide a logical date."
        )

    if not isinstance(run_timestamp, datetime):
        raise TypeError(
            "Expected logical_date or dag_run.run_after to be a datetime, "
            f"received {type(run_timestamp).__name__}."
        )

    return run_timestamp.date()
