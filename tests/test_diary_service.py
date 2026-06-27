import io
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from PIL import Image

import diary_repository as repo
import diary_service as svc
import rules


class FakeEmotionModel:
    def __init__(self, label="Happy", confidence=90.0):
        self._label, self._confidence = label, confidence

    def predict(self, image):
        return {"label": self._label, "confidence": self._confidence, "probs": {}}


class FakeStressModel:
    def predict_proba(self, x):
        return np.array([[0.1, 0.7, 0.2]])  # argmax -> index 1


STRESS_LABELS = ["Normal", "Stress level 1", "Stress level 2"]


def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (255, 0, 0)).save(buf, format="PNG")
    return buf.getvalue()


def _normalize(payload):
    return np.array([[float(payload[f"q{i}"]) for i in range(1, 21)]], dtype=np.float32)


def test_new_user_state_is_new(sqlite_engine):
    payload = svc.get_state_payload(sqlite_engine, "Lan")
    assert payload["state"] == "NEW"
    assert payload["user_key"] == "lan"
    assert payload["result"] is None


def test_checkin_inserts_and_returns_summary(sqlite_engine):
    out = svc.process_checkin(sqlite_engine, FakeEmotionModel("Happy"), "Lan", _png_bytes())
    assert out["today"]["label"] == "Happy"
    assert out["today"]["score"] == 1
    assert out["state"] == "COLLECTING"
    assert out["summary"]["total_entries"] == 1


def test_checkin_rejects_blank_user_key(sqlite_engine):
    with pytest.raises(ValueError):
        svc.process_checkin(sqlite_engine, FakeEmotionModel(), "   ", _png_bytes())


def test_survey_locked_before_30_days(sqlite_engine):
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0)
    answers = {f"q{i}": 1 for i in range(1, 21)}
    with pytest.raises(svc.SurveyNotUnlocked):
        svc.process_survey(
            sqlite_engine, FakeStressModel(), rules.combine_rule, _normalize,
            STRESS_LABELS, "lan", answers,
        )


def test_survey_unlocks_and_builds_result(sqlite_engine):
    old = datetime.now(timezone.utc) - timedelta(days=35)
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=old)
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0)
    answers = {f"q{i}": 1 for i in range(1, 21)}
    out = svc.process_survey(
        sqlite_engine, FakeStressModel(), rules.combine_rule, _normalize,
        STRESS_LABELS, "lan", answers,
    )
    assert out["result"]["stress"]["label"] == "Stress level 1"
    assert out["result"]["combined"]["level"].startswith("Mức III ")  # SL1 + Happy
    assert out["result"]["representative"] == "Happy"
    assert repo.has_survey(sqlite_engine, "lan") is True
