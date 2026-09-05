# MAXA Judge Demo Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a stateless, tutorial-driven demo at `/demo` that walks a competition judge through the full MAXA pipeline in minutes, using the real emotion and stress models but no database.

**Architecture:** A new Flask blueprint serves `GET /demo` and one pure `POST /api/demo/result`. Scenario generation lives in Python so its band math is unit-tested. The verdict endpoint reuses the existing `build_summary`, `normalize_survey_input`, `stress_model` and `combine_rule` — no new business logic, so the demo cannot drift from the real product. The frontend is a self-contained page sharing only `style.css` and a newly extracted `camera.js`.

**Tech Stack:** Python 3.11, Flask 3, SQLAlchemy (unused by this feature), numpy, onnxruntime, vanilla JS (no modules, no build step), Chart.js 4.4.1 via jsDelivr CDN, pytest.

## Global Constraints

- **No database access anywhere in this feature.** No `db`, no `engine`, no `diary_repository` imports. The demo must work while `DATABASE_URL` is broken.
- **No authentication.** No `login_required`, no session reads. `/demo` and `/api/demo/result` are public, like the existing `/predict_*` endpoints.
- **All user-facing copy in Vietnamese**, matching the existing UI.
- **Emotion labels are exactly** `Happy`, `Neutral`, `Sad`. **Stress labels are exactly** `Normal`, `Stress level 1`, `Stress level 2`.
- **Mood scores:** `Happy` = +1, `Neutral` = 0, `Sad` = −1. Bands are ±0.33 (`diary_logic.POSITIVE_BAND` / `NEGATIVE_BAND`).
- **Survey:** exactly 20 answers named `q1`..`q20`, each numeric 0–5.
- **Entries cap:** 60.
- **No ES modules.** Scripts load via plain `<script src>` and communicate through globals, following the existing `window.FEATURE_CONFIG` pattern.
- **Never trust client-supplied `mood_score`.** Always derive it server-side from the label.
- Run tests with `PYTHONIOENCODING=utf-8` — the codebase contains Vietnamese strings and Windows consoles default to cp1252.
- Commit after every task.

---

## File Structure

**Create:**
- `demo_scenarios.py` — pure scenario generation (28 synthetic entries + survey answers per route)
- `demo_service.py` — request validation and verdict assembly, both pure
- `demo_routes.py` — Flask blueprint: `GET /demo`, `POST /api/demo/result`
- `templates/demo.html` — the demo page
- `static/demo.js` — flow controller, animations
- `static/demo.css` — modal and tutorial styling
- `static/camera.js` — camera logic, shared by the real app and the demo
- `tests/test_demo_scenarios.py`
- `tests/test_demo_service.py`
- `tests/test_demo_routes.py`

**Modify:**
- `app.py` — register the demo blueprint outside the database try/except
- `static/diary.js` — remove the extracted camera functions, call `camera.js` instead
- `templates/diary.html` — load `camera.js` before `diary.js`

---

## Task 1: Scenario generation

**Files:**
- Create: `demo_scenarios.py`
- Test: `tests/test_demo_scenarios.py`

**Interfaces:**
- Consumes: `diary_logic.ALL_LABELS`, `diary_logic.label_to_score`
- Produces:
  - `ROUTE_MIX: dict[str, tuple[int, int]]` — route name → (happy_count, sad_count)
  - `SYNTHETIC_DAYS: int` = 28, `JOURNEY_DAYS: int` = 30
  - `build_entries(route: str, today: date) -> list[dict]` — 28 dicts with keys `entry_date` (`date`), `label` (`str`), `mood_score` (`int`), oldest first
  - `build_answers(route: str) -> dict[str, int]` — 20 keys `q1`..`q20`, values 0–5

- [ ] **Step 1: Write the failing test**

Create `tests/test_demo_scenarios.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_scenarios.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'demo_scenarios'`

- [ ] **Step 3: Write minimal implementation**

Create `demo_scenarios.py`:

```python
"""Synthetic month generation for the judge demo.

Pure and database-free. Each route targets a mood average far enough from the
±0.33 band edges that the judge's two real photos cannot flip the outcome the
route promised — see tests/test_demo_scenarios.py for the guarantee.
"""
from __future__ import annotations

from datetime import date, timedelta

import diary_logic as dl

SYNTHETIC_DAYS = 28
JOURNEY_DAYS = 30

# route -> (happy days, sad days) out of SYNTHETIC_DAYS
ROUTE_MIX: dict[str, tuple[int, int]] = {
    "good": (22, 6),
    "hard": (6, 22),
    "mixed": (14, 14),
}

# route -> (low, high) survey answer values; alternated across the 20 questions
ROUTE_ANSWER_RANGE: dict[str, tuple[int, int]] = {
    "good": (0, 1),
    "hard": (4, 5),
    "mixed": (2, 3),
}

_LABEL_FOR_SCORE = {1: "Happy", 0: "Neutral", -1: "Sad"}


def _spread(major_count: int, minor_count: int, major: int, minor: int) -> list[int]:
    """Distribute minor_count items evenly among the total, Bresenham style, so
    the chart reads as a believable arc instead of two solid blocks."""
    total = major_count + minor_count
    out: list[int] = []
    acc = 0
    for _ in range(total):
        acc += minor_count
        if acc >= total:
            acc -= total
            out.append(minor)
        else:
            out.append(major)
    return out


def _require_route(route: str) -> None:
    if route not in ROUTE_MIX:
        raise ValueError(f"Kịch bản không hợp lệ: {route!r}")


def build_entries(route: str, today: date) -> list[dict]:
    """The 28 simulated days that precede the judge's two real photos.

    Days are the start of a 30-day journey ending today; the judge supplies the
    final two. Oldest first.
    """
    _require_route(route)
    happy, sad = ROUTE_MIX[route]
    if happy >= sad:
        scores = _spread(happy, sad, 1, -1)
    else:
        scores = _spread(sad, happy, -1, 1)
    start = today - timedelta(days=JOURNEY_DAYS - 1)
    return [
        {
            "entry_date": start + timedelta(days=index),
            "label": _LABEL_FOR_SCORE[score],
            "mood_score": dl.label_to_score(_LABEL_FOR_SCORE[score]),
        }
        for index, score in enumerate(scores)
    ]


def build_answers(route: str) -> dict[str, int]:
    """Survey answers consistent with the chosen route, alternated so the
    auto-fill animation looks hand-entered rather than a flat line."""
    _require_route(route)
    low, high = ROUTE_ANSWER_RANGE[route]
    return {f"q{i}": (low if i % 2 else high) for i in range(1, 21)}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_scenarios.py -v`
Expected: PASS — 11 tests (4 of them parametrized band cases)

- [ ] **Step 5: Commit**

```bash
git add demo_scenarios.py tests/test_demo_scenarios.py
git commit -m "feat(demo): generate synthetic month scenarios with guaranteed bands"
```

---

## Task 2: Request validation

**Files:**
- Create: `demo_service.py`
- Test: `tests/test_demo_service.py`

