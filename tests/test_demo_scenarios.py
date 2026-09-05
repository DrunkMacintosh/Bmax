from datetime import date, timedelta

import pytest

import demo_scenarios as ds
import diary_logic as dl

TODAY = date(2026, 9, 5)


def test_each_route_produces_28_entries():
    for route in ds.ROUTE_MIX:
        entries = ds.build_entries(route, TODAY)
        assert len(entries) == ds.SYNTHETIC_DAYS


def test_entries_are_distinct_consecutive_days_oldest_first():
    entries = ds.build_entries("good", TODAY)
    dates = [e["entry_date"] for e in entries]
    assert dates == sorted(dates)
    assert len(set(dates)) == ds.SYNTHETIC_DAYS
    # Day 1 of a 30-day journey ending today.
    assert dates[0] == TODAY - timedelta(days=ds.JOURNEY_DAYS - 1)


def test_mood_score_always_matches_label():
    for route in ds.ROUTE_MIX:
        for entry in ds.build_entries(route, TODAY):
            assert entry["mood_score"] == dl.label_to_score(entry["label"])


def test_minority_mood_is_spread_not_clumped():
    # A believable arc, not 22 happy days followed by 6 sad ones.
    labels = [e["label"] for e in ds.build_entries("good", TODAY)]
    first_sad = labels.index("Sad")
    assert first_sad < 10, "sad days should start early, not all bunch at the end"


def test_unknown_route_rejected():
    with pytest.raises(ValueError):
        ds.build_entries("nonsense", TODAY)


def test_build_answers_returns_20_in_range():
    for route in ds.ROUTE_MIX:
        answers = ds.build_answers(route)
        assert sorted(answers) == sorted(f"q{i}" for i in range(1, 21))
        assert all(0 <= v <= 5 for v in answers.values())


@pytest.mark.parametrize("route,photos,expected_band", [
    ("good",  [("Sad", -1), ("Sad", -1)],     "positive"),
    ("hard",  [("Happy", 1), ("Happy", 1)],   "attention"),
    ("mixed", [("Happy", 1), ("Happy", 1)],   "mixed"),
    ("mixed", [("Sad", -1), ("Sad", -1)],     "mixed"),
])
def test_route_band_survives_two_opposite_photos(route, photos, expected_band):
    """The judge's two real photos must never flip the outcome their route promised."""
    entries = ds.build_entries(route, TODAY)
    for offset, (label, score) in enumerate(photos):
        entries.append({
            "entry_date": TODAY - timedelta(days=1 - offset),
            "label": label,
            "mood_score": score,
        })
    summary = dl.build_summary(entries)
    assert summary["days_logged"] == ds.JOURNEY_DAYS
    assert summary["band"] == expected_band
