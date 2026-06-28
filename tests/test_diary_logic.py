from datetime import date

import pytest

import diary_logic as dl


def _entry(d, label, score):
    return {"entry_date": d, "label": label, "mood_score": score}


def test_normalize_user_key_trims_and_lowercases():
    assert dl.normalize_user_key("  Lan ") == "lan"


def test_normalize_user_key_rejects_empty():
    with pytest.raises(ValueError):
        dl.normalize_user_key("   ")


def test_normalize_user_key_rejects_overlong():
    with pytest.raises(ValueError):
        dl.normalize_user_key("x" * 121)


def test_label_to_score():
    assert dl.label_to_score("Happy") == 1
    assert dl.label_to_score("Neutral") == 0
    assert dl.label_to_score("Sad") == -1


def test_label_to_score_rejects_unknown():
    with pytest.raises(ValueError):
        dl.label_to_score("Angry")


def test_daily_values_averages_same_day():
    entries = [
        _entry(date(2026, 6, 27), "Happy", 1),
        _entry(date(2026, 6, 27), "Sad", -1),
        _entry(date(2026, 6, 28), "Neutral", 0),
    ]
    daily = dl.daily_values(entries)
    assert daily[date(2026, 6, 27)] == 0.0
    assert daily[date(2026, 6, 28)] == 0.0


def test_overall_average_is_mean_of_daily_values():
    daily = {date(2026, 6, 27): 1.0, date(2026, 6, 28): 0.0, date(2026, 6, 29): -1.0}
    assert dl.overall_average(daily) == 0.0
    assert dl.overall_average({}) is None


def test_average_band_thresholds():
    assert dl.average_band(0.5) == "positive"
    assert dl.average_band(-0.5) == "attention"
    assert dl.average_band(0.1) == "mixed"
    assert dl.average_band(None) == "none"


def test_representative_emotion():
    assert dl.representative_emotion(0.4) == "Happy"
    assert dl.representative_emotion(-0.4) == "Sad"
    assert dl.representative_emotion(0.0) == "Neutral"
    assert dl.representative_emotion(None) == "Neutral"


def test_frequency_breakdown_has_all_keys():
    entries = [_entry(date(2026, 6, 27), "Happy", 1), _entry(date(2026, 6, 27), "Happy", 1)]
    assert dl.frequency_breakdown(entries) == {"Happy": 2, "Neutral": 0, "Sad": 0}


def test_trend_series_sorted():
    daily = {date(2026, 6, 28): 0.0, date(2026, 6, 27): 1.0}
    series = dl.trend_series(daily)
    assert [p["date"] for p in series] == ["2026-06-27", "2026-06-28"]


def test_build_summary_empty():
    s = dl.build_summary([])
    assert s["average"] is None
    assert s["band"] == "none"
    assert s["representative"] == "Neutral"
    assert s["breakdown"] == {"Happy": 0, "Neutral": 0, "Sad": 0}
    assert s["total_entries"] == 0
    assert s["days_logged"] == 0
    assert s["trend"] == []


def test_build_summary_populated():
    entries = [
        _entry(date(2026, 6, 27), "Happy", 1),
        _entry(date(2026, 6, 28), "Happy", 1),
    ]
    s = dl.build_summary(entries)
    assert s["average"] == 1.0
    assert s["band"] == "positive"
    assert s["representative"] == "Happy"
    assert s["total_entries"] == 2
    assert s["days_logged"] == 2


def test_days_until_survey_hybrid():
    first = date(2026, 6, 1)
    assert dl.days_until_survey(first, date(2026, 6, 1), 0) == 30
    # 20 calendar days elapsed, 5 logged -> sooner path = min(10, 25) = 10
    assert dl.days_until_survey(first, date(2026, 6, 21), 5) == 10
    # 30 calendar days elapsed -> unlocked
    assert dl.days_until_survey(first, date(2026, 7, 1), 5) == 0
    # finished 30 logged days after only 10 calendar days -> unlocked (count path)
    assert dl.days_until_survey(first, date(2026, 6, 11), 30) == 0
    # no entries yet
    assert dl.days_until_survey(None, date(2026, 7, 1), 0) == 30


def test_compute_state_hybrid():
    today = date(2026, 7, 1)
    assert dl.compute_state(None, False, today, 0) == "NEW"
    assert dl.compute_state(date(2026, 6, 20), False, today, 11) == "COLLECTING"
    # calendar path: exactly 30 days since first check-in
    assert dl.compute_state(date(2026, 6, 1), False, today, 5) == "SURVEY_READY"
    # count path: finished 30 logged days in only 11 calendar days
    assert dl.compute_state(date(2026, 6, 20), False, today, 30) == "SURVEY_READY"
    # survey row always wins
    assert dl.compute_state(date(2026, 6, 20), True, today, 5) == "COMPLETE"