**Interfaces:**
- Consumes: `diary_logic.ALL_LABELS`, `diary_logic.label_to_score`
- Produces:
  - `MAX_ENTRIES: int` = 60
  - `parse_entries(raw) -> list[dict]` — returns dicts with `entry_date` (`date`), `label` (`str`), `mood_score` (`int`); raises `ValueError`
  - `parse_answers(raw) -> dict[str, float]` — returns exactly `q1`..`q20` as floats; raises `ValueError`

- [ ] **Step 1: Write the failing test**

Create `tests/test_demo_service.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_service.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'demo_service'`

- [ ] **Step 3: Write minimal implementation**

Create `demo_service.py`:

```python
"""Validation and verdict assembly for the judge demo.

Pure and database-free. Everything here operates on values handed in by the
caller, so the demo depends on no persistent state.
"""
from __future__ import annotations

from datetime import date

import diary_logic as dl

MAX_ENTRIES = 60
ANSWER_COUNT = 20
ANSWER_MIN = 0
ANSWER_MAX = 5
_VALID_LABELS = frozenset(dl.ALL_LABELS)


def parse_entries(raw) -> list[dict]:
    """Validate client-supplied journey days.

    ``mood_score`` is always derived from the label rather than trusted, so a
    hostile client cannot skew the average.
    """
    if not isinstance(raw, list) or not raw:
        raise ValueError("Cần ít nhất một ngày dữ liệu.")
    if len(raw) > MAX_ENTRIES:
        raise ValueError(f"Tối đa {MAX_ENTRIES} ngày dữ liệu.")

    entries: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Dữ liệu ngày không hợp lệ.")
        label = item.get("label")
        if label not in _VALID_LABELS:
            raise ValueError(f"Nhãn cảm xúc không hợp lệ: {label!r}")
        try:
            entry_date = date.fromisoformat(str(item.get("entry_date", "")))
        except ValueError:
            raise ValueError("entry_date phải là ngày dạng YYYY-MM-DD.") from None
        entries.append({
            "entry_date": entry_date,
            "label": label,
            "mood_score": dl.label_to_score(label),
        })
    return entries


def parse_answers(raw) -> dict[str, float]:
    """Require all 20 survey answers, numeric and in range.

    Closes the silent-zeros gap in ``stress.normalize_survey_input``, which
    defaults any missing answer to 0 and would otherwise return a confident
    verdict for a blank survey.
    """
    if not isinstance(raw, dict):
        raise ValueError("Câu trả lời khảo sát không hợp lệ.")

    answers: dict[str, float] = {}
    for index in range(1, ANSWER_COUNT + 1):
        name = f"q{index}"
        if name not in raw:
            raise ValueError(f"Thiếu câu trả lời cho {name}.")
        try:
            value = float(raw[name])
        except (TypeError, ValueError):
            raise ValueError(f"Câu trả lời {name} phải là số.") from None
        if not ANSWER_MIN <= value <= ANSWER_MAX:
            raise ValueError(
                f"Câu trả lời {name} phải trong khoảng {ANSWER_MIN}-{ANSWER_MAX}."
            )
        answers[name] = value
    return answers
```

- [ ] **Step 4: Run test to verify it passes**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_service.py -v`
Expected: PASS — 13 tests

- [ ] **Step 5: Commit**

```bash
git add demo_service.py tests/test_demo_service.py
git commit -m "feat(demo): validate demo entries and survey answers"
```

---

## Task 3: Verdict assembly

**Files:**
- Modify: `demo_service.py` (append)
- Test: `tests/test_demo_service.py` (append)

**Interfaces:**
- Consumes: `parse_entries` / `parse_answers` from Task 2; `diary_logic.build_summary`; `rules.survey_analysis`, `rules.survey_recommendations`
- Produces: `build_demo_result(stress_model, normalize_survey_input, stress_labels, combine_rule, entries, answers) -> dict` with keys `stress`, `summary`, `combined`, `representative`. The `stress` value has keys `label`, `confidence`, `color`, `icon`, `analysis`, `recommendations`. This shape intentionally mirrors `diary_service.build_result_payload` so the frontend can render either.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_demo_service.py`:

```python
import numpy as np

import rules
import demo_scenarios as ds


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


def test_build_demo_result_representative_follows_route():
    assert _result_for("good")["representative"] == "Happy"
    assert _result_for("hard")["representative"] == "Sad"
    assert _result_for("mixed")["representative"] == "Neutral"


def test_build_demo_result_combined_is_never_undetermined():
    for route in ds.ROUTE_MIX:
        assert _result_for(route)["combined"]["level"] != "Chưa xác định"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_service.py -v -k build_demo_result`
Expected: FAIL — `AttributeError: module 'demo_service' has no attribute 'build_demo_result'`

- [ ] **Step 3: Write minimal implementation**

Append to `demo_service.py` — add `import numpy as np` and the `rules` import to the top of the file, then:

```python
def build_demo_result(stress_model, normalize_survey_input, stress_labels,
                      combine_rule, entries, answers) -> dict:
    """Assemble the demo verdict from the real models and rules.

    Contains no business logic of its own: the summary, stress prediction and
    combination all come from the same code the real product uses, so the demo
    verdict cannot drift from a real one.
    """
    probabilities = stress_model.predict_proba(normalize_survey_input(answers))[0]
    index = int(np.argmax(probabilities))
    stress_label = stress_labels[index]
    confidence = round(float(probabilities[index]) * 100, 2)

    summary = dl.build_summary(entries)
    representative = summary["representative"]
    color, icon, analysis = survey_analysis(stress_label)

    return {
        "stress": {
            "label": stress_label,
            "confidence": confidence,
            "color": color,
            "icon": icon,
            "analysis": analysis,
            "recommendations": survey_recommendations(stress_label),
        },
        "summary": summary,
        "combined": combine_rule(stress_label, representative),
        "representative": representative,
    }
```

The two new imports at the top of `demo_service.py`:

```python
import numpy as np

from rules import survey_analysis, survey_recommendations
```

- [ ] **Step 4: Run test to verify it passes**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_service.py -v`
Expected: PASS — 17 tests

- [ ] **Step 5: Commit**

```bash
git add demo_service.py tests/test_demo_service.py
git commit -m "feat(demo): assemble demo verdict from the real models and rules"
```

---

## Task 4: Blueprint and app wiring

**Files:**
- Create: `demo_routes.py`
- Modify: `app.py`
- Test: `tests/test_demo_routes.py`

**Interfaces:**
- Consumes: `demo_scenarios.build_entries`, `demo_scenarios.build_answers`, `demo_scenarios.ROUTE_MIX`, `demo_service.parse_entries`, `demo_service.parse_answers`, `demo_service.build_demo_result`
- Produces: `create_demo_blueprint(stress_model, normalize_survey_input, stress_labels, combine_rule, feature_config) -> Blueprint` serving `GET /demo` and `POST /api/demo/result`

- [ ] **Step 1: Write the failing test**

Create `tests/test_demo_routes.py`:

```python
from pathlib import Path

