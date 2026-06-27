from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, insert, select
from sqlalchemy.engine import Engine

from db import users


def username_exists(engine: Engine, username) -> bool:
    stmt = select(func.count()).select_from(users).where(users.c.username == username)
    with engine.connect() as conn:
        return conn.execute(stmt).scalar() > 0


def create_user(engine: Engine, username, password_hash, created_at=None) -> None:
    moment = created_at or datetime.now(timezone.utc)
    with engine.begin() as conn:
        conn.execute(insert(users).values(
            username=username,
            password_hash=password_hash,
            created_at=moment,
        ))


def get_user(engine: Engine, username) -> dict | None:
    stmt = select(
        users.c.username,
        users.c.password_hash,
    ).where(users.c.username == username).limit(1)
    with engine.connect() as conn:
        row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None
