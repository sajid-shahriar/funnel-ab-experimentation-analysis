"""Central configuration and database connection utilities."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional fallback
    load_dotenv = None


BASE_DIR = Path(__file__).resolve().parent.parent
FUNNEL_STEPS = ("page_view", "add_to_cart", "checkout", "purchase")
DEVICE_TYPES = ("mobile", "desktop", "tablet")
TRAFFIC_CHANNELS = ("organic", "direct", "paid", "social", "email", "referral")


def _load_env_file(env_path: Path) -> None:
    """Load key=value pairs from .env if present without overwriting env vars."""
    if not env_path.exists():
        return
    if load_dotenv is not None:
        load_dotenv(dotenv_path=env_path, override=False)
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class PipelineConfig:
    """Immutable configuration for the funnel and experimentation pipeline."""

    base_dir: Path = BASE_DIR
    raw_dir: Path = BASE_DIR / "data" / "raw"
    raw_clickstream_dir: Path = BASE_DIR / "data" / "raw" / "transaction-clickstream"
    raw_ab_dir: Path = BASE_DIR / "data" / "raw" / "ab-data"
    processed_dir: Path = BASE_DIR / "data" / "processed"
    sql_path: Path = BASE_DIR / "sql" / "funnel_analysis.sql"
    decision_memo_path: Path = BASE_DIR / "DECISION_MEMO.md"
    database_url: str = ""
    random_seed: int = 42
    srm_alpha: float = 0.01
    alpha: float = 0.05
    min_practical_lift: float = 0.05
    target_power: float = 0.80

    @classmethod
    def from_env(cls, base_dir: Path | None = None) -> "PipelineConfig":
        """Create configuration from environment variables and optional .env file."""
        root = base_dir or BASE_DIR
        _load_env_file(root / ".env")
        raw = root / "data" / "raw"
        processed = root / "data" / "processed"
        default_sqlite = f"sqlite:///{processed / 'funnel_ab.db'}"
        return cls(
            base_dir=root,
            raw_dir=raw,
            raw_clickstream_dir=raw / "transaction-clickstream",
            raw_ab_dir=raw / "ab-data",
            processed_dir=processed,
            sql_path=root / "sql" / "funnel_analysis.sql",
            decision_memo_path=root / "DECISION_MEMO.md",
            database_url=os.getenv("DATABASE_URL", default_sqlite),
            random_seed=int(os.getenv("RANDOM_SEED", "42")),
            srm_alpha=float(os.getenv("SRM_ALPHA", "0.01")),
            alpha=float(os.getenv("ALPHA", "0.05")),
            min_practical_lift=float(os.getenv("MIN_PRACTICAL_LIFT", "0.05")),
            target_power=float(os.getenv("TARGET_POWER", "0.80")),
        )


DbConnection = Union[Engine, sqlite3.Connection]


def get_db_engine(
    database_url: str | None = None,
    fallback_sqlite_path: Path | None = None,
) -> Engine:
    """Return a SQLAlchemy Engine for PostgreSQL or SQLite, falling back to SQLite if unreachable."""
    cfg = PipelineConfig.from_env()
    url = database_url or cfg.database_url
    sqlite_fallback = fallback_sqlite_path or (cfg.processed_dir / "funnel_ab.db")
    sqlite_fallback.parent.mkdir(parents=True, exist_ok=True)

    if url.startswith("sqlite:///"):
        db_file = Path(url.replace("sqlite:///", "", 1))
        if db_file != Path(":memory:"):
            db_file.parent.mkdir(parents=True, exist_ok=True)
        return create_engine(url, future=True)

    try:
        engine = create_engine(url, future=True, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return engine
    except Exception:
        return create_engine(f"sqlite:///{sqlite_fallback}", future=True)
