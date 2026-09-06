from datetime import date, timedelta

import pytest

import demo_scenarios as ds
import diary_logic as dl
from stress import FEATURE_CONFIG

TODAY = date(2026, 9, 5)

FIELD_RANGE = {item["name"]: (item["min"], item["max"]) for item in FEATURE_CONFIG}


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


def test_month_does_not_draw_a_sawtooth():
    """A judge should see a lived-in month, not obviously generated data.

    An evenly spread 50/50 month alternates every single day, which draws a
    perfect zigzag on the mood chart. Real moods come in runs, so require some
    consecutive repeats.
    """
    for route in ds.ROUTE_MIX:
        scores = [e["mood_score"] for e in ds.build_entries(route, TODAY)]
        repeats = sum(1 for a, b in zip(scores, scores[1:]) if a == b)
        assert repeats >= 4, f"{route!r} alternates too regularly to look real"


def test_month_uses_all_three_moods():
    # Neutral days are what keep the line off the +1/-1 rails.
    for route in ds.ROUTE_MIX:
        labels = {e["label"] for e in ds.build_entries(route, TODAY)}
        assert labels == {"Happy", "Neutral", "Sad"}


def test_month_is_identical_on_every_call():
    # The ordering is seeded, not random: the demo must not look different
    # each time a judge runs it, and the tests must not be flaky.
    first = [e["label"] for e in ds.build_entries("mixed", TODAY)]
    second = [e["label"] for e in ds.build_entries("mixed", TODAY)]
    assert first == second


def test_mood_counts_match_the_route_mix():
    for route, (happy, neutral, sad) in ds.ROUTE_MIX.items():
        labels = [e["label"] for e in ds.build_entries(route, TODAY)]
        assert labels.count("Happy") == happy
        assert labels.count("Neutral") == neutral
        assert labels.count("Sad") == sad


def test_unknown_route_rejected():
    with pytest.raises(ValueError):
        ds.build_entries("nonsense", TODAY)


def test_build_answers_returns_20_in_range():
    for route in ds.ROUTE_MIX:
        answers = ds.build_answers(route)
        assert sorted(answers) == sorted(f"q{i}" for i in range(1, 21))
        assert all(0 <= v <= 5 for v in answers.values())


def test_build_answers_respects_each_fields_own_range():
    """FEATURE_CONFIG does not give every field the same range (q2 caps at 4,
    not 5). build_answers must clamp into each field's own min/max, not a
    blanket 0-5 -- otherwise a route can emit a value the field cannot hold
    and the rendered slider silently disagrees with the stored answer."""
    for route in ds.ROUTE_MIX:
        answers = ds.build_answers(route)
        for name, value in answers.items():
            field_min, field_max = FIELD_RANGE[name]
            assert field_min <= value <= field_max, (
                f"route={route!r} {name}={value} outside its own range "
                f"[{field_min}, {field_max}]"
            )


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
