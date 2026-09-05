import subprocess
import sys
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


class RaisingStressModel:
    def predict_proba(self, x):
        raise RuntimeError("boom: unexpected model failure")


STRESS_LABELS = ["Normal", "Stress level 1", "Stress level 2"]


def _normalize(payload):
    return np.array([[float(payload[f"q{i}"]) for i in range(1, 21)]], dtype=np.float32)


ROOT = Path(__file__).resolve().parent.parent


def _client(stress_model=None):
    # Absolute paths: Flask resolves relative template_folder against the tests
    # package, so a relative path here breaks depending on where pytest is run.
    app = Flask(__name__, template_folder=str(ROOT / "templates"),
                static_folder=str(ROOT / "static"))
    app.secret_key = "test"
    app.register_blueprint(create_demo_blueprint(
        stress_model or FakeStressModel(), _normalize, STRESS_LABELS, rules.combine_rule,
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


def test_result_returns_500_on_unexpected_model_failure():
    # Validation passes, but the injected stress model blows up. This must
    # surface as a genuine server fault (500), not masquerade as a client
    # error (400) or bubble up as an unhandled exception.
    resp = _client(stress_model=RaisingStressModel()).post(
        "/api/demo/result", json=_payload("good")
    )
    assert resp.status_code == 500
    body = resp.get_json()
    assert body["ok"] is False
    assert body["message"]


def test_result_needs_no_database():
    # The blueprint factory takes no engine parameter.
    import inspect
    assert "engine" not in inspect.signature(create_demo_blueprint).parameters

    # Importing demo_routes pulls in its transitive import graph
    # (demo_scenarios, demo_service, diary_logic, rules). Run that import in
    # a clean subprocess interpreter and assert no database module ever gets
    # loaded, so the guarantee holds even if a db import is added several
    # layers deep rather than in demo_routes.py itself.
    script = (
        "import sys\n"
        "import demo_routes\n"
        "assert 'db' not in sys.modules, 'db module was imported'\n"
        "assert 'sqlalchemy' not in sys.modules, 'sqlalchemy was imported'\n"
        "print('NO_DB_IMPORTS')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "NO_DB_IMPORTS" in result.stdout
