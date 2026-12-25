"""SQLite database engine, session management, and lightweight migrations."""

from __future__ import annotations

import logging
import shutil
import sqlite3
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger("sentinellab.db")


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _configure_sqlite_engine(db_path: Path) -> Engine:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{db_path.as_posix()}"
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": 30},
        pool_pre_ping=True,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.close()

    return engine


engine: Engine = _configure_sqlite_engine(settings.resolved_db_path)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _run_migrations(target_engine: Engine) -> None:
    """Apply versioned idempotent SQLite migrations."""
    migrations: list[tuple[str, str, list[str]]] = [
        (
            "001_initial_schema",
            "Create initial SentinelLab schema and indexes",
            [],  # Handled by Base.metadata.create_all
        ),
        (
            "002_security_event_indexes",
            "Ensure composite indexes for event filtering and analytics",
            [
                "CREATE INDEX IF NOT EXISTS ix_security_events_status_sev ON security_events(status, severity)",
                "CREATE INDEX IF NOT EXISTS ix_security_events_source_ts ON security_events(source, timestamp)",
                "CREATE INDEX IF NOT EXISTS ix_sensor_readings_dev_ts ON sensor_readings(device_id, recorded_at)",
                "CREATE INDEX IF NOT EXISTS ix_device_obs_dev_ts ON device_observations(device_id, observed_at)",
            ],
        ),
    ]

    with target_engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )
                """
            )
        )
        applied = {
            row[0]
            for row in conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        }
        for version, description, statements in migrations:
            if version in applied:
                continue
            for stmt in statements:
                conn.execute(text(stmt))
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (version, description, applied_at) "
                    "VALUES (:version, :description, :applied_at)"
                ),
                {
                    "version": version,
                    "description": description,
                    "applied_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            logger.info("Applied database migration %s: %s", version, description)


def init_database(target_engine: Engine | None = None) -> None:
    """Create tables and apply versioned migrations."""
    from app.models import entities  # noqa: F401

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    _run_migrations(eng)


def backup_database(destination_dir: Path | None = None) -> Path:
    """Create a safe online SQLite backup copy."""
    src_path = settings.resolved_db_path
    dest_dir = destination_dir or settings.backups_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest_path = dest_dir / f"sentinellab_backup_{stamp}.db"

    if src_path.exists():
        # Use SQLite online backup API to stay consistent even under WAL mode.
        with sqlite3.connect(str(src_path)) as src_conn:
            with sqlite3.connect(str(dest_path)) as dst_conn:
                src_conn.backup(dst_conn)
    else:
        shutil.copy2(src_path, dest_path)

    logger.info("Database backed up to %s", dest_path)
    return dest_path
