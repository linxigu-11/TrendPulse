from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Generator

from dotenv import load_dotenv
from sqlmodel import Session, SQLModel, create_engine


def _build_sqlite_url() -> str:
    """
    Build the SQLite database URL from environment variables.

    Environment:
        DATABASE_URL: Optional full SQLAlchemy URL. If set, takes precedence.
        SQLITE_PATH: Optional path to a SQLite file (default: trendpulse.db).
    """

    database_url: str | None = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    sqlite_path: str = os.getenv("SQLITE_PATH", "trendpulse.db")
    return f"sqlite:///{sqlite_path}"


load_dotenv()
engine = create_engine(
    _build_sqlite_url(),
    connect_args={"check_same_thread": False},
)


def _migrate_sqlite() -> None:
    if engine.url.get_backend_name() != "sqlite":
        return
    with engine.connect() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(raw_posts)").fetchall()
        existing = {str(r[1]) for r in rows}
        for name in ("likes", "comments", "views"):
            if name in existing:
                continue
            conn.exec_driver_sql(f"ALTER TABLE raw_posts ADD COLUMN {name} INTEGER")

        if "has_transcript" not in existing:
            conn.exec_driver_sql("ALTER TABLE raw_posts ADD COLUMN has_transcript BOOLEAN DEFAULT 0")
        conn.commit()


def init_db() -> None:
    """
    Create database tables.

    Call this once on application startup.
    """

    SQLModel.metadata.create_all(engine)
    _migrate_sqlite()


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Provide a SQLModel Session via context manager.
    """

    with Session(engine) as session:
        yield session