import numpy as np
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_routes.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'demo_routes'`

- [ ] **Step 3: Write minimal implementation**

Create `demo_routes.py`:

```python
"""Flask blueprint for the judge demo.

Deliberately takes no database engine: the demo must keep working when
DATABASE_URL is misconfigured, which is exactly when a live demo would
otherwise fail.
"""
from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, jsonify, render_template, request

import demo_scenarios
import demo_service as svc


def _serialize_scenarios(today) -> dict:
    return {
        route: [
            {
                "entry_date": entry["entry_date"].isoformat(),
                "label": entry["label"],
                "mood_score": entry["mood_score"],
            }
            for entry in demo_scenarios.build_entries(route, today)
        ]
        for route in demo_scenarios.ROUTE_MIX
    }


def create_demo_blueprint(stress_model, normalize_survey_input, stress_labels,
                          combine_rule, feature_config) -> Blueprint:
    bp = Blueprint("demo", __name__)

    @bp.get("/demo")
    def demo_page():
        today = datetime.now(timezone.utc).date()
        return render_template(
            "demo.html",
            feature_config=feature_config,
            scenarios=_serialize_scenarios(today),
            scenario_answers={
                route: demo_scenarios.build_answers(route)
                for route in demo_scenarios.ROUTE_MIX
            },
            today=today.isoformat(),
        )

    @bp.post("/api/demo/result")
    def demo_result():
        payload = request.get_json(silent=True) or {}
        try:
            entries = svc.parse_entries(payload.get("entries"))
            answers = svc.parse_answers(payload.get("answers"))
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        result = svc.build_demo_result(
            stress_model, normalize_survey_input, stress_labels, combine_rule,
            entries, answers,
        )
        return jsonify({"ok": True, **result})

    return bp
```

Then in `app.py`, add the import beside the other blueprint imports:

```python
from demo_routes import create_demo_blueprint
```

And register it **outside** the existing `try/except` that guards the database blueprints, immediately after that block:

```python
# Demo mode needs no database, so it registers unconditionally — it stays
# available even when DATABASE_URL is misconfigured.
app.register_blueprint(create_demo_blueprint(
    stress_model, normalize_survey_input, STRESS_LABELS, combine_rule, FEATURE_CONFIG,
))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_routes.py -v`
Expected: PASS — 6 tests

Then confirm the whole suite and that the app boots with no database:

Run: `PYTHONIOENCODING=utf-8 SECRET_KEY=x python -c "import app; c=app.app.test_client(); print(c.get('/demo').status_code)"`
Expected: `200` — printed after a `[WARN] Diary database not configured` line, proving the demo works without a database.

Run: `PYTHONIOENCODING=utf-8 SECRET_KEY=x DATABASE_URL=sqlite:///:memory: python -m pytest -q`
Expected: PASS — 70 tests (47 existing + 23 new)

- [ ] **Step 5: Commit**

```bash
git add demo_routes.py app.py tests/test_demo_routes.py
git commit -m "feat(demo): serve /demo and POST /api/demo/result without a database"
```

---

## Task 5: Extract shared camera module

**Files:**
- Create: `static/camera.js`
- Modify: `static/diary.js:151-193` (the `/* ---------- camera ---------- */` block through `captureFromFile`), and the camera control listeners near line 236
- Modify: `templates/diary.html:488` (add the `camera.js` script tag before `diary.js`)

**Interfaces:**
- Produces: global `window.createCamera(ids, options) -> controller`
  - `ids`: `{video, hint, canvas, controls, confirmBar, flash, fileInput}` — element id strings
  - `options`: `{onCapture(blob), onError(message)}`
  - controller methods: `start()`, `stop()`, `flip()`, `captureFromVideo()`, `captureFromFile(file)`, `reset()`, `getBlob()`

This is the only change to working code in the whole plan. `getUserMedia`, `facingMode` switching and the permission-denied fallback are the most failure-prone frontend logic and the likeliest thing to break on an unknown venue laptop; one implementation used twice is safer than two that drift.

- [ ] **Step 1: Create the shared module**

Create `static/camera.js`:

```javascript
/* Shared camera controller for the diary and the demo.
   No ES modules in this codebase — exposes a global, matching window.FEATURE_CONFIG. */
window.createCamera = function createCamera(ids, options) {
  const opts = options || {};
  const el = (id) => document.getElementById(id);
  const show = (id) => el(id) && el(id).classList.remove('hidden');
  const hide = (id) => el(id) && el(id).classList.add('hidden');

  let stream = null;
  let facing = 'user';
  let blob = null;

  function reset() {
    blob = null;
    hide(ids.canvas);
    show(ids.video);
    show(ids.controls);
    hide(ids.confirmBar);
  }

  async function start() {
    reset();
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing }, audio: false,
      });
      el(ids.video).srcObject = stream;
      hide(ids.hint);
      show(ids.video);
    } catch (e) {
      show(ids.hint);
      if (opts.onError) opts.onError('Không mở được camera.');
    }
  }

  function stop() {
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
  }

  async function flip() {
    facing = facing === 'user' ? 'environment' : 'user';
    stop();
    await start();
  }

  function drawSquare(source, sw, sh, mirror) {
    const size = Math.min(sw, sh);
    const c = el(ids.canvas);
    c.width = size;
    c.height = size;
    const ctx = c.getContext('2d');
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (mirror) { ctx.translate(size, 0); ctx.scale(-1, 1); }
    ctx.drawImage(source, (sw - size) / 2, (sh - size) / 2, size, size, 0, 0, size, size);
  }

  function enterPreview() {
    el(ids.canvas).classList.remove('hidden');
    hide(ids.video);
    hide(ids.controls);
    show(ids.confirmBar);
  }

  function flash() {
    const f = el(ids.flash);
    if (!f) return;
    f.classList.remove('fire');
    void f.offsetWidth;
    f.classList.add('fire');
  }

  function emit() {
    el(ids.canvas).toBlob((b) => {
      blob = b;
      if (opts.onCapture) opts.onCapture(b);
    }, 'image/jpeg', 0.9);
  }

  function captureFromVideo() {
    const v = el(ids.video);
    if (!v.videoWidth) {
      if (opts.onError) opts.onError('Camera chưa sẵn sàng.');
      return;
    }
    flash();
    drawSquare(v, v.videoWidth, v.videoHeight, true);
    emit();
    enterPreview();
  }

  function captureFromFile(file) {
    const img = new Image();
    img.onload = () => {
      drawSquare(img, img.naturalWidth, img.naturalHeight, false);
      emit();
      enterPreview();
    };
    img.onerror = () => {
      if (opts.onError) opts.onError('Không đọc được ảnh.');
    };
    img.src = URL.createObjectURL(file);
  }

  return {
    start, stop, flip, reset, captureFromVideo, captureFromFile,
    getBlob: () => blob,
  };
};
```

- [ ] **Step 2: Rewire diary.js to use it**

