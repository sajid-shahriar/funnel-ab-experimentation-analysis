"""SQL-backed funnel aggregation and bottleneck flagging across PostgreSQL and SQLite."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.config import DbConnection, PipelineConfig


@dataclass
class FunnelResults:
    """Container for overall, segmented funnel tables, and worst drop-off bottlenecks."""

    overall: pd.DataFrame
    by_device: pd.DataFrame
    by_channel: pd.DataFrame
    bottlenecks: pd.DataFrame


def parse_named_queries(sql_path: Path) -> dict[str, str]:
    """Parse named SQL statements marked with `-- QUERY: <name>` from a SQL file."""
    content = sql_path.read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*QUERY:\s*(\w+)\s*\n(.*?)(?=--\s*QUERY:\s*\w+|\Z)", re.DOTALL)
    queries: dict[str, str] = {}
    for name, body in pattern.findall(content):
        sql = body.strip().rstrip(";")
        if sql:
            queries[name] = sql
    if not queries:
        raise ValueError(f"No named queries found in {sql_path}")
    return queries


def _read_sql(sql: str, conn: DbConnection) -> pd.DataFrame:
    """Execute a SQL SELECT statement cleanly on either SQLAlchemy Engine or sqlite3.Connection."""
    if isinstance(conn, Engine):
        with conn.connect() as cx:
            return pd.read_sql_query(text(sql), cx)
    if isinstance(conn, sqlite3.Connection):
        return pd.read_sql_query(sql, conn)
    raise TypeError(f"Unsupported database connection type: {type(conn)}")


def flag_worst_bottlenecks(funnel_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Flag the single worst drop-off transition (`step_order > 1`) per segment."""
    df = funnel_df.copy()
    df["is_worst_bottleneck"] = False

    transitions = df[df["step_order"] > 1].copy()
    if transitions.empty:
        return df, pd.DataFrame(
            columns=[
                "segment_type",
                "segment_value",
                "transition",
                "from_users",
                "to_users",
                "step_conversion_rate",
                "dropoff_rate",
            ]
        )

    worst_indices = (
        transitions.sort_values(["dropoff_rate", "step_order"], ascending=[False, True])
        .groupby(["segment_type", "segment_value"], sort=False)
        .head(1)
        .index
    )
    df.loc[worst_indices, "is_worst_bottleneck"] = True

    worst_rows = df.loc[worst_indices].copy()
    worst_rows["transition"] = (
        worst_rows["prev_step_name"].astype(str) + " -> " + worst_rows["step_name"].astype(str)
    )
    worst_rows["from_users"] = worst_rows["prev_step_users"].astype(int)
    worst_rows["to_users"] = worst_rows["users"].astype(int)

    summary = worst_rows[
        [
            "segment_type",
            "segment_value",
            "transition",
            "from_users",
            "to_users",
            "step_conversion_rate",
            "dropoff_rate",
        ]
    ].reset_index(drop=True)
    return df, summary


def run_funnel_analysis(
    conn: DbConnection,
    sql_path: Path | None = None,
) -> FunnelResults:
    """Execute SQL funnel queries on PostgreSQL or SQLite and flag worst bottlenecks."""
    cfg = PipelineConfig.from_env()
    target_sql = sql_path or cfg.sql_path
    queries = parse_named_queries(target_sql)

    overall_raw = _read_sql(queries["overall_funnel"], conn)
    device_raw = _read_sql(queries["device_funnel"], conn)
    channel_raw = _read_sql(queries["channel_funnel"], conn)

    overall_df, overall_bn = flag_worst_bottlenecks(overall_raw)
    device_df, device_bn = flag_worst_bottlenecks(device_raw)
    channel_df, channel_bn = flag_worst_bottlenecks(channel_raw)

    bottlenecks = pd.concat([overall_bn, device_bn, channel_bn], ignore_index=True)
    return FunnelResults(
        overall=overall_df,
        by_device=device_df,
        by_channel=channel_df,
        bottlenecks=bottlenecks,
    )
