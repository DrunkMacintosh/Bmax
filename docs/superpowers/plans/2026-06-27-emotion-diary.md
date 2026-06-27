# Emotion Diary Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the stateless MAXA app into a 30-day emotion diary where users check in daily with a face photo, see a mood trend + breakdown, and after 30 calendar days take the stress survey for a final combined verdict.

**Architecture:** Approach B — pragmatic layered modules. Extract the model + domain logic out of `app.py` into focused modules (`emotion.py`, `stress.py`, `rules.py`), add a persistence layer (`db.py`, `diary_repository.py`), a pure logic layer (`diary_logic.py`), an orchestration layer (`diary_service.py`), and a Flask blueprint (`diary_routes.py`). A new minimal `templates/diary.html` + `static/diary.js` replaces the old page and is driven by a lifecycle state machine. Photos are analyzed in memory and discarded; only results persist to Supabase Postgres.

**Tech Stack:** Python 3, Flask ≥3.0, SQLAlchemy 2.x Core, psycopg2 (Postgres) with SQLite for tests, numpy, h5py, torch/torchvision (existing emotion model), Chart.js via CDN, pytest.

## Global Constraints

- All user-facing copy is in **Vietnamese**, matching the existing app's tone.
- Emotion labels are exactly `Happy`, `Neutral`, `Sad`. Stress labels are exactly `Normal`, `Stress level 1`, `Stress level 2`.
- Mood mapping is exactly: `Happy → +1`, `Neutral → 0`, `Sad → -1`.
- Band/representative thresholds are exactly: `average ≥ +0.33` → positive/Happy; `average ≤ -0.33` → attention/Sad; otherwise mixed/Neutral.
- Survey unlocks when `today - first_check_in_date >= 30` calendar days. Rolling summary window is the last `30` calendar days.
- `user_key` is normalized by `strip()` + `lower()`; empty after normalization is invalid input.
- Photos are **never** stored — analyzed in memory and discarded.
- Multiple check-ins per day are allowed; a day's value is the **mean** of that day's mood scores; the overall average is the **mean of daily values** (each day weighted equally).
- Reuse the existing `combine_rule` for the final verdict — do not invent new combination rules.
- `numpy==1.23.5` stays pinned. Add `SQLAlchemy>=2.0` and `psycopg2-binary>=2.9`; do not change torch/torchvision pins.
- Tests use pytest; target ≥80% coverage on new modules. New persistence code must run on SQLite in tests (use SQLAlchemy generic column types only — no Postgres-only types).
- Work in the `bmaxs/` directory (the git repo root). All paths below are relative to `bmaxs/`.

---

### Task 1: Dependencies, database schema, and test scaffolding

**Files:**
- Modify: `requirements.txt`
- Create: `db.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `pytest.ini`
- Test: `tests/test_db.py`

**Interfaces:**
- Produces:
  - `db.metadata: MetaData`, `db.emotion_entries: Table`, `db.diary_surveys: Table`
  - `db.normalize_db_url(url: str) -> str`
  - `db.init_db(engine) -> None`
  - `db.create_engine_from_env() -> Engine`
  - `db.get_engine() -> Engine` (cached singleton)
  - pytest fixture `sqlite_engine` (an initialized in-memory SQLite engine)

- [ ] **Step 1: Add dependencies**

In `requirements.txt`, add these two lines after the existing `gunicorn>=22.0.0` line:

```
sqlalchemy>=2.0
psycopg2-binary>=2.9
```

- [ ] **Step 2: Create `pytest.ini`**

```ini
[pytest]
testpaths = tests
python_files = test_*.py
addopts = -q
```

- [ ] **Step 3: Write the failing test for the schema + URL normalizer**

Create `tests/__init__.py` (empty file), then `tests/test_db.py`:

```python
from datetime import datetime, timezone

from sqlalchemy import create_engine, insert, select

import db


def test_normalize_db_url_upgrades_postgres_scheme():
    assert db.normalize_db_url("postgres://u:p@h:5432/x") == "postgresql://u:p@h:5432/x"
    assert db.normalize_db_url("postgresql://u:p@h/x") == "postgresql://u:p@h/x"
    assert db.normalize_db_url("sqlite:///:memory:") == "sqlite:///:memory:"


def test_init_db_creates_tables_with_expected_columns():
    engine = create_engine("sqlite://")
    db.init_db(engine)
    assert set(db.emotion_entries.c.keys()) >= {
        "id", "user_key", "label", "mood_score", "confidence", "created_at", "entry_date",
    }
    assert set(db.diary_surveys.c.keys()) >= {
        "id", "user_key", "taken_at", "stress_label", "stress_confidence",
    }


def test_emotion_entries_roundtrip_on_sqlite():
    engine = create_engine("sqlite://")
    db.init_db(engine)
    with engine.begin() as conn:
        conn.execute(insert(db.emotion_entries).values(
            user_key="lan", label="Happy", mood_score=1, confidence=88.0,
            created_at=datetime.now(timezone.utc), entry_date=datetime(2026, 6, 27).date(),
        ))
        rows = conn.execute(select(db.emotion_entries)).mappings().all()
    assert rows[0]["user_key"] == "lan"
    assert rows[0]["mood_score"] == 1
```

- [ ] **Step 4: Run test to verify it fails**

Run: `python -m pytest tests/test_db.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'db'`

- [ ] **Step 5: Implement `db.py`**

```python
from __future__ import annotations

import os
from functools import lru_cache

from sqlalchemy import (
    Column, Date, DateTime, Float, Integer, MetaData, SmallInteger, String, Table, func,
)
from sqlalchemy.engine import Engine, create_engine

metadata = MetaData()

