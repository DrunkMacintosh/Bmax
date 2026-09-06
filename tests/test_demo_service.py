from datetime import date

import numpy as np
import pytest

import demo_service as svc
import rules
import demo_scenarios as ds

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


def test_parse_answers_rejects_q2_above_its_own_max():
    # q2's FEATURE_CONFIG max is 4, unlike the other 19 fields whose max is
    # 5. A blanket 0-5 range would wrongly accept this out-of-range value.
    bad = dict(GOOD_ANSWERS, q2=5)
    with pytest.raises(ValueError):
        svc.parse_answers(bad)


def test_parse_answers_accepts_q2_at_its_own_max():
    ok = dict(GOOD_ANSWERS, q2=4)
    out = svc.parse_answers(ok)
    assert out["q2"] == 4.0


def test_parse_answers_accepts_five_for_a_max_five_field():
    # q1's FEATURE_CONFIG max is 5, so 5 must still be accepted for it.
    ok = dict(GOOD_ANSWERS, q1=5)
    out = svc.parse_answers(ok)
    assert out["q1"] == 5.0


class FakeStressModel:
    """Always predicts index 1 -> "Stress level 1"."""

    def predict_proba(self, x):
        return np.array([[0.2, 0.7, 0.1]])


STRESS_LABELS = ["Normal", "Stress level 1", "Stress level 2"]


def _normalize(payload):
    return np.array([[float(payload[f"q{i}"]) for i in range(1, 21)]], dtype=np.float32)


def _result_for(route):
    entries = ds.build_entries(route, date(2026, 9, 5))
    answers = svc.parse_answers(ds.build_answers(route))
    return svc.build_demo_result(
        FakeStressModel(), _normalize, STRESS_LABELS, rules.combine_rule, entries, answers,
    )


def test_build_demo_result_shape():
    out = _result_for("good")
    assert set(out) == {"stress", "summary", "combined", "representative"}
    assert set(out["stress"]) == {
        "label", "confidence", "color", "icon", "analysis", "recommendations",
    }


def test_build_demo_result_uses_model_prediction():
    out = _result_for("good")
    assert out["stress"]["label"] == "Stress level 1"
    assert out["stress"]["confidence"] == 70.0
    # Pin the real (color, icon, analysis) values from rules.survey_analysis
    # for "Stress level 1" so a reordered unpack in build_demo_result (e.g.
    # `icon, color, analysis = survey_analysis(...)`) fails this test instead
    # of silently swapping color/icon while keeping the dict's key set intact.
    assert out["stress"]["color"] == "yellow"
    assert out["stress"]["icon"] == "🙂"
    assert out["stress"]["analysis"] == (
        "Mô hình khảo sát ghi nhận một số dấu hiệu căng thẳng. Bạn nên điều "
        "chỉnh nhịp học và nghỉ ngơi sớm để tránh tăng áp lực."
    )


def test_build_demo_result_representative_follows_route():
    assert _result_for("good")["representative"] == "Happy"
    assert _result_for("hard")["representative"] == "Sad"
    assert _result_for("mixed")["representative"] == "Neutral"


def test_build_demo_result_combined_is_never_undetermined():
    for route in ds.ROUTE_MIX:
        assert _result_for(route)["combined"]["level"] != "Chưa xác định"