In `static/diary.js`, delete the whole `/* ---------- camera ---------- */` section — the functions `startCamera`, `stopCamera`, `flipCamera`, `drawSquare`, `enterPreview`, `resetCapture`, `flash`, `captureFromVideo`, `captureFromFile` — and the module-level `stream`, `facing` and `capturedBlob` declarations. Replace with:

```javascript
/* ---------- camera (shared module) ---------- */
const diaryCamera = window.createCamera(
  {
    video: 'video', hint: 'camHint', canvas: 'shot', controls: 'camControls',
    confirmBar: 'confirmBar', flash: 'flash', fileInput: 'photo',
  },
  { onError: (msg) => { $('checkinErr').textContent = msg; } },
);
const startCamera = () => diaryCamera.start();
const stopCamera = () => diaryCamera.stop();
const resetCapture = () => diaryCamera.reset();
```

Then update the camera control listeners to call the controller:

```javascript
$('shutterBtn').addEventListener('click', () => diaryCamera.captureFromVideo());
$('flipBtn').addEventListener('click', () => diaryCamera.flip());
$('galleryBtn').addEventListener('click', () => $('photo').click());
$('photo').addEventListener('change', (e) => { const f = e.target.files[0]; if (f) diaryCamera.captureFromFile(f); });
$('retakeBtn').addEventListener('click', () => diaryCamera.reset());
$('sendBtn').addEventListener('click', sendCheckin);
```

And in `sendCheckin`, replace the `capturedBlob` references with the controller's blob:

```javascript
async function sendCheckin() {
  const blob = diaryCamera.getBlob();
  if (!blob) return;
  $('checkinErr').textContent = '';
  $('sendBtn').disabled = true;
  const form = new FormData();
  form.append('image', blob, 'checkin.jpg');
  try {
    const out = await api('/api/checkin', { method: 'POST', body: form });
    const pill = $('todayPill');
    pill.replaceChildren();
    const em = document.createElement('span'); em.className = 'em'; em.textContent = EMOJI[out.today.label];
    pill.append(em, ` Hôm nay: ${out.today.label} · ${out.today.confidence}%`);
    show('todayPill');
    setCountdownDays(out.days_until_survey);
    renderAnalysis(out.summary);
    diaryCamera.reset();
    if (out.state === 'SURVEY_READY') goToSurvey(out.summary, true);
  } catch (e) { $('checkinErr').textContent = e.message; diaryCamera.reset(); }
  finally { $('sendBtn').disabled = false; }
}
```

- [ ] **Step 3: Load the module before diary.js**

In `templates/diary.html`, immediately before the existing `diary.js` tag on line 488:

```html
<script src="{{ url_for('static', filename='camera.js', v='1') }}"></script>
```

Bump the `diary.js` cache-buster in the same edit so browsers don't serve a stale copy against the new module — the repo already uses this pattern (`v='6'` → `v='7'`):

```html
<script src="{{ url_for('static', filename='diary.js', v='7') }}"></script>
```

- [ ] **Step 4: Verify the real app still works**

There is no JS test framework in this repo, so this step is a manual browser check. Start the local server and exercise the real diary flow:

Run: `PYTHONIOENCODING=utf-8 python demo_server.py`

Then in a browser at `http://127.0.0.1:5050`:
1. Register an account — the camera viewfinder must appear.
2. Click the shutter — the preview must freeze with the flash effect.
3. Click retake — the live video must return.
4. Click the gallery button and pick any image — the preview must show it.
5. Click send — a check-in must be recorded and the pill must show a label.
6. Click the flip button — must not throw (a single-camera laptop may show the hint; that is fine).

Open DevTools console and confirm there are **no** `ReferenceError` or `TypeError` entries. Any `capturedBlob is not defined` means a leftover reference was missed.

Run the Python suite to confirm nothing server-side regressed:

Run: `PYTHONIOENCODING=utf-8 SECRET_KEY=x DATABASE_URL=sqlite:///:memory: python -m pytest -q`
Expected: PASS — 70 tests

- [ ] **Step 5: Commit**

```bash
git add static/camera.js static/diary.js templates/diary.html
git commit -m "refactor(camera): extract shared camera module from diary.js"
```

---

## Task 6: Demo page skeleton and tutorial modal

**Files:**
- Create: `templates/demo.html`, `static/demo.css`
- Test: manual browser check (no JS test framework in this repo)

**Interfaces:**
- Consumes: `demo_routes.demo_page` template variables — `feature_config`, `scenarios`, `scenario_answers`, `today`
- Produces: DOM contract for Task 7 — element ids `demoModal`, `demoModalTitle`, `demoModalBody`, `demoModalNext`, `demoStep`, `routePicker`, `demoChart`, `demoVideo`, `demoHint`, `demoShot`, `demoControls`, `demoConfirm`, `demoFlash`, `demoPhoto`, `demoSurvey`, `demoVerdict`, `demoRestart`, `samplePicker`; and globals `window.DEMO_SCENARIOS`, `window.DEMO_ANSWERS`, `window.DEMO_TODAY`, `window.FEATURE_CONFIG`

- [ ] **Step 1: Create the page**

Create `templates/demo.html`. It reuses `style.css` for the visual language and loads Chart.js from the same pinned CDN with SRI as `diary.html`:

