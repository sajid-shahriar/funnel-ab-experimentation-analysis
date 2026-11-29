"""Real Kaggle dataset ingestion, cleaning, hygiene reporting, and DB loading."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.config import FUNNEL_STEPS, DbConnection, PipelineConfig, get_db_engine


@dataclass(frozen=True)
class DataPrepSummary:
    """Audit metrics for Stage 1 clickstream and Stage 2 A/B dataset preparation."""

    clickstream_raw_events: int
    clickstream_raw_sessions: int
    clickstream_clean_events: int
    clickstream_unique_sessions: int
    clickstream_unique_customers: int
    ab_raw_rows: int
    ab_misaligned_removed: int
    ab_duplicates_removed: int
    ab_clean_users: int
    events_source: str
    ab_source: str


def clean_clickstream_data(
    events_raw: pd.DataFrame,
    sessions_raw: pd.DataFrame,
) -> pd.DataFrame:
    """Join transaction-clickstream events with sessions and normalize to canonical schema."""
    required_events = {"event_id", "session_id", "timestamp", "event_type"}
    required_sessions = {"session_id", "customer_id", "device", "source"}

    missing_ev = required_events - set(events_raw.columns)
    if missing_ev:
        raise ValueError(f"events.csv missing required columns: {sorted(missing_ev)}")
    missing_sess = required_sessions - set(sessions_raw.columns)
    if missing_sess:
        raise ValueError(f"sessions.csv missing required columns: {sorted(missing_sess)}")

    ev = events_raw[["event_id", "session_id", "timestamp", "event_type"]].copy()
    sess_cols = ["session_id", "customer_id", "device", "source"]
    if "country" in sessions_raw.columns:
        sess_cols.append("country")
    sess = sessions_raw[sess_cols].drop_duplicates(subset=["session_id"]).copy()

    merged = ev.merge(sess, on="session_id", how="inner")
    merged = merged.rename(
        columns={
            "event_type": "event_name",
            "timestamp": "event_timestamp",
            "device": "device_type",
            "source": "traffic_channel",
        }
    )

    merged["event_name"] = merged["event_name"].astype(str).str.strip().str.lower()
    merged = merged[merged["event_name"].isin(FUNNEL_STEPS)].copy()
    merged = merged.dropna(subset=["session_id", "customer_id", "event_name", "event_timestamp"])

    merged["device_type"] = (
        merged["device_type"].fillna("unknown").astype(str).str.strip().str.lower()
    )
    merged["traffic_channel"] = (
        merged["traffic_channel"].fillna("unknown").astype(str).str.strip().str.lower()
    )
    if "country" not in merged.columns:
        merged["country"] = "unknown"
    else:
        merged["country"] = merged["country"].fillna("unknown").astype(str).str.strip().str.upper()

    merged["event_timestamp"] = pd.to_datetime(
        merged["event_timestamp"], utc=True, errors="coerce"
    ).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    merged = merged.dropna(subset=["event_timestamp"])

    canonical_cols = [
        "event_id",
        "session_id",
        "customer_id",
        "event_name",
        "event_timestamp",
        "device_type",
        "traffic_channel",
        "country",
    ]
    cleaned = merged[canonical_cols].drop_duplicates(subset=["event_id", "session_id"])
    return cleaned.reset_index(drop=True)


def clean_ab_data(ab_raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Clean Kaggle ab_data.csv by removing group/landing_page mismatches and duplicate users."""
    required = {"user_id", "group", "landing_page", "converted"}
    missing = required - set(ab_raw.columns)
    if missing:
        raise ValueError(f"ab_data.csv missing required columns: {sorted(missing)}")

    df = ab_raw.dropna(subset=["user_id", "group", "landing_page", "converted"]).copy()
    df["group"] = df["group"].astype(str).str.strip().str.lower()
    df["landing_page"] = df["landing_page"].astype(str).str.strip().str.lower()

    raw_rows = len(df)
    aligned_mask = ((df["group"] == "control") & (df["landing_page"] == "old_page")) | (
        (df["group"] == "treatment") & (df["landing_page"] == "new_page")
    )
    aligned_df = df[aligned_mask].copy()
    misaligned_removed = raw_rows - len(aligned_df)

    # Sort deterministically by timestamp when present before deduplicating user_id
    if "timestamp" in aligned_df.columns:
        aligned_df = aligned_df.sort_values("timestamp", kind="mergesort")
        aligned_df["assigned_at"] = pd.to_datetime(
            aligned_df["timestamp"], utc=True, errors="coerce"
        ).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        aligned_df["assigned_at"] = "1970-01-01T00:00:00Z"

    before_dedup = len(aligned_df)
    dedup_df = aligned_df.drop_duplicates(subset=["user_id"], keep="first").copy()
    duplicates_removed = before_dedup - len(dedup_df)

    dedup_df = dedup_df.rename(columns={"group": "variant"})
    dedup_df["converted"] = pd.to_numeric(dedup_df["converted"], errors="coerce").fillna(0).astype(int)
    dedup_df["converted"] = (dedup_df["converted"] > 0).astype(int)

    cleaned = dedup_df[["user_id", "variant", "converted", "assigned_at"]].reset_index(drop=True)
    stats = {
        "ab_raw_rows": raw_rows,
        "ab_misaligned_removed": misaligned_removed,
        "ab_duplicates_removed": duplicates_removed,
        "ab_clean_users": len(cleaned),
    }
    return cleaned, stats


