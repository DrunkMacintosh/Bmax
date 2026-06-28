from datetime import datetime, timedelta, timezone

import diary_repository as repo


def _dt(days_ago):
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


def test_insert_and_fetch_window(sqlite_engine):
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(0))
    repo.insert_entry(sqlite_engine, "lan", "Sad", -1, 80.0, created_at=_dt(1))
    repo.insert_entry(sqlite_engine, "lan", "Neutral", 0, 70.0, created_at=_dt(40))  # outside window
    rows = repo.fetch_window_entries(sqlite_engine, "lan")
    assert len(rows) == 2
    assert {r["label"] for r in rows} == {"Happy", "Sad"}


def test_window_isolates_users(sqlite_engine):
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(0))
    repo.insert_entry(sqlite_engine, "minh", "Sad", -1, 90.0, created_at=_dt(0))
    assert len(repo.fetch_window_entries(sqlite_engine, "lan")) == 1


def test_first_checkin_date(sqlite_engine):
    assert repo.first_checkin_date(sqlite_engine, "lan") is None
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(5))
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(2))
    assert repo.first_checkin_date(sqlite_engine, "lan") == _dt(5).date()


def test_count_logged_days_counts_distinct_dates(sqlite_engine):
    assert repo.count_logged_days(sqlite_engine, "lan") == 0
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(0))
    repo.insert_entry(sqlite_engine, "lan", "Sad", -1, 90.0, created_at=_dt(0))  # same day
    repo.insert_entry(sqlite_engine, "lan", "Neutral", 0, 90.0, created_at=_dt(1))
    assert repo.count_logged_days(sqlite_engine, "lan") == 2


def test_survey_save_and_fetch(sqlite_engine):
    assert repo.has_survey(sqlite_engine, "lan") is False
    assert repo.fetch_survey(sqlite_engine, "lan") is None
    repo.save_survey(sqlite_engine, "lan", "Stress level 1", 77.0)
    assert repo.has_survey(sqlite_engine, "lan") is True
    survey = repo.fetch_survey(sqlite_engine, "lan")
    assert survey["stress_label"] == "Stress level 1"
    assert survey["stress_confidence"] == 77.0