```html
<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>MAXA · Bản demo</title>
  <link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,500;0,9..144,600;1,9..144,500&family=Be+Vietnam+Pro:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"
          integrity="sha384-9nhczxUqK87bcKHh20fSQcTGD4qq5GhayNYSYWqwBkINBhOfQLg/P5HG5lF1urn4"
          crossorigin="anonymous"></script>
  <link rel="stylesheet" href="{{ url_for('static', filename='style.css') }}" />
  <link rel="stylesheet" href="{{ url_for('static', filename='demo.css', v='1') }}" />
</head>
<body>
  <!-- Tutorial modal: gates every step -->
  <div id="demoModal" class="demo-modal hidden" role="dialog" aria-modal="true"
       aria-labelledby="demoModalTitle">
    <div class="demo-modal-card">
      <p class="demo-step" id="demoStep"></p>
      <h2 id="demoModalTitle"></h2>
      <div id="demoModalBody"></div>
      <button id="demoModalNext" class="btn-primary" type="button">Tiếp tục</button>
    </div>
  </div>

  <main class="demo-main">
    <section id="routePicker" class="demo-panel hidden">
      <h3>Chọn kịch bản tháng</h3>
      <div class="demo-routes">
        <button class="demo-route" data-route="good" type="button">Tháng tốt</button>
        <button class="demo-route" data-route="hard" type="button">Tháng khó khăn</button>
        <button class="demo-route" data-route="mixed" type="button">Tháng hỗn hợp</button>
      </div>
    </section>

    <section id="demoCamera" class="demo-panel hidden">
      <div class="cam-wrap">
        <video id="demoVideo" autoplay playsinline muted></video>
        <canvas id="demoShot" class="hidden"></canvas>
        <div id="demoFlash" class="flash"></div>
        <p id="demoHint" class="hidden">Không mở được camera. Hãy chọn một ảnh mẫu bên dưới.</p>
      </div>
      <div id="demoControls" class="cam-controls">
        <button id="demoShutter" type="button">Chụp</button>
        <button id="demoFlip" type="button">Đổi camera</button>
        <button id="demoGallery" type="button">Chọn ảnh</button>
        <input id="demoPhoto" type="file" accept="image/*" class="hidden" />
      </div>
      <div id="samplePicker" class="demo-samples"></div>
      <div id="demoConfirm" class="hidden">
        <button id="demoRetake" type="button">Chụp lại</button>
        <button id="demoSend" class="btn-primary" type="button">Dùng ảnh này</button>
      </div>
      <p id="demoErr" class="err"></p>
    </section>

    <section id="demoChartPanel" class="demo-panel hidden">
      <canvas id="demoChart"></canvas>
    </section>

    <section id="demoSurvey" class="demo-panel hidden"></section>

    <section id="demoVerdict" class="demo-panel hidden">
      <div id="demoVerdictBody"></div>
      <button id="demoRestart" class="btn-primary" type="button">Thử kịch bản khác</button>
    </section>
  </main>

  <script>
    window.FEATURE_CONFIG = {{ feature_config|tojson }};
    window.DEMO_SCENARIOS = {{ scenarios|tojson }};
    window.DEMO_ANSWERS = {{ scenario_answers|tojson }};
    window.DEMO_TODAY = {{ today|tojson }};
  </script>
  <script src="{{ url_for('static', filename='camera.js', v='1') }}"></script>
  <script src="{{ url_for('static', filename='demo.js', v='1') }}"></script>
</body>
</html>
```

- [ ] **Step 2: Create the modal styling**

Create `static/demo.css`:

```css
/* Tutorial modal + demo layout. Inherits palette from style.css. */
.demo-modal {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(12, 10, 8, 0.78);
  z-index: 60;
  padding: 1.25rem;
}
.demo-modal.hidden { display: none; }

.demo-modal-card {
  max-width: 30rem;
  width: 100%;
  background: #1a1613;
  border: 1px solid #3a322a;
  border-radius: 1rem;
  padding: 1.75rem;
  box-shadow: 0 1.5rem 3rem rgba(0, 0, 0, 0.5);
}

.demo-step {
  margin: 0 0 0.5rem;
  font-size: 0.8rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #f5c451;
}

.demo-modal-card h2 { margin: 0 0 0.75rem; font-size: 1.4rem; }
.demo-modal-card p { line-height: 1.6; color: #d9cfc2; }

.demo-main { max-width: 44rem; margin: 0 auto; padding: 1.5rem; }
.demo-panel { margin-bottom: 1.5rem; }
.demo-panel.hidden { display: none; }

.demo-routes { display: flex; gap: 0.75rem; flex-wrap: wrap; }
.demo-route {
  flex: 1 1 8rem;
  padding: 1rem;
  border-radius: 0.75rem;
  border: 1px solid #3a322a;
  background: #211c18;
  color: inherit;
  cursor: pointer;
  transition: border-color 150ms ease, transform 150ms ease;
}
.demo-route:hover, .demo-route:focus-visible {
  border-color: #f5c451;
  transform: translateY(-2px);
}

.demo-samples { display: flex; gap: 0.5rem; margin-top: 0.75rem; }
.demo-samples img {
  width: 4rem; height: 4rem; object-fit: cover;
  border-radius: 0.5rem; border: 2px solid transparent; cursor: pointer;
}
.demo-samples img:hover, .demo-samples img:focus-visible { border-color: #f5c451; }

@media (prefers-reduced-motion: reduce) {
  .demo-route { transition: none; }
}
```

- [ ] **Step 3: Verify the page renders**

Run: `PYTHONIOENCODING=utf-8 python demo_server.py`

Visit `http://127.0.0.1:5050/demo`. Expected: the page loads with no console errors, and in DevTools console `window.DEMO_SCENARIOS.good.length` returns `28` and `Object.keys(window.DEMO_ANSWERS)` returns the three route names.

- [ ] **Step 4: Confirm the route test still passes**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_demo_routes.py::test_demo_page_renders -v`
Expected: PASS — the template now exists, so this asserts a real render rather than a 500.

- [ ] **Step 5: Commit**

```bash
git add templates/demo.html static/demo.css
git commit -m "feat(demo): add demo page skeleton and tutorial modal"
```

---

## Task 7: Flow controller — steps 1 to 4

**Files:**
- Create: `static/demo.js`
- Test: manual browser check

**Interfaces:**
- Consumes: `window.createCamera` (Task 5), the DOM ids and globals from Task 6
- Produces: `STEPS` array and a `goToStep(index)` driver that Tasks 8 and 9 extend

- [ ] **Step 1: Create the controller with the first four steps**

Create `static/demo.js`:

```javascript
/* Judge demo flow controller. Stateless: nothing is persisted anywhere. */
const $ = (id) => document.getElementById(id);
const show = (id) => $(id).classList.remove('hidden');
const hide = (id) => $(id).classList.add('hidden');
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

const state = {
  route: null,
  day1: null,     // {label, confidence}
  day30: null,    // {label, confidence}
  answers: null,
  stepIndex: 0,
};

/* Each step: a Vietnamese modal, then the panel the judge acts in. */
const STEPS = [
  {
    title: 'Chào mừng đến với MAXA',
    body: 'MAXA là nhật ký cảm xúc 30 ngày. Mỗi ngày bạn chụp một tấm ảnh khuôn mặt, '
        + 'mô hình AI nhận diện cảm xúc, và sau 30 ngày một bài khảo sát sẽ mở khóa để '
        + 'đưa ra kết quả tổng hợp. Bản demo này giúp bạn trải nghiệm toàn bộ hành trình '
        + 'trong vài phút.',
    enter: () => {},
  },
  {
    title: 'Ngày 1 — chụp ảnh đầu tiên',
    body: 'Hãy chụp một tấm ảnh khuôn mặt. Đây là mô hình AI thật đang chạy, không phải '
        + 'kết quả dựng sẵn. Nếu không dùng được camera, bạn có thể chọn một ảnh mẫu.',
    enter: () => startPhoto('day1'),
  },
  {
    title: 'Kết quả ngày 1',
    body: '', // filled at runtime by showPhotoResult
    enter: () => {},
  },
  {
    title: 'Chọn kịch bản tháng',
    body: 'Không ai có thể chờ 30 ngày trong một buổi chấm. Hãy chọn một kịch bản, '
        + 'MAXA sẽ mô phỏng 28 ngày ở giữa cho bạn.',
    enter: () => show('routePicker'),
  },
];

function goToStep(index) {
  state.stepIndex = index;
  const step = STEPS[index];
  if (!step) return;
  $('demoStep').textContent = `Bước ${index + 1} / ${STEPS.length}`;
  $('demoModalTitle').textContent = step.title;
  $('demoModalBody').textContent = step.body;
  show('demoModal');
}

