from __future__ import annotations

import os
from functools import lru_cache

from sqlalchemy import (
    Column, Date, DateTime, Float, Integer, MetaData, SmallInteger, String, Table, func,
)
from sqlalchemy.engine import Engine, create_engine

metadata = MetaData()

emotion_entries = Table(
    "emotion_entries", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_key", String(120), nullable=False, index=True),
    Column("label", String(20), nullable=False),
    Column("mood_score", SmallInteger, nullable=False),
    Column("confidence", Float, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("entry_date", Date, nullable=False, index=True),
)

diary_surveys = Table(
    "diary_surveys", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_key", String(120), nullable=False, index=True),
    Column("taken_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("stress_label", String(40), nullable=False),
    Column("stress_confidence", Float, nullable=False),
)

users = Table(
    "users", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(120), nullable=False, unique=True, index=True),
    Column("password_hash", String(255), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


def normalize_db_url(url: str) -> str:
    """Render/Supabase sometimes hand out the legacy ``postgres://`` scheme that
    SQLAlchemy 2.x rejects; upgrade it to ``postgresql://``."""
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def init_db(engine: Engine) -> None:
    metadata.create_all(engine)


def create_engine_from_env() -> Engine:
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        raise RuntimeError(
            "DATABASE_URL is not set. Point it at the Supabase Postgres connection string."
        )
    return create_engine(normalize_db_url(raw), pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    engine = create_engine_from_env()
    init_db(engine)
    return engine