emotion_entries = Table(
    "emotion_entries", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_key", String(120), nullable=False, index=True),
    Column("label", String(20), nullable=False),
    Column("mood_score", SmallInteger, nullable=False),
    Column("confidence", Float, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("entry_date", Date, nullable=False, index=True),
)

diary_surveys = Table(
    "diary_surveys", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_key", String(120), nullable=False, index=True),
    Column("taken_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("stress_label", String(40), nullable=False),
    Column("stress_confidence", Float, nullable=False),
)


def normalize_db_url(url: str) -> str:
    """Render/Supabase sometimes hand out the legacy ``postgres://`` scheme that
    SQLAlchemy 2.x rejects; upgrade it to ``postgresql://``."""
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def init_db(engine: Engine) -> None:
    metadata.create_all(engine)


def create_engine_from_env() -> Engine:
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        raise RuntimeError(
            "DATABASE_URL is not set. Point it at the Supabase Postgres connection string."
        )
    return create_engine(normalize_db_url(raw), pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    engine = create_engine_from_env()
    init_db(engine)
    return engine
```

- [ ] **Step 6: Create the shared test fixture**

Create `tests/conftest.py`:

```python
import pytest
from sqlalchemy import create_engine

import db


@pytest.fixture
def sqlite_engine():
    engine = create_engine("sqlite://")
    db.init_db(engine)
    return engine
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `python -m pytest tests/test_db.py -v`
Expected: PASS (3 passed)

- [ ] **Step 8: Commit**

```bash
git add requirements.txt pytest.ini db.py tests/__init__.py tests/conftest.py tests/test_db.py
git commit -m "feat: add diary database schema and test scaffolding"
```

---

### Task 2: Extract model + domain logic out of app.py

This moves existing, working code into focused modules so the diary layer can import it without a circular dependency on `app.py`. Behavior is unchanged.

**Files:**
- Create: `emotion.py`
- Create: `stress.py`
- Create: `rules.py`
- Modify: `app.py` (replace the moved definitions with imports)
- Test: `tests/test_domain.py`

**Interfaces:**
- Produces:
  - `emotion.EMOTION_LABELS: list[str]`, `emotion.EmotionModelWrapper`, `emotion.emotion_model` (instance), `emotion.EMOTION_MODEL_PATH`
  - `stress.STRESS_LABELS: list[str]`, `stress.FEATURE_CONFIG: list[dict]`, `stress.H5DenseSurveyModel`, `stress.stress_model` (instance), `stress.normalize_survey_input(payload: dict) -> np.ndarray`
  - `rules.combine_rule(survey_label: str, image_label: str) -> dict`, `rules.survey_analysis(label) -> tuple[str,str,str]`, `rules.survey_recommendations(label) -> list[str]`, `rules.emotion_analysis(label) -> str`

- [ ] **Step 1: Write the failing test**

Create `tests/test_domain.py`:

```python
import emotion
import rules
import stress


def test_labels_are_canonical():
    assert emotion.EMOTION_LABELS == ["Happy", "Neutral", "Sad"]
    assert stress.STRESS_LABELS == ["Normal", "Stress level 1", "Stress level 2"]
    assert len(stress.FEATURE_CONFIG) == 20


def test_combine_rule_levels():
    assert rules.combine_rule("Normal", "Happy")["level"].startswith("Mức I ")
    assert rules.combine_rule("Normal", "Sad")["level"].startswith("Mức II ")
    assert rules.combine_rule("Stress level 1", "Neutral")["level"].startswith("Mức III ")
    assert rules.combine_rule("Stress level 2", "Sad")["level"].startswith("Mức IV ")


def test_normalize_survey_input_shape():
    payload = {f"q{i}": 1 for i in range(1, 21)}
    arr = stress.normalize_survey_input(payload)
    assert arr.shape == (1, 20)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_domain.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'emotion'`

- [ ] **Step 3: Create `emotion.py`**

Move the emotion pieces out of `app.py`. Create `emotion.py` containing: the `EMOTION_LABELS` list (currently `app.py:35`), the `EmotionModelWrapper` class (currently `app.py:106-160`), plus the path and a module-level singleton. Use this exact module:

```python
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
EMOTION_MODEL_PATH = BASE_DIR / "model_weights.pth"

EMOTION_LABELS = ["Happy", "Neutral", "Sad"]


class EmotionModelWrapper:
    def __init__(self, path: Path):
        self.path = path
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = self._load_model(path)
        self.available = self.model is not None

    def _load_model(self, path: Path) -> nn.Module | None:
        if not path.exists():
            return None
        try:
            from torchvision import models  # type: ignore

            model = models.efficientnet_b0(weights=None)
            model.classifier = nn.Sequential(
                nn.Dropout(p=0.2, inplace=True),
                nn.Linear(1280, 3),
            )
            # weights_only=True avoids unpickling arbitrary objects (RCE risk);
            # a state_dict is plain tensors so this loads cleanly on torch>=2.2.
            state_dict = torch.load(path, map_location="cpu", weights_only=True)
            model.load_state_dict(state_dict, strict=True)
            model.eval()
            model.to(self.device)
            return model
        except Exception as exc:  # pragma: no cover - safe fallback path
            print(f"[WARN] Không load được mô hình ảnh: {exc}")
            return None

    def predict(self, image: Image.Image) -> dict[str, Any]:
        if not self.available or self.model is None:
            raise RuntimeError(
                "Mô hình ảnh chưa sẵn sàng. Hãy cài torch + torchvision tương thích rồi chạy lại."
            )
        image = image.convert("RGB").resize((224, 224))
        arr = np.asarray(image, dtype=np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        arr = (arr - mean) / std
        arr = np.transpose(arr, (2, 0, 1))
        tensor = torch.from_numpy(arr).unsqueeze(0).to(self.device)
        with torch.no_grad():
            logits = self.model(tensor)
            probs = torch.softmax(logits, dim=1).cpu().numpy()[0]
        idx = int(np.argmax(probs))
        return {
            "label": EMOTION_LABELS[idx],
            "confidence": round(float(probs[idx]) * 100, 2),
            "probs": {label: round(float(prob) * 100, 2) for label, prob in zip(EMOTION_LABELS, probs)},
        }


emotion_model = EmotionModelWrapper(EMOTION_MODEL_PATH)
```

- [ ] **Step 4: Create `stress.py`**

Create `stress.py` with the survey label list, the full `FEATURE_CONFIG` (copy verbatim from `app.py:38-59`), the `H5DenseSurveyModel` class (copy verbatim from `app.py:64-99`), `normalize_survey_input` (copy verbatim from `app.py:215-227`), and a singleton. The module skeleton (fill `FEATURE_CONFIG` and the two functions/classes from the cited lines):

```python
from __future__ import annotations

from pathlib import Path
from typing import Any

import h5py
import numpy as np

BASE_DIR = Path(__file__).resolve().parent
STRESS_MODEL_PATH = BASE_DIR / "lam_model.h5"

STRESS_LABELS = ["Normal", "Stress level 1", "Stress level 2"]

FEATURE_CONFIG: list[dict[str, Any]] = [
    # ... copy the 20 entries verbatim from app.py:38-59 ...
]


class H5DenseSurveyModel:
    # ... copy verbatim from app.py:64-99 ...


def normalize_survey_input(payload: dict[str, Any]) -> np.ndarray:
    # ... copy verbatim from app.py:215-227 ...


stress_model = H5DenseSurveyModel(STRESS_MODEL_PATH)
```

- [ ] **Step 5: Create `rules.py`**

Create `rules.py` and move these four functions verbatim from `app.py`: `survey_recommendations` (`app.py:170-187`), `survey_analysis` (`app.py:190-204`), `emotion_analysis` (`app.py:207-212`), and `combine_rule` (`app.py:230-291`). Header:

```python
from __future__ import annotations

from typing import Any


def survey_recommendations(label: str) -> list[str]:
    # ... copy verbatim from app.py:170-187 ...


def survey_analysis(label: str) -> tuple[str, str, str]:
    # ... copy verbatim from app.py:190-204 ...


def emotion_analysis(label: str) -> str:
    # ... copy verbatim from app.py:207-212 ...


def combine_rule(survey_label: str, image_label: str) -> dict[str, Any]:
    # ... copy verbatim from app.py:230-291 ...
```

- [ ] **Step 6: Rewire `app.py` to import the moved code**

In `app.py`: delete the moved definitions (the emotion/stress label constants, `FEATURE_CONFIG`, `H5DenseSurveyModel`, `EmotionModelWrapper`, the model instantiations on `app.py:163-164`, and the four `rules` functions and `normalize_survey_input`). Replace the now-unused imports (`h5py`, `torch`, `torch.nn`, the heavy ones) and add, near the top after the Flask import:

```python
from emotion import EMOTION_LABELS, emotion_model
from rules import combine_rule, emotion_analysis, survey_analysis, survey_recommendations
from stress import FEATURE_CONFIG, STRESS_LABELS, normalize_survey_input, stress_model
```

Leave all `@app.route` handlers as-is — they already reference `stress_model`, `emotion_model`, `combine_rule`, `normalize_survey_input`, `FEATURE_CONFIG`, `STRESS_LABELS`, `EMOTION_LABELS`, `survey_analysis`, `survey_recommendations`, `emotion_analysis`, which now resolve to the imported names. Keep `io`, `os`, `numpy as np`, Flask, and `PIL.Image` imports that the routes still use.

- [ ] **Step 7: Run tests and an import smoke check**

Run: `python -m pytest tests/test_domain.py -v && python -c "import app; print('app import ok')"`
Expected: PASS (3 passed) and `app import ok`. (A `[WARN] Không load được mô hình ảnh` line is acceptable if model weights are absent locally.)

- [ ] **Step 8: Commit**

```bash
git add emotion.py stress.py rules.py app.py tests/test_domain.py
git commit -m "refactor: extract emotion, stress, and rules modules from app.py"
```

---

### Task 3: Pure scoring and summary logic

**Files:**
- Create: `diary_logic.py`
- Test: `tests/test_diary_logic.py`

**Interfaces:**
- Produces:
  - `normalize_user_key(raw: str) -> str` (raises `ValueError` if empty after strip/lower)
  - `label_to_score(label: str) -> int`
  - `daily_values(entries: list[dict]) -> dict[date, float]` — each entry is `{"entry_date": date, "label": str, "mood_score": int, ...}`
  - `overall_average(daily: dict[date, float]) -> float | None`
  - `average_band(average: float | None) -> str` — one of `"positive" | "attention" | "mixed" | "none"`
  - `representative_emotion(average: float | None) -> str` — one of `"Happy" | "Neutral" | "Sad"`
  - `frequency_breakdown(entries: list[dict]) -> dict[str, int]` — always has keys Happy/Neutral/Sad
  - `trend_series(daily: dict[date, float]) -> list[dict]` — `[{"date": "YYYY-MM-DD", "score": float}]` sorted ascending
  - `build_summary(entries: list[dict]) -> dict`
- Consumes: constants `LABEL_SCORES`, `POSITIVE_BAND = 0.33`, `NEGATIVE_BAND = -0.33` defined here.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_diary_logic.py`:

```python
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


def test_label_to_score():
    assert dl.label_to_score("Happy") == 1
    assert dl.label_to_score("Neutral") == 0
    assert dl.label_to_score("Sad") == -1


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_diary_logic.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'diary_logic'`

- [ ] **Step 3: Implement `diary_logic.py`**

```python
from __future__ import annotations

from datetime import date

LABEL_SCORES = {"Happy": 1, "Neutral": 0, "Sad": -1}
ALL_LABELS = ("Happy", "Neutral", "Sad")
POSITIVE_BAND = 0.33
NEGATIVE_BAND = -0.33


def normalize_user_key(raw: str) -> str:
    key = (raw or "").strip().lower()
    if not key:
        raise ValueError("Tên/ID không được để trống.")
    return key


def label_to_score(label: str) -> int:
    return LABEL_SCORES[label]


def daily_values(entries: list[dict]) -> dict[date, float]:
    buckets: dict[date, list[int]] = {}
    for e in entries:
        buckets.setdefault(e["entry_date"], []).append(e["mood_score"])
    return {d: sum(scores) / len(scores) for d, scores in buckets.items()}


def overall_average(daily: dict[date, float]) -> float | None:
    if not daily:
        return None
    return round(sum(daily.values()) / len(daily), 3)


def average_band(average: float | None) -> str:
    if average is None:
        return "none"
    if average >= POSITIVE_BAND:
        return "positive"
    if average <= NEGATIVE_BAND:
        return "attention"
    return "mixed"


def representative_emotion(average: float | None) -> str:
    if average is None:
        return "Neutral"
    if average >= POSITIVE_BAND:
        return "Happy"
    if average <= NEGATIVE_BAND:
        return "Sad"
    return "Neutral"


def frequency_breakdown(entries: list[dict]) -> dict[str, int]:
    counts = {label: 0 for label in ALL_LABELS}
    for e in entries:
        if e["label"] in counts:
            counts[e["label"]] += 1
    return counts


def trend_series(daily: dict[date, float]) -> list[dict]:
    return [
        {"date": d.isoformat(), "score": round(daily[d], 3)}
        for d in sorted(daily.keys())
    ]


def build_summary(entries: list[dict]) -> dict:
    daily = daily_values(entries)
    average = overall_average(daily)
    return {
        "trend": trend_series(daily),
        "breakdown": frequency_breakdown(entries),
        "average": average,
        "band": average_band(average),
        "representative": representative_emotion(average),
        "total_entries": len(entries),
        "days_logged": len(daily),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_diary_logic.py -v`
Expected: PASS (all tests green)

- [ ] **Step 5: Commit**

```bash
git add diary_logic.py tests/test_diary_logic.py
git commit -m "feat: add pure mood scoring and summary logic"
```

---

### Task 4: Lifecycle state machine

**Files:**
- Modify: `diary_logic.py`
- Test: `tests/test_diary_logic.py` (add cases)

**Interfaces:**
- Produces:
  - `SURVEY_UNLOCK_DAYS = 30`
  - `days_until_survey(first_date: date | None, today: date) -> int` (0 when unlocked or no first date)
  - `compute_state(first_date: date | None, has_survey: bool, today: date) -> str` — one of `"NEW" | "COLLECTING" | "SURVEY_READY" | "COMPLETE"`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_diary_logic.py`:

```python
from datetime import timedelta


def test_days_until_survey_counts_down():
    first = date(2026, 6, 1)
    assert dl.days_until_survey(first, date(2026, 6, 1)) == 30
    assert dl.days_until_survey(first, date(2026, 6, 21)) == 10
    assert dl.days_until_survey(first, date(2026, 7, 1)) == 0
    assert dl.days_until_survey(None, date(2026, 7, 1)) == 0


def test_compute_state_transitions():
    today = date(2026, 7, 1)
    assert dl.compute_state(None, False, today) == "NEW"
    assert dl.compute_state(date(2026, 6, 20), False, today) == "COLLECTING"
    assert dl.compute_state(date(2026, 6, 1), False, today) == "SURVEY_READY"  # exactly 30 days
    assert dl.compute_state(date(2026, 6, 1), True, today) == "COMPLETE"
    assert dl.compute_state(date(2026, 6, 20), True, today) == "COMPLETE"  # survey row wins
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_diary_logic.py -k "survey or state" -v`
Expected: FAIL with `AttributeError: module 'diary_logic' has no attribute 'days_until_survey'`

- [ ] **Step 3: Implement the state functions**

Add to `diary_logic.py` (after the `POSITIVE_BAND/NEGATIVE_BAND` constants add `SURVEY_UNLOCK_DAYS = 30`, and append these functions at the end):

```python
SURVEY_UNLOCK_DAYS = 30


def days_until_survey(first_date: date | None, today: date) -> int:
    if first_date is None:
        return 0
    elapsed = (today - first_date).days
    return max(0, SURVEY_UNLOCK_DAYS - elapsed)


def compute_state(first_date: date | None, has_survey: bool, today: date) -> str:
    if has_survey:
        return "COMPLETE"
    if first_date is None:
        return "NEW"
    if (today - first_date).days >= SURVEY_UNLOCK_DAYS:
        return "SURVEY_READY"
    return "COLLECTING"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_diary_logic.py -v`
Expected: PASS (all tests green)

- [ ] **Step 5: Commit**

```bash
git add diary_logic.py tests/test_diary_logic.py
git commit -m "feat: add diary lifecycle state machine"
```

---

### Task 5: Repository (persistence layer)

**Files:**
- Create: `diary_repository.py`
- Test: `tests/test_diary_repository.py`

**Interfaces:**
- Consumes: `db.emotion_entries`, `db.diary_surveys`
- Produces:
  - `insert_entry(engine, user_key, label, mood_score, confidence, created_at=None) -> None`
  - `fetch_window_entries(engine, user_key, today=None, window_days=30) -> list[dict]` — dicts `{"entry_date": date, "label": str, "mood_score": int, "confidence": float}`, oldest-first
  - `first_checkin_date(engine, user_key) -> date | None`
  - `has_survey(engine, user_key) -> bool`
  - `save_survey(engine, user_key, stress_label, stress_confidence, taken_at=None) -> None`
  - `fetch_survey(engine, user_key) -> dict | None` — `{"stress_label": str, "stress_confidence": float, "taken_at": datetime}` (latest)

- [ ] **Step 1: Write the failing tests**

Create `tests/test_diary_repository.py`:

```python
from datetime import datetime, timedelta, timezone

import diary_repository as repo


def _dt(days_ago):
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


def test_insert_and_fetch_window(sqlite_engine):
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(0))
    repo.insert_entry(sqlite_engine, "lan", "Sad", -1, 80.0, created_at=_dt(1))
    repo.insert_entry(sqlite_engine, "lan", "Neutral", 0, 70.0, created_at=_dt(40))  # outside window
    rows = repo.fetch_window_entries(sqlite_engine, "lan")
    assert len(rows) == 2
    assert {r["label"] for r in rows} == {"Happy", "Sad"}


def test_window_isolates_users(sqlite_engine):
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(0))
    repo.insert_entry(sqlite_engine, "minh", "Sad", -1, 90.0, created_at=_dt(0))
    assert len(repo.fetch_window_entries(sqlite_engine, "lan")) == 1


def test_first_checkin_date(sqlite_engine):
    assert repo.first_checkin_date(sqlite_engine, "lan") is None
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(5))
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=_dt(2))
    assert repo.first_checkin_date(sqlite_engine, "lan") == _dt(5).date()


def test_survey_save_and_fetch(sqlite_engine):
    assert repo.has_survey(sqlite_engine, "lan") is False
    assert repo.fetch_survey(sqlite_engine, "lan") is None
    repo.save_survey(sqlite_engine, "lan", "Stress level 1", 77.0)
    assert repo.has_survey(sqlite_engine, "lan") is True
    survey = repo.fetch_survey(sqlite_engine, "lan")
    assert survey["stress_label"] == "Stress level 1"
    assert survey["stress_confidence"] == 77.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_diary_repository.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'diary_repository'`

- [ ] **Step 3: Implement `diary_repository.py`**

```python
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, insert, select
from sqlalchemy.engine import Engine

from db import diary_surveys, emotion_entries


def insert_entry(engine: Engine, user_key, label, mood_score, confidence, created_at=None) -> None:
    moment = created_at or datetime.now(timezone.utc)
    with engine.begin() as conn:
        conn.execute(insert(emotion_entries).values(
            user_key=user_key,
            label=label,
            mood_score=mood_score,
            confidence=confidence,
            created_at=moment,
            entry_date=moment.date(),
        ))


def fetch_window_entries(engine: Engine, user_key, today=None, window_days=30) -> list[dict]:
    anchor = today or datetime.now(timezone.utc).date()
    start = anchor - timedelta(days=window_days - 1)
    stmt = (
        select(
            emotion_entries.c.entry_date,
            emotion_entries.c.label,
            emotion_entries.c.mood_score,
            emotion_entries.c.confidence,
        )
        .where(emotion_entries.c.user_key == user_key)
        .where(emotion_entries.c.entry_date >= start)
        .order_by(emotion_entries.c.entry_date.asc(), emotion_entries.c.id.asc())
    )
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(stmt).mappings().all()]


def first_checkin_date(engine: Engine, user_key) -> date | None:
    stmt = select(func.min(emotion_entries.c.entry_date)).where(
        emotion_entries.c.user_key == user_key
    )
    with engine.connect() as conn:
        return conn.execute(stmt).scalar()


def has_survey(engine: Engine, user_key) -> bool:
    stmt = select(func.count()).select_from(diary_surveys).where(
        diary_surveys.c.user_key == user_key
    )
    with engine.connect() as conn:
        return conn.execute(stmt).scalar() > 0


def save_survey(engine: Engine, user_key, stress_label, stress_confidence, taken_at=None) -> None:
    moment = taken_at or datetime.now(timezone.utc)
    with engine.begin() as conn:
        conn.execute(insert(diary_surveys).values(
            user_key=user_key,
            stress_label=stress_label,
            stress_confidence=stress_confidence,
            taken_at=moment,
        ))


def fetch_survey(engine: Engine, user_key) -> dict | None:
    stmt = (
        select(
            diary_surveys.c.stress_label,
            diary_surveys.c.stress_confidence,
            diary_surveys.c.taken_at,
        )
        .where(diary_surveys.c.user_key == user_key)
        .order_by(diary_surveys.c.taken_at.desc(), diary_surveys.c.id.desc())
        .limit(1)
    )
    with engine.connect() as conn:
        row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_diary_repository.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add diary_repository.py tests/test_diary_repository.py
git commit -m "feat: add diary repository persistence layer"
```

---

### Task 6: Service (orchestration layer)

This ties the repository, pure logic, and injected models together. Models and `combine_rule`/`normalize_survey_input` are passed in as arguments so the service has no import cycle with `app.py` and is trivially mockable.

**Files:**
- Create: `diary_service.py`
- Test: `tests/test_diary_service.py`

**Interfaces:**
- Consumes: `diary_repository` (all funcs), `diary_logic` (all funcs), `rules.survey_analysis`, `rules.survey_recommendations`, and injected callables.
- Produces:
  - `get_state_payload(engine, raw_user_key, today=None) -> dict`
  - `process_checkin(engine, emotion_model, raw_user_key, image_bytes, today=None) -> dict`
  - `process_survey(engine, stress_model, combine_rule, normalize_survey_input, stress_labels, raw_user_key, answers, today=None) -> dict`
  - `build_result_payload(engine, combine_rule, raw_user_key, today=None) -> dict | None`
  - Exception `SurveyNotUnlocked(Exception)` raised when survey is attempted before SURVEY_READY.

  Payload shapes (exact):
  - state: `{"ok": True, "state": str, "user_key": str, "days_until_survey": int, "summary": <summary>, "result": <result|null>}`
  - checkin: `{"ok": True, "today": {"label": str, "confidence": float, "score": int}, "state": str, "days_until_survey": int, "summary": <summary>}`
  - survey: `{"ok": True, "result": <result>}`
  - result: `{"stress": {"label": str, "confidence": float, "color": str, "icon": str, "analysis": str, "recommendations": [str]}, "summary": <summary>, "combined": <combine_rule output>, "representative": str}`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_diary_service.py`:

```python
import io
from datetime import date, datetime, timedelta, timezone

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_diary_service.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'diary_service'`

- [ ] **Step 3: Implement `diary_service.py`**

```python
from __future__ import annotations

import io
from datetime import date, datetime, timezone

import numpy as np
from PIL import Image

import diary_logic as dl
import diary_repository as repo
from rules import survey_analysis, survey_recommendations


class SurveyNotUnlocked(Exception):
    """Raised when a survey is submitted before the 30-day unlock."""


def _today(today):
    return today or datetime.now(timezone.utc).date()


def _state_for(engine, user_key, today) -> str:
    first = repo.first_checkin_date(engine, user_key)
    return dl.compute_state(first, repo.has_survey(engine, user_key), today)


def get_state_payload(engine, raw_user_key, today=None) -> dict:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    first = repo.first_checkin_date(engine, user_key)
    state = dl.compute_state(first, repo.has_survey(engine, user_key), today)
    summary = dl.build_summary(repo.fetch_window_entries(engine, user_key, today=today))
    result = build_result_payload(engine, None, user_key, today=today) if state == "COMPLETE" else None
    return {
        "ok": True,
        "state": state,
        "user_key": user_key,
        "days_until_survey": dl.days_until_survey(first, today),
        "summary": summary,
        "result": result,
    }


def process_checkin(engine, emotion_model, raw_user_key, image_bytes, today=None) -> dict:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    image = Image.open(io.BytesIO(image_bytes))
    prediction = emotion_model.predict(image)
    label = prediction["label"]
    score = dl.label_to_score(label)
    repo.insert_entry(engine, user_key, label, score, prediction["confidence"])
    first = repo.first_checkin_date(engine, user_key)
    summary = dl.build_summary(repo.fetch_window_entries(engine, user_key, today=today))
    return {
        "ok": True,
        "today": {"label": label, "confidence": prediction["confidence"], "score": score},
        "state": dl.compute_state(first, repo.has_survey(engine, user_key), today),
        "days_until_survey": dl.days_until_survey(first, today),
        "summary": summary,
    }


def process_survey(engine, stress_model, combine_rule, normalize_survey_input,
                   stress_labels, raw_user_key, answers, today=None) -> dict:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    state = _state_for(engine, user_key, today)
    if state not in ("SURVEY_READY", "COMPLETE"):
        raise SurveyNotUnlocked("Khảo sát chưa mở khóa. Cần đủ 30 ngày kể từ lần ghi nhật ký đầu tiên.")
    probs = stress_model.predict_proba(normalize_survey_input(answers))[0]
    idx = int(np.argmax(probs))
    stress_label = stress_labels[idx]
    confidence = round(float(probs[idx]) * 100, 2)
    repo.save_survey(engine, user_key, stress_label, confidence)
    return {"ok": True, "result": build_result_payload(engine, combine_rule, user_key, today=today)}


def build_result_payload(engine, combine_rule, raw_user_key, today=None) -> dict | None:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    survey = repo.fetch_survey(engine, user_key)
    if survey is None:
        return None
    summary = dl.build_summary(repo.fetch_window_entries(engine, user_key, today=today))
    representative = summary["representative"]
    stress_label = survey["stress_label"]
    color, icon, analysis = survey_analysis(stress_label)
    combined = combine_rule(stress_label, representative) if combine_rule else None
    return {
        "stress": {
            "label": stress_label,
            "confidence": survey["stress_confidence"],
            "color": color,
            "icon": icon,
            "analysis": analysis,
            "recommendations": survey_recommendations(stress_label),
        },
        "summary": summary,
        "combined": combined,
        "representative": representative,
    }
```

Note: `get_state_payload` calls `build_result_payload(..., None, ...)`, so for a COMPLETE user reached via `/api/state` the `combined` field is `None`; the dedicated `/api/result` route (Task 7) passes the real `combine_rule`. This keeps `get_state_payload` independent of the rule while the result route supplies it.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_diary_service.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add diary_service.py tests/test_diary_service.py
git commit -m "feat: add diary orchestration service"
```

---

### Task 7: Routes blueprint and app wiring

**Files:**
- Create: `diary_routes.py`
- Modify: `app.py`
- Test: `tests/test_diary_routes.py`

**Interfaces:**
- Consumes: `diary_service` (all funcs + `SurveyNotUnlocked`), injected `engine`, `emotion_model`, `stress_model`, `combine_rule`, `normalize_survey_input`, `stress_labels`.
- Produces:
  - `create_diary_blueprint(engine, emotion_model, stress_model, combine_rule, normalize_survey_input, stress_labels) -> Blueprint`
  - Routes: `GET /api/state`, `POST /api/checkin`, `POST /api/survey`, `GET /api/result`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_diary_routes.py`:

```python
import io
from datetime import datetime, timedelta, timezone

import numpy as np
from flask import Flask
from PIL import Image

import db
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
    app.register_blueprint(create_diary_blueprint(
        engine, FakeEmotionModel(), FakeStressModel(), rules.combine_rule, _normalize, STRESS_LABELS,
    ))
    return app.test_client()


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (0, 200, 0)).save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_state_endpoint_new_user(sqlite_engine):
    client = _client(sqlite_engine)
    resp = client.get("/api/state?user_key=Lan")
    assert resp.status_code == 200
    assert resp.get_json()["state"] == "NEW"


def test_state_endpoint_requires_user_key(sqlite_engine):
    client = _client(sqlite_engine)
    resp = client.get("/api/state?user_key=")
    assert resp.status_code == 400


def test_checkin_endpoint(sqlite_engine):
    client = _client(sqlite_engine)
    resp = client.post("/api/checkin", data={"user_key": "Lan", "image": (_png(), "f.png")},
                       content_type="multipart/form-data")
    body = resp.get_json()
    assert resp.status_code == 200
    assert body["today"]["label"] == "Happy"
    assert body["summary"]["total_entries"] == 1


def test_checkin_missing_image(sqlite_engine):
    client = _client(sqlite_engine)
    resp = client.post("/api/checkin", data={"user_key": "Lan"},
                       content_type="multipart/form-data")
    assert resp.status_code == 400


def test_survey_locked_returns_409(sqlite_engine):
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0)
    client = _client(sqlite_engine)
    resp = client.post("/api/survey", json={"user_key": "Lan", **{f"q{i}": 1 for i in range(1, 21)}})
    assert resp.status_code == 409


def test_survey_unlocked_and_result(sqlite_engine):
    old = datetime.now(timezone.utc) - timedelta(days=35)
    repo.insert_entry(sqlite_engine, "lan", "Happy", 1, 90.0, created_at=old)
    client = _client(sqlite_engine)
    resp = client.post("/api/survey", json={"user_key": "Lan", **{f"q{i}": 1 for i in range(1, 21)}})
    assert resp.status_code == 200
    result = resp.get_json()["result"]
    assert result["stress"]["label"] == "Stress level 1"
    assert result["combined"]["level"].startswith("Mức III ")
    # result endpoint now returns COMPLETE result with combined populated
    resp2 = client.get("/api/result?user_key=Lan")
    assert resp2.status_code == 200
    assert resp2.get_json()["result"]["combined"]["level"].startswith("Mức III ")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_diary_routes.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'diary_routes'`

- [ ] **Step 3: Implement `diary_routes.py`**

```python
from __future__ import annotations

from flask import Blueprint, jsonify, request

import diary_service as svc


def create_diary_blueprint(engine, emotion_model, stress_model, combine_rule,
                           normalize_survey_input, stress_labels) -> Blueprint:
    bp = Blueprint("diary", __name__)

    @bp.get("/api/state")
    def state():
        try:
            payload = svc.get_state_payload(engine, request.args.get("user_key", ""))
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        # fill combined verdict for COMPLETE users
        if payload["state"] == "COMPLETE":
            payload["result"] = svc.build_result_payload(
                engine, combine_rule, payload["user_key"]
            )
        return jsonify(payload)

    @bp.post("/api/checkin")
    def checkin():
        if "image" not in request.files or request.files["image"].filename == "":
            return jsonify({"ok": False, "message": "Bạn chưa chọn ảnh khuôn mặt."}), 400
        try:
            image_bytes = request.files["image"].read()
            payload = svc.process_checkin(
                engine, emotion_model, request.form.get("user_key", ""), image_bytes
            )
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        except RuntimeError as exc:  # emotion model not loaded
            return jsonify({"ok": False, "message": str(exc)}), 503
        return jsonify(payload)

    @bp.post("/api/survey")
    def survey():
        payload = request.get_json(force=True, silent=True) or {}
        user_key = payload.pop("user_key", "")
        try:
            out = svc.process_survey(
                engine, stress_model, combine_rule, normalize_survey_input,
                stress_labels, user_key, payload,
            )
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        except svc.SurveyNotUnlocked as exc:
            return jsonify({"ok": False, "message": str(exc)}), 409
        return jsonify(out)

    @bp.get("/api/result")
    def result():
        try:
            user_key = request.args.get("user_key", "")
            payload = svc.build_result_payload(engine, combine_rule, user_key)
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        if payload is None:
            return jsonify({"ok": False, "message": "Chưa có kết quả khảo sát."}), 404
        return jsonify({"ok": True, "result": payload})

    return bp
```

- [ ] **Step 4: Run route tests to verify they pass**

Run: `python -m pytest tests/test_diary_routes.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Wire the blueprint into `app.py`**

In `app.py`, add imports near the other diary-related imports:

```python
import db
from diary_routes import create_diary_blueprint
```

After the Flask `app = Flask(...)` line, register the blueprint and ensure the schema exists (guard so the app still boots locally without a DB for the legacy endpoints):

```python
try:
    _engine = db.get_engine()
    app.register_blueprint(create_diary_blueprint(
        _engine, emotion_model, stress_model, combine_rule, normalize_survey_input, STRESS_LABELS,
    ))
except Exception as exc:  # pragma: no cover - surfaced in logs at boot
    print(f"[WARN] Diary database not configured: {exc}")
```

Change the `home()` handler to render the new diary page:

```python
@app.get('/')
def home():
    return render_template('diary.html', feature_config=FEATURE_CONFIG)
```

- [ ] **Step 6: Smoke-check the app imports and routes register**

Run: `DATABASE_URL=sqlite:///diary_dev.db python -c "import app; print(sorted(str(r) for r in app.app.url_map.iter_rules()))"`
Expected: output includes `/api/state`, `/api/checkin`, `/api/survey`, `/api/result`, and `/`.
(On Windows PowerShell: `$env:DATABASE_URL='sqlite:///diary_dev.db'; python -c "import app; ..."`)

- [ ] **Step 7: Commit**

```bash
git add diary_routes.py app.py tests/test_diary_routes.py
git commit -m "feat: add diary API blueprint and wire into app"
```

---

### Task 8: Minimal diary frontend — template

A single state-driven page in the calm wellness aesthetic (amber accent, Inter font, soft cards) consistent with the existing brand. Sections show/hide based on lifecycle state fetched from `/api/state`.

**Files:**
- Create: `templates/diary.html`
- Modify: `static/style.css` (append diary-specific helpers only if needed)

**Interfaces:**
- Consumes: Flask `feature_config` (the 20 survey items), `/api/*` endpoints from Task 7. Loads Chart.js + Inter font via CDN. References `static/diary.js` (Task 9).

- [ ] **Step 1: Create `templates/diary.html`**

```html
<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>MAXA · Nhật ký cảm xúc 30 ngày</title>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
  <link rel="stylesheet" href="{{ url_for('static', filename='style.css') }}" />
  <style>
    :root {
      --bg: #fffdf7; --surface: #ffffff; --ink: #2b2118; --muted: #8a7b67;
      --accent: #f59e0b; --accent-soft: #fff3d6; --line: #f0e6d2;
      --happy: #34d399; --neutral: #fbbf24; --sad: #fb7185;
    }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: 'Inter', system-ui, sans-serif; background: var(--bg); color: var(--ink); }
    .wrap { max-width: 720px; margin: 0 auto; padding: 48px 20px 80px; }
    .brand { font-weight: 800; font-size: 14px; letter-spacing: .14em; text-transform: uppercase; color: var(--accent); }
    h1 { font-size: clamp(1.8rem, 1.2rem + 2vw, 2.6rem); font-weight: 800; margin: 8px 0 4px; }
    .lede { color: var(--muted); margin: 0 0 32px; line-height: 1.6; }
    .card { background: var(--surface); border: 1px solid var(--line); border-radius: 22px; padding: 28px; box-shadow: 0 12px 40px -28px rgba(120,90,30,.5); }
    .card + .card { margin-top: 20px; }
    .field { display: flex; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
    input[type=text] { flex: 1; min-width: 180px; padding: 14px 16px; border: 1px solid var(--line); border-radius: 14px; font-size: 16px; font-family: inherit; }
    input[type=text]:focus { outline: none; border-color: var(--accent); }
    .btn { border: none; cursor: pointer; font-family: inherit; font-weight: 600; font-size: 15px; padding: 14px 22px; border-radius: 14px; background: var(--accent); color: #fff; transition: transform .15s ease, background .2s ease; }
    .btn:hover { background: #e08c04; transform: translateY(-1px); }
    .btn.ghost { background: var(--accent-soft); color: #b4730a; }
    .hidden { display: none; }
    .countdown { font-size: 13px; color: var(--muted); margin-top: 18px; text-align: center; }
    .countdown b { color: var(--accent); }
    .today-pill { display: inline-flex; align-items: center; gap: 8px; padding: 10px 16px; border-radius: 999px; background: var(--accent-soft); color: #92600a; font-weight: 600; margin-top: 18px; }
    .stat-row { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin-top: 20px; }
    .stat { background: var(--accent-soft); border-radius: 16px; padding: 16px; }
    .stat .n { font-size: 28px; font-weight: 800; }
    .stat .k { font-size: 12px; color: var(--muted); }
    .chart-box { margin-top: 22px; }
    .uploader { border: 2px dashed var(--line); border-radius: 16px; padding: 24px; text-align: center; background: #fffaf0; }
    .preview { max-height: 220px; border-radius: 14px; margin-top: 14px; display: none; }
    .q-head { display: flex; justify-content: space-between; font-size: 13px; color: var(--muted); margin-bottom: 8px; }
    .bar { height: 8px; background: var(--line); border-radius: 999px; overflow: hidden; }
    .bar > span { display: block; height: 100%; background: var(--accent); width: 5%; transition: width .3s ease; }
    .q-text { font-size: 18px; font-weight: 600; margin: 18px 0; }
    .range { width: 100%; accent-color: var(--accent); }
    .range-val { text-align: center; font-weight: 700; color: var(--accent); font-size: 20px; }
    .nav { display: flex; justify-content: space-between; margin-top: 22px; }
    .verdict { border-radius: 18px; padding: 22px; margin-top: 18px; border: 1px solid var(--line); }
    ul.recs { padding-left: 18px; line-height: 1.7; color: #4a3d2c; }
    .err { color: #c2410c; font-size: 14px; margin-top: 12px; min-height: 18px; }
    .spinner { text-align: center; color: var(--muted); padding: 18px; }
  </style>
</head>
<body>
  <main class="wrap">
    <div class="brand">MAXA · Nhật ký cảm xúc</div>
    <h1>Hành trình 30 ngày của bạn</h1>
    <p class="lede">Mỗi ngày một tấm ảnh khuôn mặt. Sau 30 ngày, làm khảo sát để nhận kết quả tổng hợp. Ảnh chỉ được phân tích tức thời và không được lưu lại.</p>

    <!-- IDENTIFY -->
    <section id="view-identify" class="card hidden">
      <h2 style="margin:0 0 6px">Bạn là ai?</h2>
      <p class="lede" style="margin:0">Nhập tên hoặc mã học sinh để mở nhật ký của bạn.</p>
      <div class="field">
        <input id="userKey" type="text" placeholder="VD: Lan, HS2026..." autocomplete="off" />
        <button class="btn" id="startBtn">Mở nhật ký</button>
      </div>
      <div class="err" id="identifyErr"></div>
    </section>

    <!-- CHECK-IN -->
    <section id="view-checkin" class="card hidden">
      <h2 style="margin:0 0 6px" id="checkinHello">Chào bạn</h2>
      <div class="uploader">
        <input id="photo" type="file" accept="image/*" class="hidden" />
        <button class="btn ghost" id="pickBtn">Chọn / chụp ảnh khuôn mặt</button>
        <img id="preview" class="preview" alt="preview" />
        <div style="margin-top:16px">
          <button class="btn" id="checkinBtn">Ghi nhật ký hôm nay</button>
        </div>
      </div>
      <div id="todayPill" class="today-pill hidden"></div>
      <div class="countdown" id="countdown"></div>
      <div class="err" id="checkinErr"></div>

      <div class="stat-row">
        <div class="stat"><div class="n" id="statAvg">–</div><div class="k">Điểm cảm xúc trung bình</div></div>
        <div class="stat"><div class="n" id="statDays">0</div><div class="k">Số ngày đã ghi</div></div>
      </div>
      <div class="chart-box"><canvas id="trendChart" height="160"></canvas></div>
      <div class="chart-box"><canvas id="breakdownChart" height="160"></canvas></div>
    </section>

    <!-- SURVEY -->
    <section id="view-survey" class="card hidden">
      <h2 style="margin:0 0 6px">Khảo sát cuối hành trình</h2>
      <p class="lede" style="margin:0 0 8px">Đã đủ 30 ngày. Hoàn thành 20 câu để nhận kết quả tổng hợp.</p>
      <div class="q-head"><span id="qCounter">Câu 1/20</span><span id="qPercent">5%</span></div>
      <div class="bar"><span id="qBar"></span></div>
      <div id="qBody">
        <div class="q-text" id="qText"></div>
        <input id="qRange" class="range" type="range" />
        <div class="range-val" id="qVal">0</div>
      </div>
      <div class="nav">
        <button class="btn ghost" id="qPrev" disabled>Câu trước</button>
        <button class="btn" id="qNext">Câu tiếp theo</button>
      </div>
      <div class="err" id="surveyErr"></div>
    </section>

    <!-- RESULT -->
    <section id="view-result" class="card hidden">
      <h2 style="margin:0 0 6px">Kết quả tổng hợp 30 ngày</h2>
      <div class="verdict" id="verdictCard">
        <div style="font-size:13px;text-transform:uppercase;letter-spacing:.1em;color:var(--muted)">Mức cảnh báo chung</div>
        <div style="font-size:26px;font-weight:800;margin:6px 0" id="verdictLevel"></div>
        <p id="verdictExplain" style="line-height:1.6;color:#4a3d2c"></p>
        <ul class="recs" id="verdictRecs"></ul>
      </div>
      <div class="stat-row">
        <div class="stat"><div class="n" id="rStress">–</div><div class="k">Kết quả khảo sát stress</div></div>
        <div class="stat"><div class="n" id="rRep">–</div><div class="k">Cảm xúc đại diện 30 ngày</div></div>
      </div>
      <p id="rStressAnalysis" class="lede" style="margin-top:16px"></p>
      <div class="chart-box"><canvas id="resultTrend" height="160"></canvas></div>
      <div class="chart-box"><canvas id="resultBreakdown" height="160"></canvas></div>
    </section>
  </main>

  <script>window.FEATURE_CONFIG = {{ feature_config|tojson if feature_config else '[]' }};</script>
  <script src="{{ url_for('static', filename='diary.js') }}"></script>
</body>
</html>
```

**Security note (Subresource Integrity):** the Chart.js `<script>` loads from a CDN. Add SRI so a CDN compromise can't inject code. Fetch the published hash and update the tag to:

```html
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"
        integrity="sha384-<hash-from-jsdelivr>" crossorigin="anonymous"></script>
```

Get the hash with: `curl -s https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js | openssl dgst -sha384 -binary | openssl base64 -A` (prefix the result with `sha384-`). Do not invent the hash — a wrong value blocks the script from loading. The Inter font stylesheet is not executable, so it does not need SRI.

- [ ] **Step 2: Verify the page renders**

Run: `$env:DATABASE_URL='sqlite:///diary_dev.db'; python app.py` then open `http://localhost:5000/`.
Expected: the "Hành trình 30 ngày" page loads, the Identify card appears (after Task 9 wires the JS); no template errors in the server log.

- [ ] **Step 3: Commit**

```bash
git add templates/diary.html
git commit -m "feat: add minimal diary frontend template"
```

---

### Task 9: Diary frontend behavior (`diary.js`)

Drives the state machine on the client: identify → check-in (with live charts) → survey → result.

**Files:**
- Create: `static/diary.js`

**Interfaces:**
- Consumes: `window.FEATURE_CONFIG`, Chart.js global `Chart`, the `/api/*` endpoints. The element IDs from `templates/diary.html`.

- [ ] **Step 1: Create `static/diary.js`**

```javascript
const BANDS = {
  positive: { text: 'Tích cực', color: '#34d399' },
  attention: { text: 'Cần chú ý', color: '#fb7185' },
  mixed: { text: 'Trung tính / lẫn lộn', color: '#fbbf24' },
  none: { text: 'Chưa có dữ liệu', color: '#cbb89a' },
};
const EMOJI = { Happy: '😊', Neutral: '😐', Sad: '😟' };

let userKey = '';
let trendChart = null;
let breakdownChart = null;
let resultTrendChart = null;
let resultBreakdownChart = null;

const $ = (id) => document.getElementById(id);
const show = (id) => $(id).classList.remove('hidden');
const hide = (id) => $(id).classList.add('hidden');

function showOnly(viewId) {
  ['view-identify', 'view-checkin', 'view-survey', 'view-result'].forEach((v) =>
    v === viewId ? show(v) : hide(v)
  );
}

async function api(path, options) {
  const resp = await fetch(path, options);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok || data.ok === false) {
    throw new Error(data.message || 'Đã có lỗi xảy ra.');
  }
  return data;
}

function renderState(payload) {
  if (payload.state === 'COMPLETE' && payload.result) {
    renderResult(payload.result);
    showOnly('view-result');
    return;
  }
  if (payload.state === 'SURVEY_READY') {
    startSurvey();
    showOnly('view-survey');
    return;
  }
  // NEW or COLLECTING -> check-in screen
  $('checkinHello').textContent = `Chào ${userKey}`;
  renderSummary(payload.summary, payload.days_until_survey, 'trendChart', 'breakdownChart', 'statAvg', 'statDays');
  $('countdown').innerHTML =
    payload.summary.days_logged > 0
      ? `Còn <b>${payload.days_until_survey}</b> ngày nữa khảo sát sẽ mở khóa.`
      : 'Hãy bắt đầu bằng tấm ảnh đầu tiên hôm nay.';
  showOnly('view-checkin');
}

function moodChart(canvasId, existing, trend) {
  if (existing) existing.destroy();
  const ctx = $(canvasId);
  return new Chart(ctx, {
    type: 'line',
    data: {
      labels: trend.map((p) => p.date.slice(5)),
      datasets: [{
        label: 'Điểm cảm xúc',
        data: trend.map((p) => p.score),
        borderColor: '#f59e0b',
        backgroundColor: 'rgba(245,158,11,.15)',
        fill: true, tension: 0.35, pointRadius: 3,
      }],
    },
    options: {
      scales: { y: { min: -1, max: 1, ticks: { stepSize: 1 } } },
      plugins: { legend: { display: false } },
    },
  });
}

function donutChart(canvasId, existing, breakdown) {
  if (existing) existing.destroy();
  return new Chart($(canvasId), {
    type: 'doughnut',
    data: {
      labels: ['Happy', 'Neutral', 'Sad'],
      datasets: [{
        data: [breakdown.Happy, breakdown.Neutral, breakdown.Sad],
        backgroundColor: ['#34d399', '#fbbf24', '#fb7185'],
      }],
    },
    options: { plugins: { legend: { position: 'bottom' } } },
  });
}

function renderSummary(summary, daysUntil, trendId, breakdownId, avgId, daysId) {
  const band = BANDS[summary.band];
  $(avgId).textContent = summary.average === null ? '–' : summary.average.toFixed(2);
  $(avgId).style.color = band.color;
  $(daysId).textContent = summary.days_logged;
  if (trendId === 'trendChart') trendChart = moodChart(trendId, trendChart, summary.trend);
  else resultTrendChart = moodChart(trendId, resultTrendChart, summary.trend);
  if (breakdownId === 'breakdownChart') breakdownChart = donutChart(breakdownId, breakdownChart, summary.breakdown);
  else resultBreakdownChart = donutChart(breakdownId, resultBreakdownChart, summary.breakdown);
}

// ---- Identify ----
$('startBtn').addEventListener('click', async () => {
  const raw = $('userKey').value.trim();
  $('identifyErr').textContent = '';
  if (!raw) { $('identifyErr').textContent = 'Vui lòng nhập tên hoặc mã.'; return; }
  userKey = raw;
  try {
    const payload = await api(`/api/state?user_key=${encodeURIComponent(userKey)}`);
    userKey = payload.user_key;
    renderState(payload);
  } catch (e) { $('identifyErr').textContent = e.message; }
});

// ---- Check-in ----
$('pickBtn').addEventListener('click', () => $('photo').click());
$('photo').addEventListener('change', (ev) => {
  const file = ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => { $('preview').src = e.target.result; $('preview').style.display = 'block'; };
  reader.readAsDataURL(file);
});
$('checkinBtn').addEventListener('click', async () => {
  $('checkinErr').textContent = '';
  const file = $('photo').files[0];
  if (!file) { $('checkinErr').textContent = 'Vui lòng chọn ảnh trước.'; return; }
  const form = new FormData();
  form.append('user_key', userKey);
  form.append('image', file);
  try {
    const out = await api('/api/checkin', { method: 'POST', body: form });
    const pill = $('todayPill');
    pill.textContent = `${EMOJI[out.today.label]} Hôm nay: ${out.today.label} (${out.today.confidence}%)`;
    pill.classList.remove('hidden');
    $('countdown').innerHTML = `Còn <b>${out.days_until_survey}</b> ngày nữa khảo sát sẽ mở khóa.`;
    renderSummary(out.summary, out.days_until_survey, 'trendChart', 'breakdownChart', 'statAvg', 'statDays');
    if (out.state === 'SURVEY_READY') { startSurvey(); showOnly('view-survey'); }
  } catch (e) { $('checkinErr').textContent = e.message; }
});

// ---- Survey ----
let qIndex = 0;
const answers = {};
function startSurvey() {
  qIndex = 0;
  renderQuestion();
}
function renderQuestion() {
  const cfg = window.FEATURE_CONFIG;
  if (!cfg.length) return;
  const f = cfg[qIndex];
  const saved = answers[f.name] !== undefined ? answers[f.name] : Math.round((f.min + f.max) / 2);
  answers[f.name] = saved;
  $('qText').textContent = f.question;
  const range = $('qRange');
  range.min = f.min; range.max = f.max; range.step = f.step; range.value = saved;
  $('qVal').textContent = saved;
  range.oninput = () => { answers[f.name] = Number(range.value); $('qVal').textContent = range.value; };
  const pct = Math.round(((qIndex + 1) / cfg.length) * 100);
  $('qCounter').textContent = `Câu ${qIndex + 1}/${cfg.length}`;
  $('qPercent').textContent = `${pct}%`;
  $('qBar').style.width = `${pct}%`;
  $('qPrev').disabled = qIndex === 0;
  $('qNext').textContent = qIndex === cfg.length - 1 ? 'Xem kết quả' : 'Câu tiếp theo';
}
$('qPrev').addEventListener('click', () => { if (qIndex > 0) { qIndex--; renderQuestion(); } });
$('qNext').addEventListener('click', async () => {
  const cfg = window.FEATURE_CONFIG;
  if (qIndex < cfg.length - 1) { qIndex++; renderQuestion(); return; }
  $('surveyErr').textContent = '';
  try {
    const out = await api('/api/survey', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_key: userKey, ...answers }),
    });
    renderResult(out.result);
    showOnly('view-result');
  } catch (e) { $('surveyErr').textContent = e.message; }
});

// ---- Result ----
function renderResult(result) {
  const c = result.combined || {};
  $('verdictLevel').textContent = c.level || '—';
  $('verdictExplain').textContent = c.explanation || '';
  $('verdictRecs').innerHTML = (c.recommendations || []).map((r) => `<li>${r}</li>`).join('');
  $('rStress').textContent = result.stress.label;
  $('rRep').textContent = `${EMOJI[result.representative]} ${result.representative}`;
  $('rStressAnalysis').textContent = result.stress.analysis || '';
  renderSummary(result.summary, 0, 'resultTrend', 'resultBreakdown', 'rStress', 'rRep');
  // note: renderSummary overwrites rStress/rRep stat numbers with avg/days, so reset them:
  $('rStress').textContent = result.stress.label;
  $('rRep').textContent = `${EMOJI[result.representative]} ${result.representative}`;
}

// ---- Boot ----
showOnly('view-identify');
```

Note: in `renderResult`, the two result stat cells (`rStress`, `rRep`) intentionally show the stress label and representative emotion, not avg/days — so they are reassigned after `renderSummary` runs (which only needs the canvas IDs `resultTrend`/`resultBreakdown`). The `avgId`/`daysId` passed there (`rStress`/`rRep`) are immediately overwritten, which is harmless.

- [ ] **Step 2: Manual end-to-end verification (happy path)**

Run: `$env:DATABASE_URL='sqlite:///diary_dev.db'; python app.py`, open `http://localhost:5000/`.
Verify in the browser:
1. Identify card: enter a name → check-in screen appears with empty charts and "bắt đầu bằng tấm ảnh đầu tiên".
2. Pick an image, click "Ghi nhật ký hôm nay" → today pill shows an emotion + confidence, charts update, countdown shows "Còn N ngày".
3. A second check-in the same day → `total_entries` grows; the day stays one point on the trend line.

Expected: no console errors; charts render; countdown decreases logic is correct.

- [ ] **Step 3: Manual verification (survey unlock + result)**

To exercise the unlocked path without waiting 30 days, seed an old entry against the dev DB, then reload:

```bash
$env:DATABASE_URL='sqlite:///diary_dev.db'; python -c "import db, diary_repository as r; from datetime import datetime, timedelta, timezone; e=db.get_engine(); r.insert_entry(e,'demo','Happy',1,90.0,created_at=datetime.now(timezone.utc)-timedelta(days=35))"
```

Open the app, identify as `demo` → the **Survey** view should appear. Complete the 20 questions → the **Result** view shows the Mức verdict, stress label, representative emotion, and both charts. Reload and identify as `demo` again → it should go straight to the Result view (COMPLETE).

Expected: survey gating works, result renders, COMPLETE users skip straight to results.

- [ ] **Step 4: Run the full test suite**

Run: `python -m pytest -v`
Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add static/diary.js
git commit -m "feat: add diary frontend state machine and charts"
```

---

### Task 10: Documentation and deployment notes

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update the README**

Add a section to `README.md` documenting the diary:

```markdown
## Nhật ký cảm xúc 30 ngày (Emotion Diary)

Trang chính (`/`) là nhật ký cảm xúc: mỗi ngày người dùng nhập tên/mã và tải một
ảnh khuôn mặt; hệ thống suy luận cảm xúc (Happy/Neutral/Sad), **không lưu ảnh**,
chỉ lưu kết quả. Sau 30 ngày (tính từ lần ghi đầu tiên) khảo sát stress mở khóa và
sinh kết quả tổng hợp 4 mức.

### Biến môi trường bắt buộc
- `DATABASE_URL` — chuỗi kết nối Postgres của Supabase (hỗ trợ cả `postgres://`).
  Khi chạy thử cục bộ có thể dùng `sqlite:///diary_dev.db`.

### API nhật ký
- `GET /api/state?user_key=` — trạng thái hành trình + tóm tắt 30 ngày
- `POST /api/checkin` — multipart `user_key` + `image`, ghi nhật ký hôm nay
- `POST /api/survey` — JSON `user_key` + 20 câu trả lời, mở sau 30 ngày
- `GET /api/result?user_key=` — kết quả tổng hợp cuối cùng
```

- [ ] **Step 2: Verify the full suite once more and commit**

Run: `python -m pytest -q`
Expected: all green.

```bash
git add README.md
git commit -m "docs: document the 30-day emotion diary"
```

---

## Self-Review

**Spec coverage check (against `2026-06-27-emotion-diary-design.md`):**
- §3 identity (name/ID, case-insensitive) → `diary_logic.normalize_user_key` (Task 3), enforced in service/routes.
- §3 result-only storage, photo discarded → `diary_service.process_checkin` reads bytes, never persists image (Task 6).
- §3 both trend + breakdown → `build_summary` (Task 3), charts (Tasks 8–9).
- §3 Supabase Postgres + `DATABASE_URL` → `db.py` (Task 1), README (Task 10).
- §3 allow many/day, average the day → `daily_values` + `overall_average` (Task 3), repository has no unique constraint (Task 1, 5).
- §3 survey unlock 30 calendar days → `compute_state`/`days_until_survey` (Task 4), gating in service/route (Tasks 6–7).
- §3 final result reuses `combine_rule` → `build_result_payload` (Task 6).
- §4 module layout → Tasks 1–7 create exactly the spec's modules.
- §5 two tables → `db.py` (Task 1), exercised in Task 5.
- §6 lifecycle → Task 4.
- §7 aggregation incl. representative emotion & bands → Task 3.
- §8 Option 3 final screen (stress + summary + verdict) → Tasks 6 (payload) + 9 (render).
- §9 four endpoints → Task 7.
- §10 minimal wellness frontend replacing index.html → Tasks 8–9 + `home()` change (Task 7).
- §11 error handling (400 bad input, 503 model/DB, survey gating 409) → Task 7 routes.
- §12 testing (unit/integration/route) → Tasks 1, 3–7.
- §13 deps + URL normalization → Task 1, README Task 10.

No gaps found.

**Placeholder scan:** The only intentional "copy verbatim from app.py:NN-MM" references are in Task 2 (moving existing, in-repo working code) with exact line ranges — these are concrete, not undefined logic. All new logic is shown in full.

**Type consistency:** Summary dict keys (`trend`, `breakdown`, `average`, `band`, `representative`, `total_entries`, `days_logged`) are produced by `build_summary` (Task 3) and consumed identically in the service payloads (Task 6), routes (Task 7), and `diary.js` (Task 9). State strings (`NEW`/`COLLECTING`/`SURVEY_READY`/`COMPLETE`) are consistent across Tasks 4, 6, 7, 9. Endpoint paths (`/api/state`, `/api/checkin`, `/api/survey`, `/api/result`) match between Tasks 7 and 9. `combine_rule` output keys (`level`, `explanation`, `recommendations`) used in `renderResult` match the existing `rules.combine_rule` structure.