def load_real_datasets(
    config: PipelineConfig | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, DataPrepSummary]:
    """Load and clean real Kaggle datasets from data/raw/ and write processed CSVs."""
    cfg = config or PipelineConfig.from_env()

    events_path = cfg.raw_clickstream_dir / "events.csv"
    sessions_path = cfg.raw_clickstream_dir / "sessions.csv"
    ab_path = cfg.raw_ab_dir / "ab_data.csv"

    for required_file in (events_path, sessions_path, ab_path):
        if not required_file.exists():
            raise FileNotFoundError(
                f"Required Kaggle dataset file not found: {required_file}. "
                "Ensure data/raw/transaction-clickstream/ and data/raw/ab-data/ are populated."
            )

    events_raw = pd.read_csv(events_path)
    sessions_raw = pd.read_csv(sessions_path)
    ab_raw = pd.read_csv(ab_path)

    events_df = clean_clickstream_data(events_raw, sessions_raw)
    ab_df, ab_stats = clean_ab_data(ab_raw)

    cfg.processed_dir.mkdir(parents=True, exist_ok=True)
    events_df.to_csv(cfg.processed_dir / "events.csv", index=False)
    ab_df.to_csv(cfg.processed_dir / "ab_assignments.csv", index=False)

    summary = DataPrepSummary(
        clickstream_raw_events=len(events_raw),
        clickstream_raw_sessions=len(sessions_raw),
        clickstream_clean_events=len(events_df),
        clickstream_unique_sessions=int(events_df["session_id"].nunique()),
        clickstream_unique_customers=int(events_df["customer_id"].nunique()),
        ab_raw_rows=ab_stats["ab_raw_rows"],
        ab_misaligned_removed=ab_stats["ab_misaligned_removed"],
        ab_duplicates_removed=ab_stats["ab_duplicates_removed"],
        ab_clean_users=ab_stats["ab_clean_users"],
        events_source=str(cfg.raw_clickstream_dir),
        ab_source=str(ab_path),
    )
    return events_df, ab_df, summary


def _create_indexes(conn: DbConnection) -> None:
    """Create indexes to accelerate funnel SQL queries on both PostgreSQL and SQLite."""
    ddl_statements = [
        "CREATE INDEX IF NOT EXISTS idx_events_event_session ON events (event_name, session_id)",
        "CREATE INDEX IF NOT EXISTS idx_events_device ON events (device_type)",
        "CREATE INDEX IF NOT EXISTS idx_events_channel ON events (traffic_channel)",
        "CREATE INDEX IF NOT EXISTS idx_ab_variant ON ab_assignments (variant)",
    ]
    if isinstance(conn, Engine):
        with conn.begin() as cx:
            for stmt in ddl_statements:
                cx.execute(text(stmt))
    elif isinstance(conn, sqlite3.Connection):
        for stmt in ddl_statements:
            conn.execute(stmt)
        conn.commit()


def load_tables_to_db(
    events_df: pd.DataFrame,
    ab_df: pd.DataFrame,
    conn: DbConnection | None = None,
) -> DbConnection:
    """Write cleaned events and ab_assignments tables into PostgreSQL or SQLite."""
    target = conn or get_db_engine()
    if isinstance(target, (Engine, sqlite3.Connection)):
        events_df.to_sql("events", target, if_exists="replace", index=False, chunksize=10000)
        ab_df.to_sql("ab_assignments", target, if_exists="replace", index=False, chunksize=10000)
        _create_indexes(target)
    else:  # pragma: no cover
        raise TypeError(f"Unsupported database connection type: {type(target)}")
    return target


def prepare_data(
    config: PipelineConfig | None = None,
    conn: DbConnection | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, DataPrepSummary, DbConnection]:
    """End-to-end Stage 1 & 2 data preparation: load, clean, save processed CSVs, and load DB."""
    cfg = config or PipelineConfig.from_env()
    events_df, ab_df, summary = load_real_datasets(cfg)
    active_conn = load_tables_to_db(
        events_df,
        ab_df,
        conn=conn or get_db_engine(cfg.database_url, cfg.processed_dir / "funnel_ab.db"),
    )
    return events_df, ab_df, summary, active_conn
