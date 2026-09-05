from pathlib import Path

import numpy as np
import pytest
from flask import Flask

import rules
import stress
from demo_routes import create_demo_blueprint


class FakeStressModel:
    def predict_proba(self, x):
        return np.array([[0.2, 0.7, 0.1]])


STRESS_LABELS = ["Normal", "Stress level 1", "Stress level 2"]


def _normalize(payload):
    return np.array([[float(payload[f"q{i}"]) for i in range(1, 21)]], dtype=np.float32)


ROOT = Path(__file__).resolve().parent.parent


def _client():
    # Absolute paths: Flask resolves relative template_folder against the tests
    # package, so a relative path here breaks depending on where pytest is run.
    app = Flask(__name__, template_folder=str(ROOT / "templates"),
                static_folder=str(ROOT / "static"))
    app.secret_key = "test"
    app.register_blueprint(create_demo_blueprint(
        FakeStressModel(), _normalize, STRESS_LABELS, rules.combine_rule,
        stress.FEATURE_CONFIG,
    ))
    return app.test_client()


def _payload(route="good"):
    import demo_scenarios as ds
    from datetime import date, timedelta
    today = date(2026, 9, 5)
    entries = [
        {"entry_date": e["entry_date"].isoformat(), "label": e["label"]}
        for e in ds.build_entries(route, today)
    ]
    entries.append({"entry_date": (today - timedelta(days=1)).isoformat(), "label": "Happy"})
    entries.append({"entry_date": today.isoformat(), "label": "Happy"})
    return {"entries": entries, "answers": ds.build_answers(route)}


@pytest.mark.xfail(
    strict=True,
    reason="templates/demo.html is created in Task 6; remove this marker then",
)
def test_demo_page_renders():
    resp = _client().get("/demo")
    assert resp.status_code == 200


def test_result_returns_verdict():
    resp = _client().post("/api/demo/result", json=_payload("good"))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ok"] is True
    assert body["stress"]["label"] == "Stress level 1"
    assert body["representative"] == "Happy"
    assert body["combined"]["level"] != "Chưa xác định"


def test_result_rejects_blank_survey():
    payload = _payload()
    payload["answers"] = {}
    resp = _client().post("/api/demo/result", json=payload)
    assert resp.status_code == 400
    assert resp.get_json()["ok"] is False


def test_result_rejects_bad_label():
    payload = _payload()
    payload["entries"][0]["label"] = "Ecstatic"
    resp = _client().post("/api/demo/result", json=payload)
    assert resp.status_code == 400


def test_result_rejects_empty_body():
    resp = _client().post("/api/demo/result", json={})
    assert resp.status_code == 400


def test_result_needs_no_database():
    # The blueprint factory takes no engine; importing it must not touch db.
    import inspect
    import demo_routes
    assert "engine" not in inspect.signature(create_demo_blueprint).parameters
    assert "import db" not in inspect.getsource(demo_routes)
