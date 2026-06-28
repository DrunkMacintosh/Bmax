from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, insert, select
from sqlalchemy.engine import Engine

from db import diary_surveys, emotion_entries


def insert_entry(engine: Engine, user_key, label, mood_score, confidence, created_at=None) -> None:
    moment = created_at or datetime.now(timezone.utc)
    with engine.begin() as conn:
        conn.execute(insert(emotion_entries).values(
            user_key=user_key,
            label=label,
            mood_score=mood_score,
            confidence=confidence,
            created_at=moment,
            entry_date=moment.date(),
        ))


def fetch_window_entries(engine: Engine, user_key, today=None, window_days=30) -> list[dict]:
    anchor = today or datetime.now(timezone.utc).date()
    start = anchor - timedelta(days=window_days - 1)
    stmt = (
        select(
            emotion_entries.c.entry_date,
            emotion_entries.c.label,
            emotion_entries.c.mood_score,
            emotion_entries.c.confidence,
        )
        .where(emotion_entries.c.user_key == user_key)
        .where(emotion_entries.c.entry_date >= start)
        .order_by(emotion_entries.c.entry_date.asc(), emotion_entries.c.id.asc())
    )
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(stmt).mappings().all()]


def first_checkin_date(engine: Engine, user_key) -> date | None:
    stmt = select(func.min(emotion_entries.c.entry_date)).where(
        emotion_entries.c.user_key == user_key
    )
    with engine.connect() as conn:
        return conn.execute(stmt).scalar()


def count_logged_days(engine: Engine, user_key) -> int:
    """Number of distinct calendar days the user has checked in (all-time)."""
    stmt = select(func.count(func.distinct(emotion_entries.c.entry_date))).where(
        emotion_entries.c.user_key == user_key
    )
    with engine.connect() as conn:
        return conn.execute(stmt).scalar() or 0


def has_survey(engine: Engine, user_key) -> bool:
    stmt = select(func.count()).select_from(diary_surveys).where(
        diary_surveys.c.user_key == user_key
    )
    with engine.connect() as conn:
        return conn.execute(stmt).scalar() > 0


def save_survey(engine: Engine, user_key, stress_label, stress_confidence, taken_at=None) -> None:
    moment = taken_at or datetime.now(timezone.utc)
    with engine.begin() as conn:
        conn.execute(insert(diary_surveys).values(
            user_key=user_key,
            stress_label=stress_label,
            stress_confidence=stress_confidence,
            taken_at=moment,
        ))


def fetch_survey(engine: Engine, user_key) -> dict | None:
    stmt = (
        select(
            diary_surveys.c.stress_label,
            diary_surveys.c.stress_confidence,
            diary_surveys.c.taken_at,
        )
        .where(diary_surveys.c.user_key == user_key)
        .order_by(diary_surveys.c.taken_at.desc(), diary_surveys.c.id.desc())
        .limit(1)
    )
    with engine.connect() as conn:
        row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None