$('demoModalNext').addEventListener('click', () => {
  hide('demoModal');
  const step = STEPS[state.stepIndex];
  if (step && step.enter) step.enter();
});

/* ---------- photo capture ---------- */
const camera = window.createCamera(
  {
    video: 'demoVideo', hint: 'demoHint', canvas: 'demoShot', controls: 'demoControls',
    confirmBar: 'demoConfirm', flash: 'demoFlash', fileInput: 'demoPhoto',
  },
  { onError: (msg) => { $('demoErr').textContent = msg; } },
);

let pendingSlot = null;

function startPhoto(slot) {
  pendingSlot = slot;
  $('demoErr').textContent = '';
  show('demoCamera');
  camera.start();
}

async function sendPhoto() {
  const blob = camera.getBlob();
  if (!blob) return;
  $('demoSend').disabled = true;
  $('demoErr').textContent = '';
  const form = new FormData();
  form.append('image', blob, 'demo.jpg');
  try {
    const resp = await fetch('/predict_emotion', { method: 'POST', body: form });
    const data = await resp.json();
    if (!data.ok) throw new Error(data.message || 'Không nhận diện được cảm xúc.');
    state[pendingSlot] = { label: data.label, confidence: data.confidence };
    camera.stop();
    hide('demoCamera');
    onPhotoDone(pendingSlot, data);
  } catch (e) {
    $('demoErr').textContent = e.message;
  } finally {
    $('demoSend').disabled = false;
  }
}

function onPhotoDone(slot, data) {
  if (slot === 'day1') {
    STEPS[2].body = `Mô hình nhận diện: ${data.label} (${data.confidence}%). `
      + 'Lưu ý: chỉ nhãn cảm xúc được lưu lại — tấm ảnh không bao giờ được lưu.';
    goToStep(2);
  }
}

$('demoShutter').addEventListener('click', () => camera.captureFromVideo());
$('demoFlip').addEventListener('click', () => camera.flip());
$('demoGallery').addEventListener('click', () => $('demoPhoto').click());
$('demoPhoto').addEventListener('change', (e) => {
  const f = e.target.files[0];
  if (f) camera.captureFromFile(f);
});
$('demoRetake').addEventListener('click', () => camera.reset());
$('demoSend').addEventListener('click', sendPhoto);

/* ---------- route picking ---------- */
document.querySelectorAll('.demo-route').forEach((btn) => {
  btn.addEventListener('click', () => {
    state.route = btn.dataset.route;
    state.answers = Object.assign({}, window.DEMO_ANSWERS[state.route]);
    hide('routePicker');
    goToStep(4);
  });
});

goToStep(0);
```

- [ ] **Step 2: Verify steps 1 to 4 in the browser**

Run: `PYTHONIOENCODING=utf-8 python demo_server.py`

At `http://127.0.0.1:5050/demo`:
1. The welcome modal appears with "Bước 1 / 4".
2. Clicking "Tiếp tục" opens the camera panel.
3. Capturing and sending a photo produces a real emotion label in the next modal.
4. The route picker appears with three buttons; clicking one hides it.

Expected: no console errors. `goToStep(4)` is a no-op for now since `STEPS[4]` does not yet exist — Task 8 adds it.

- [ ] **Step 3: Commit**

```bash
git add static/demo.js
git commit -m "feat(demo): add flow controller for welcome, day 1 photo and route pick"
```

---

## Task 8: Animated month fill and day 30 photo

**Files:**
- Modify: `static/demo.js` (append two entries to `STEPS`, add chart rendering)

**Interfaces:**
- Consumes: `window.DEMO_SCENARIOS`, `window.DEMO_TODAY`, `state.route`, `Chart` global
- Produces: `state.entries` — the array of `{entry_date, label}` sent to `/api/demo/result`; `animateMonth()` returning a `Promise` that resolves when the chart is fully drawn

- [ ] **Step 1: Append the two steps**

Add to the `STEPS` array in `static/demo.js`, after the route-pick step:

```javascript
  {
    title: 'Mô phỏng 28 ngày',
    body: 'MAXA đang mô phỏng 28 ngày ghi nhật ký ở giữa, dựa trên kịch bản bạn đã chọn. '
        + 'Trong ứng dụng thật, đây sẽ là 28 tấm ảnh bạn tự chụp mỗi ngày.',
    enter: () => { show('demoChartPanel'); animateMonth().then(() => goToStep(5)); },
  },
  {
    title: 'Ngày 30 — tấm ảnh cuối cùng',
    body: 'Ngày cuối của hành trình lại là bạn. Hãy chụp thêm một tấm ảnh nữa — '
        + 'mô hình sẽ chạy lần thứ hai.',
    enter: () => startPhoto('day30'),
  },
```

- [ ] **Step 2: Add the chart and animation**

Append to `static/demo.js`:

```javascript
/* ---------- animated month fill ---------- */
const SCORE_FOR_LABEL = { Happy: 1, Neutral: 0, Sad: -1 };
let demoChart = null;

function buildEntries() {
  // 28 simulated days, then the judge's two real photos as days 29 and 30.
  const simulated = window.DEMO_SCENARIOS[state.route].map((e) => ({
    entry_date: e.entry_date, label: e.label,
  }));
  const today = new Date(window.DEMO_TODAY + 'T00:00:00Z');
  const dayBefore = new Date(today.getTime() - 86400000);
  const iso = (d) => d.toISOString().slice(0, 10);
  return simulated.concat([
    { entry_date: iso(dayBefore), label: state.day1.label },
    { entry_date: iso(today), label: state.day30 ? state.day30.label : 'Neutral' },
  ]);
}

function ensureChart() {
  if (demoChart) return demoChart;
  demoChart = new Chart($('demoChart').getContext('2d'), {
    type: 'line',
    data: { labels: [], datasets: [{ data: [], borderColor: '#f5c451', tension: 0.35 }] },
    options: {
      animation: false,
      scales: { y: { min: -1.2, max: 1.2, ticks: { color: '#a89a83' } },
                x: { ticks: { color: '#a89a83', maxTicksLimit: 6 } } },
      plugins: { legend: { display: false } },
    },
  });
  return demoChart;
}

function animateMonth() {
  const chart = ensureChart();
  const days = window.DEMO_SCENARIOS[state.route];
  chart.data.labels = [];
  chart.data.datasets[0].data = [];
  chart.update();

  if (reduceMotion) {
    days.forEach((d) => {
      chart.data.labels.push(d.entry_date.slice(5));
      chart.data.datasets[0].data.push(SCORE_FOR_LABEL[d.label]);
    });
    chart.update();
    return Promise.resolve();
  }

  return new Promise((resolve) => {
    let i = 0;
    const stepMs = 3500 / days.length;
    const timer = setInterval(() => {
      const d = days[i];
      chart.data.labels.push(d.entry_date.slice(5));
      chart.data.datasets[0].data.push(SCORE_FOR_LABEL[d.label]);
      chart.update();
      i += 1;
      if (i >= days.length) { clearInterval(timer); resolve(); }
    }, stepMs);
  });
}
```

