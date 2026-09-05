from datetime import date

import pytest

import demo_service as svc

GOOD_ENTRY = {"entry_date": "2026-09-01", "label": "Happy", "mood_score": 1}
GOOD_ANSWERS = {f"q{i}": 3 for i in range(1, 21)}


def test_parse_entries_returns_parsed_date_and_label():
    out = svc.parse_entries([GOOD_ENTRY])
    assert out == [{"entry_date": date(2026, 9, 1), "label": "Happy", "mood_score": 1}]


def test_parse_entries_derives_mood_score_ignoring_client_value():
    # A client claiming Sad is worth +99 must not be believed.
    hostile = {"entry_date": "2026-09-01", "label": "Sad", "mood_score": 99}
    assert svc.parse_entries([hostile])[0]["mood_score"] == -1


def test_parse_entries_rejects_empty():
    with pytest.raises(ValueError):
        svc.parse_entries([])


def test_parse_entries_rejects_non_list():
    with pytest.raises(ValueError):
        svc.parse_entries({"nope": True})


def test_parse_entries_rejects_over_cap():
    with pytest.raises(ValueError):
        svc.parse_entries([GOOD_ENTRY] * (svc.MAX_ENTRIES + 1))


def test_parse_entries_rejects_unknown_label():
    with pytest.raises(ValueError):
        svc.parse_entries([{"entry_date": "2026-09-01", "label": "Ecstatic"}])


def test_parse_entries_rejects_bad_date():
    with pytest.raises(ValueError):
        svc.parse_entries([{"entry_date": "not-a-date", "label": "Happy"}])


def test_parse_entries_rejects_missing_date():
    with pytest.raises(ValueError):
        svc.parse_entries([{"label": "Happy"}])


def test_parse_entries_rejects_unhashable_label():
    # JSON arrays/objects decode to list/dict, which are unhashable and must
    # not blow up the `in` check with an unhandled TypeError.
    with pytest.raises(ValueError):
        svc.parse_entries([{"entry_date": "2026-09-01", "label": ["Happy"]}])


def test_parse_entries_rejects_non_string_label():
    with pytest.raises(ValueError):
        svc.parse_entries([{"entry_date": "2026-09-01", "label": 42}])
    with pytest.raises(ValueError):
        svc.parse_entries([{"entry_date": "2026-09-01", "label": None}])


def test_parse_answers_accepts_all_twenty():
    out = svc.parse_answers(GOOD_ANSWERS)
    assert len(out) == 20
    assert out["q1"] == 3.0


def test_parse_answers_rejects_missing_question():
    incomplete = {f"q{i}": 3 for i in range(1, 20)}
    with pytest.raises(ValueError):
        svc.parse_answers(incomplete)


def test_parse_answers_rejects_empty_payload():
    # The silent-zeros bug: a blank survey must not yield a confident verdict.
    with pytest.raises(ValueError):
        svc.parse_answers({})


def test_parse_answers_rejects_out_of_range():
    bad = dict(GOOD_ANSWERS, q7=9)
    with pytest.raises(ValueError):
        svc.parse_answers(bad)


def test_parse_answers_rejects_non_numeric():
    bad = dict(GOOD_ANSWERS, q7="nhiều")
    with pytest.raises(ValueError):
        svc.parse_answers(bad)
