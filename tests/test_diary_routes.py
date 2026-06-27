import io
from datetime import datetime, timedelta, timezone

import numpy as np
from flask import Flask
from PIL import Image

import diary_repository as repo
import rules
from diary_routes import create_diary_blueprint


class FakeEmotionModel:
    available = True

    def predict(self, image):
        return {"label": "Happy", "confidence": 91.0, "probs": {}}


class FakeStressModel:
    def predict_proba(self, x):
        return np.array([[0.2, 0.7, 0.1]])  # -> Stress level 1


STRESS_LABELS = ["Normal", "Stress level 1", "Stress level 2"]


def _normalize(payload):
    return np.array([[float(payload[f"q{i}"]) for i in range(1, 21)]], dtype=np.float32)


def _client(engine):
    app = Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(create_diary_blueprint(
        engine, FakeEmotionModel(), FakeStressModel(), rules.combine_rule, _normalize, STRESS_LABELS,
    ))
    return app.test_client()


def _login(client, user_key="lan"):
    with client.session_transaction() as sess:
        sess["user_key"] = user_key


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (0, 200, 0)).save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_endpoints_require_login(sqlite_engine):
    client = _client(sqlite_engine)
    assert client.get("/api/state").status_code == 401
    assert client.post("/api/checkin").status_code == 401
    assert client.post("/api/survey", json={}).status_code == 401
    assert client.get("/api/result").status_code == 401


def test_state_endpoint_new_user(sqlite_engine):
    client = _client(sqlite_engine)
    _login(client, "lan")
    resp = client.get("/api/state")
    assert resp.status_code == 200
    assert resp.get_json()["state"] == "NEW"
    assert resp.get_json()["user_key"] == "lan"


def test_checkin_endpoint(sqlite_engine):
    client = _client(sqlite_engine)
    _login(client, "lan")
    resp = client.post("/api/checkin", data={"image": (_png(), "f.png")},
                       content_type="multipart/form-data")
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["today"]["label"] == "Happy"
    assert body["summary"]["total_entries"] == 1


def test_checkin_missing_image(sqlite_engine):
    client = _client(sqlite_engine)
    _login(client, "lan")
    resp = client.post("/api/checkin", data={}, content_type="multipart/form-data")
    assert resp.status_code == 400


def test_survey_locked_returns_409(sqlite_engine):
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0)
    client = _client(sqlite_engine)
    _login(client, "lan")
    resp = client.post("/api/survey", json={**{f"q{i}": 1 for i in range(1, 21)}})
    assert resp.status_code == 409


def test_survey_uses_session_identity_not_body(sqlite_engine):
    old = datetime.now(timezone.utc) - timedelta(days=35)
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=old)
    client = _client(sqlite_engine)
    _login(client, "lan")
    # A forged user_key in the body must be ignored in favor of the session identity.
    resp = client.post("/api/survey", json={"user_key": "someoneelse", **{f"q{i}": 1 for i in range(1, 21)}})
    assert resp.status_code == 200
    result = resp.get_json()["result"]
    assert result["stress"]["label"] == "Stress level 1"
    assert result["combined"]["level"].startswith("Mức III ")
    # survey was saved under the session user, not the forged one
    assert repo.has_survey(sqlite_engine, "lan") is True
    assert repo.has_survey(sqlite_engine, "someoneelse") is False
    resp2 = client.get("/api/result")
    assert resp2.status_code == 200
    assert resp2.get_json()["result"]["combined"]["level"].startswith("Mức III ")