Extend `onPhotoDone` to handle the second photo:

```javascript
function onPhotoDone(slot, data) {
  if (slot === 'day1') {
    STEPS[2].body = `Mô hình nhận diện: ${data.label} (${data.confidence}%). `
      + 'Lưu ý: chỉ nhãn cảm xúc được lưu lại — tấm ảnh không bao giờ được lưu.';
    goToStep(2);
    return;
  }
  if (slot === 'day30') {
    state.entries = buildEntries();
    goToStep(6);
  }
}
```

- [ ] **Step 3: Add a skip control**

The spec requires every animation to be skippable, not merely reduced-motion aware — a judge who has seen the fill once should not sit through it again on replay.

Add the button to `templates/demo.html` inside `#demoChartPanel`, after the canvas:

```html
      <button id="demoSkipFill" class="demo-skip" type="button">Bỏ qua hoạt ảnh</button>
```

Then make `animateMonth` interruptible. Replace its `Promise` branch in `static/demo.js` with:

```javascript
  return new Promise((resolve) => {
    let i = 0;
    const stepMs = 3500 / days.length;

    const finish = () => {
      clearInterval(timer);
      // Draw whatever is left, so a skip lands on the same final chart.
      for (; i < days.length; i += 1) {
        chart.data.labels.push(days[i].entry_date.slice(5));
        chart.data.datasets[0].data.push(SCORE_FOR_LABEL[days[i].label]);
      }
      chart.update();
      $('demoSkipFill').removeEventListener('click', finish);
      resolve();
    };

    const timer = setInterval(() => {
      const d = days[i];
      chart.data.labels.push(d.entry_date.slice(5));
      chart.data.datasets[0].data.push(SCORE_FOR_LABEL[d.label]);
      chart.update();
      i += 1;
      if (i >= days.length) finish();
    }, stepMs);

    $('demoSkipFill').addEventListener('click', finish);
  });
```

`finish` is idempotent for the resolve path because a settled `Promise` ignores later `resolve` calls, and the listener removes itself — so clicking skip at the exact moment the fill completes cannot double-advance the flow.

Add the style to `static/demo.css`:

```css
.demo-skip {
  margin-top: 0.75rem;
  background: none;
  border: 1px solid #3a322a;
  border-radius: 0.5rem;
  padding: 0.4rem 0.9rem;
  color: #a89a83;
  cursor: pointer;
}
.demo-skip:hover, .demo-skip:focus-visible { color: #f5c451; border-color: #f5c451; }
```

- [ ] **Step 4: Verify in the browser**

Run: `PYTHONIOENCODING=utf-8 python demo_server.py`

At `http://127.0.0.1:5050/demo`, walk through to the route pick. Expected:
1. Choosing a route reveals the chart, which draws day by day over roughly 3.5 seconds.
2. When it finishes, the day-30 modal appears automatically.
3. Capturing a second photo advances past it without error.
4. In DevTools, `state.entries.length` is `30`.
5. With OS "reduce motion" enabled, the chart fills instantly instead of animating.
6. Clicking "Bỏ qua hoạt ảnh" mid-fill jumps straight to the complete 28-day chart and advances to the day-30 modal exactly once.

- [ ] **Step 5: Commit**

```bash
git add static/demo.js
git commit -m "feat(demo): animate the simulated month and capture the day 30 photo"
```

---

## Task 9: Survey auto-fill, verdict and replay

**Files:**
- Modify: `static/demo.js` (append the final three steps)

**Interfaces:**
- Consumes: `window.FEATURE_CONFIG`, `state.answers`, `state.entries`, `POST /api/demo/result`
- Produces: the completed nine-step flow

- [ ] **Step 1: Append the final steps**

Add to the `STEPS` array:

```javascript
  {
    title: 'Bài khảo sát',
    body: 'Sau 30 ngày, bài khảo sát 20 câu sẽ mở khóa. MAXA đang tự điền các câu trả lời '
        + 'khớp với kịch bản bạn chọn — bạn có thể kéo bất kỳ thanh trượt nào để thay đổi, '
        + 'rồi bấm gửi.',
    enter: () => { show('demoSurvey'); renderSurvey(); animateSurveyFill(); },
  },
  {
    title: 'Kết quả tổng hợp',
    body: 'MAXA kết hợp lịch sử cảm xúc 30 ngày với mức stress từ khảo sát để đưa ra '
        + 'kết luận cuối cùng.',
    enter: () => { show('demoVerdict'); },
  },
```

- [ ] **Step 2: Add survey rendering and fill animation**

Append to `static/demo.js`:

```javascript
/* ---------- survey ---------- */
function renderSurvey() {
  const host = $('demoSurvey');
  host.replaceChildren();
  window.FEATURE_CONFIG.forEach((field) => {
    const row = document.createElement('div');
    row.className = 'survey-row';

    const label = document.createElement('label');
    label.setAttribute('for', field.name);
    label.textContent = field.question;

    const input = document.createElement('input');
    input.type = 'range';
    input.id = field.name;
    input.name = field.name;
    input.min = field.min;
    input.max = field.max;
    input.step = field.step;
    input.value = field.min;

    row.append(label, input);
    host.append(row);
  });

  const submit = document.createElement('button');
  submit.id = 'demoSurveySubmit';
  submit.className = 'btn-primary';
  submit.type = 'button';
  submit.textContent = 'Gửi khảo sát';
  submit.addEventListener('click', submitSurvey);
  host.append(submit);
}

function animateSurveyFill() {
  const fields = window.FEATURE_CONFIG;
  if (reduceMotion) {
    fields.forEach((f) => { $(f.name).value = state.answers[f.name]; });
    return;
  }
  let i = 0;
  const timer = setInterval(() => {
    const f = fields[i];
    $(f.name).value = state.answers[f.name];
    $(f.name).classList.add('just-filled');
    i += 1;
    if (i >= fields.length) clearInterval(timer);
  }, 90);
}

function collectAnswers() {
  // Read the sliders, not state.answers — the judge may have adjusted them.
  const out = {};
  window.FEATURE_CONFIG.forEach((f) => { out[f.name] = Number($(f.name).value); });
  return out;
}

async function submitSurvey() {
  const btn = $('demoSurveySubmit');
  btn.disabled = true;
  try {
    const resp = await fetch('/api/demo/result', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ entries: state.entries, answers: collectAnswers() }),
    });
    const data = await resp.json();
    if (!data.ok) throw new Error(data.message || 'Không tính được kết quả.');
    renderVerdict(data);
    hide('demoSurvey');
    goToStep(7);
  } catch (e) {
    $('demoErr').textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

/* ---------- verdict ---------- */
function renderVerdict(data) {
  const host = $('demoVerdictBody');
  host.replaceChildren();

  const level = document.createElement('h2');
  level.textContent = data.combined.level;

  const stress = document.createElement('p');
  stress.textContent = `Mức stress: ${data.stress.label} (${data.stress.confidence}%)`;

  const emotion = document.createElement('p');
  emotion.textContent = `Cảm xúc đại diện 30 ngày: ${data.representative}`;

  const analysis = document.createElement('p');
  analysis.textContent = data.stress.analysis;

  const tips = document.createElement('ul');
  data.stress.recommendations.forEach((text) => {
    const li = document.createElement('li');
    li.textContent = text;
    tips.append(li);
  });

  host.append(level, stress, emotion, analysis, tips);
}

/* ---------- replay ---------- */
$('demoRestart').addEventListener('click', () => {
  state.route = null;
  state.day1 = null;
  state.day30 = null;
  state.answers = null;
  state.entries = null;
  if (demoChart) { demoChart.destroy(); demoChart = null; }
  ['demoVerdict', 'demoSurvey', 'demoChartPanel', 'demoCamera', 'routePicker']
    .forEach(hide);
  goToStep(0);
});
```

