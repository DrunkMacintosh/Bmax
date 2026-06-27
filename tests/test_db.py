from datetime import datetime, timezone

from sqlalchemy import create_engine, insert, select

import db


def test_normalize_db_url_upgrades_postgres_scheme():
    assert db.normalize_db_url("postgres://u:p@h:5432/x") == "postgresql://u:p@h:5432/x"
    assert db.normalize_db_url("postgresql://u:p@h/x") == "postgresql://u:p@h/x"
    assert db.normalize_db_url("sqlite:///:memory:") == "sqlite:///:memory:"


def test_init_db_creates_tables_with_expected_columns():
    engine = create_engine("sqlite://")
    db.init_db(engine)
    assert set(db.emotion_entries.c.keys()) >= {
        "id", "user_key", "label", "mood_score", "confidence", "created_at", "entry_date",
    }
    assert set(db.diary_surveys.c.keys()) >= {
        "id", "user_key", "taken_at", "stress_label", "stress_confidence",
    }


def test_emotion_entries_roundtrip_on_sqlite():
    engine = create_engine("sqlite://")
    db.init_db(engine)
    with engine.begin() as conn:
        conn.execute(insert(db.emotion_entries).values(
            user_key="lan", label="Happy", mood_score=1, confidence=88.0,
            created_at=datetime.now(timezone.utc), entry_date=datetime(2026, 6, 27).date(),
        ))
        rows = conn.execute(select(db.emotion_entries)).mappings().all()
    assert rows[0]["user_key"] == "lan"
    assert rows[0]["mood_score"] == 1