- [ ] **Step 3: Add the fill highlight style**

Append to `static/demo.css`:

```css
.survey-row { margin-bottom: 1rem; }
.survey-row label { display: block; margin-bottom: 0.35rem; color: #d9cfc2; }
.survey-row input[type="range"] { width: 100%; }

.just-filled { animation: fillPulse 400ms ease; }
@keyframes fillPulse {
  0%   { filter: brightness(1); }
  50%  { filter: brightness(1.8); }
  100% { filter: brightness(1); }
}
@media (prefers-reduced-motion: reduce) {
  .just-filled { animation: none; }
}
```

- [ ] **Step 4: Verify the full flow end to end**

Run: `PYTHONIOENCODING=utf-8 python demo_server.py`

At `http://127.0.0.1:5050/demo`, complete all nine steps. Expected:
1. All 20 sliders fill themselves in sequence, each pulsing as it lands.
2. Dragging a slider before submitting changes the verdict — confirm by running the demo twice on the same route, adjusting sliders hard in one run.
3. "Tháng tốt" yields representative `Happy`; "Tháng khó khăn" yields `Sad`; "Tháng hỗn hợp" yields `Neutral` — regardless of what faces you pull.
4. "Thử kịch bản khác" returns to step 1 with a clean chart and no leftover verdict.

Run the full suite once more:

Run: `PYTHONIOENCODING=utf-8 SECRET_KEY=x DATABASE_URL=sqlite:///:memory: python -m pytest -q`
Expected: PASS — 70 tests

- [ ] **Step 5: Commit**

```bash
git add static/demo.js static/demo.css
git commit -m "feat(demo): add survey auto-fill, verdict rendering and replay"
```

---

## Task 10: Sample faces fallback

**Files:**
- Create: `static/samples/happy.jpg`, `static/samples/neutral.jpg`, `static/samples/sad.jpg`
- Modify: `static/demo.js` (populate `samplePicker`)

**Interfaces:**
- Consumes: `camera.captureFromFile(file)` from Task 5
- Produces: a camera-independent path to a captured photo

**Blocked on an asset decision.** The three images must be AI-generated or permissively licensed — never photos of real people used without rights. If they are not available when this task is reached, implement the wiring anyway: the picker renders only for files that exist, so the task is complete and inert until the assets land.

- [ ] **Step 1: Add the sample picker**

Append to `static/demo.js`:

```javascript
/* ---------- sample faces (camera-independent fallback) ---------- */
const SAMPLE_FACES = [
  { file: 'happy.jpg', caption: 'Ảnh mẫu: vui' },
  { file: 'neutral.jpg', caption: 'Ảnh mẫu: bình thường' },
  { file: 'sad.jpg', caption: 'Ảnh mẫu: buồn' },
];

async function useSample(fileName) {
  $('demoErr').textContent = '';
  try {
    const resp = await fetch(`/static/samples/${fileName}`);
    if (!resp.ok) throw new Error('Không tải được ảnh mẫu.');
    const blob = await resp.blob();
    camera.captureFromFile(new File([blob], fileName, { type: blob.type }));
  } catch (e) {
    $('demoErr').textContent = e.message;
  }
}

function renderSamples() {
  const host = $('samplePicker');
  host.replaceChildren();
  SAMPLE_FACES.forEach((sample) => {
    const img = document.createElement('img');
    img.src = `/static/samples/${sample.file}`;
    img.alt = sample.caption;
    img.title = sample.caption;
    img.tabIndex = 0;
    // Only offer a sample that actually loaded, so a missing asset degrades
    // to "fewer choices" rather than a broken image.
    img.addEventListener('error', () => img.remove());
    img.addEventListener('click', () => useSample(sample.file));
    img.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); useSample(sample.file); }
    });
    host.append(img);
  });
}
```

Call `renderSamples()` from `startPhoto`, so the samples are always offered rather than only after a camera failure:

```javascript
function startPhoto(slot) {
  pendingSlot = slot;
  $('demoErr').textContent = '';
  show('demoCamera');
  renderSamples();
  camera.start();
}
```

- [ ] **Step 2: Verify with the camera blocked**

Run: `PYTHONIOENCODING=utf-8 python demo_server.py`

In the browser, deny camera permission for `127.0.0.1:5050`, then reload `/demo` and reach step 2. Expected:
1. The camera hint appears in Vietnamese.
2. The sample thumbnails are visible and clickable (or absent without console errors if the assets are not yet added).
3. Clicking a sample produces a preview and "Dùng ảnh này" submits it to `/predict_emotion`, returning a real label.
4. The demo completes to the verdict without the camera ever being used.

- [ ] **Step 3: Commit**

```bash
git add static/demo.js static/samples/
git commit -m "feat(demo): offer bundled sample faces as a camera-independent path"
```

---

## Final verification

- [ ] **Full suite**

Run: `PYTHONIOENCODING=utf-8 SECRET_KEY=x DATABASE_URL=sqlite:///:memory: python -m pytest -q`
Expected: PASS — 70 tests

- [ ] **Demo works with no database at all**

Run: `PYTHONIOENCODING=utf-8 SECRET_KEY=x python -c "import app; c=app.app.test_client(); print(c.get('/demo').status_code, c.post('/api/demo/result', json={}).status_code)"`
Expected: `200 400` — the page renders and the endpoint validates, both without `DATABASE_URL`. This is the core guarantee: the demo survives the failure that is currently breaking production.

- [ ] **Real app is unregressed**

Manually complete a register → check-in → survey cycle at `http://127.0.0.1:5050` with `DATABASE_URL=sqlite:///diary_dev.db`, confirming the camera extraction in Task 5 broke nothing.

---

## Out of scope

- Sourcing the three sample face images (tracked in the spec's §10; Task 10 ships the wiring)
- Fixing the production `DATABASE_URL` placeholder — unrelated to this feature, but still required before judging
- Deleting the dead Vercel project
- Translating the demo to any language other than Vietnamese
