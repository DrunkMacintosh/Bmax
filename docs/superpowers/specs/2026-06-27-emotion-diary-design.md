# Emotion Diary — Design Spec

**Date:** 2026-06-27
**Status:** Approved (ready for implementation planning)
**Base project:** `bmaxs/` — Flask app (MAXA) for student stress + emotion detection

## 1. Summary

Extend the existing stateless MAXA app into a stateful **30-day emotion diary**. Each day a user submits a face photo; the app runs emotion inference (Happy / Neutral / Sad), discards the photo, and stores only the result in a persistent database. Over a rolling 30-day window the app builds a mood-trend line and a frequency breakdown. **30 calendar days after the user's first check-in**, the existing 20-question stress survey unlocks; completing it produces a final combined result. A new minimal frontend replaces the existing `index.html` and drives the whole journey.

## 2. Goals & Non-Goals

### Goals
- Daily face-photo check-in → emotion inference → persisted result (no photo stored).
- Per-user history keyed by a typed name/ID (no accounts, no passwords).
- 30-day mood-score trend line **and** emotion frequency breakdown.
- Overall average mood score over the window.
- Survey unlocks 30 calendar days after first check-in; final result reuses existing logic.
- New minimal, intentional frontend replacing the old standalone page.

### Non-Goals
- No accounts, passwords, or authentication (name/ID only).
- No photo or thumbnail storage — images are analyzed in memory and discarded.
- No new, unvalidated scoring rubric — the final verdict reuses the existing `combine_rule`.
- The diary logs emotion only; it does not collect the survey during the 30-day window.
- The old standalone page is retired (not preserved at a path).

## 3. Key Decisions

| Decision | Choice |
|---|---|
| Identity | Multiple users, no login — typed name/ID, matched case-insensitively |
| What is stored | Result only (label, mood_score, confidence, date). Photo discarded. |
| Averaging | Both: mood-score trend line + frequency breakdown |
| Persistence | Supabase Postgres (managed, persistent) via `DATABASE_URL` |
| Per-day rule | Allow many submissions per day; a day's value = average of that day's mood scores |
| Survey unlock | 30 calendar days after the user's first check-in |
| Final result | Option 3 — show stress panel + 30-day summary + combined Mức I–IV verdict (verdict reuses `combine_rule`) |
| Frontend | New minimal site replaces `index.html` at `/`; predict logic exposed as APIs |
| Architecture | Approach B — pragmatic layered modules |

## 4. Architecture (Approach B — layered modules)

The existing stress/emotion/combined prediction logic is preserved and reused. New focused modules are added; `app.py` registers a diary blueprint and is slimmed by extracting the emotion model.

```
bmaxs/
  app.py               # registers diary blueprint; slimmed (emotion model extracted)
  emotion.py           # NEW: EmotionModelWrapper extracted from app.py (shared inference)
  db.py                # NEW: SQLAlchemy engine + table defs; reads DATABASE_URL (fail-fast)
  diary_repository.py  # NEW: data access (insert entry, fetch window, first check-in, survey)
  diary_service.py     # NEW: aggregation, lifecycle state, mood mapping, final-result assembly
  diary_routes.py      # NEW: Flask blueprint — /api/state, /api/checkin, /api/survey, /api/result
  templates/
    diary.html         # NEW: state-driven minimal site (replaces index.html as '/')
  static/
    diary.js           # NEW: capture/upload photo, fetch state, render Chart.js charts
    style.css          # existing look reused/adapted
```

**Rationale:** isolates the new *stateful* concern (identity, persistence, aggregation) into small testable units; reuses the existing models through a single seam (`emotion.py`), so the "temporary" image model can be swapped in one place.

## 5. Data Model (Supabase Postgres)

### Table `emotion_entries`
| column | type | notes |
|---|---|---|
| `id` | bigserial PK | |
| `user_key` | text | normalized: trimmed + lowercased |
| `label` | text | `Happy` / `Neutral` / `Sad` |
| `mood_score` | smallint | `+1 / 0 / -1`, derived from `label` |
| `confidence` | real | model confidence % |
| `created_at` | timestamptz | default `now()` |
| `entry_date` | date | derived from `created_at` (server-local date) |

Index: `(user_key, entry_date)`. **No unique constraint** — multiple rows per day are expected.

### Table `diary_surveys`
| column | type | notes |
|---|---|---|
| `id` | bigserial PK | |
| `user_key` | text | normalized |
| `taken_at` | timestamptz | default `now()` |
| `stress_label` | text | from the stress model |
| `stress_confidence` | real | % |

Presence of a row marks the journey as COMPLETE and lets returning users re-view their final result. (One survey per user for v1; if re-takes are ever needed, take the latest row.)

## 6. Journey Lifecycle (derived, not stored as a flag)

Computed in `diary_service` from `first_check_in_date` and whether a survey row exists:

```
NEW          no entries yet                              → identify + first check-in
COLLECTING   first entry < 30 calendar days ago          → daily check-in + live charts + countdown
SURVEY_READY ≥30 days since first entry, no survey row    → prompt the 20-question survey
COMPLETE     survey row exists                            → final result page (Option 3)
```

Unlock test: `today - first_check_in_date >= 30 days` (calendar days, server-local). State is recomputed on each request; nothing trusts a client-supplied flag.

## 7. Aggregation Logic (`diary_service`)

Window = the rolling **last 30 calendar days**. Partial windows are valid (average over days that have data).

- **Mood mapping:** `Happy → +1`, `Neutral → 0`, `Sad → -1`.
- **Daily value:** mean of that day's `mood_score`s (retakes on one day don't inflate the day).
- **Trend line:** `[(date, daily_value)]` for each day with data → line/area chart.
- **Overall average mood score:** mean of the *daily values* (each day weighted equally regardless of submission count) → single number in `[-1, +1]`.
- **Average label band:** `≥ +0.33 → "Mostly positive"`, `≤ -0.33 → "Needs attention"`, else `"Mixed/neutral"`.
- **Frequency breakdown:** count of entries per label across the window → pie/doughnut chart.
- **Representative emotion (for final verdict):** from the overall average — `≥ +0.33 → Happy`, `≤ -0.33 → Sad`, else `Neutral`.

## 8. Final Result (Option 3, COMPLETE state)

On `POST /api/survey`, the existing `H5DenseSurveyModel` scores the 20 answers → `stress_label`; a `diary_surveys` row is saved. The result page then shows, side by side:

1. **Stress panel** — survey stress label, confidence, existing analysis + recommendations.
2. **30-day emotion summary** — trend line, frequency breakdown, average mood score + band.
3. **Combined verdict** — feed `(stress_label, representative_emotion)` into the existing `combine_rule` → Mức I–IV level with its explanation and recommendations.

No new combination rules are invented; the trend the user built remains visible alongside the single verdict.

## 9. API Endpoints (diary blueprint)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/state?user_key=` | Returns current lifecycle state + summary data for that user |
| `POST` | `/api/checkin` | multipart `user_key` + `image` → emotion inference, insert entry, return today's result + refreshed summary |
| `POST` | `/api/survey` | JSON `user_key` + 20 answers → stress inference, save survey, return final combined result |
| `GET` | `/api/result?user_key=` | Returns the final combined result for a COMPLETE user |

Existing routes: the original predict endpoints may remain as internal/back-compat APIs; the new frontend uses the `/api/*` endpoints above. The old `index.html` route is replaced by the diary site.

## 10. Frontend (minimal, replaces `index.html`)

One cohesive, state-driven site. No build step: server-rendered `diary.html` + vanilla `diary.js` + Chart.js via CDN.

**Design direction — calm wellness aesthetic:** generous whitespace, a single accent color, one display font + one text font, soft cards, charts as the visual centerpiece. Deliberately minimal, not generic gray-on-white template.

Sections rendered by lifecycle state:
- **Identify** (NEW) — name/ID entry.
- **Check-in** (COLLECTING) — capture/upload photo → today's emotion + growing 30-day trend & breakdown + "N days until your survey unlocks."
- **Survey** (SURVEY_READY) — the existing 20 questions.
- **Result** (COMPLETE) — stress panel + 30-day summary + combined Mức I–IV verdict.

## 11. Error Handling & Validation

- `DATABASE_URL` validated at startup — fail fast if missing.
- Missing/blank `user_key` → 400 with a clear message.
- No image / unreadable image → 400 (reuse existing emotion-endpoint guards).
- Emotion model not loaded (`available == False`) → 503 with a friendly message.
- Stress model error on survey → 400/503 as appropriate.
- DB unreachable → 503; the check-in/survey is rejected, never silently dropped.
- `/api/survey` rejected if state is not SURVEY_READY or COMPLETE (avoid premature surveys).

## 12. Testing

- **Unit (pure functions):** mood mapping, daily-value averaging (incl. multi-photo day), overall average, average band, representative emotion, lifecycle state (empty / mid-journey / day-30 boundary / complete).
- **Integration:** `diary_repository` against a test Postgres (SQLite fallback acceptable for CI) — insert + fetch-window + first-check-in + survey save/fetch.
- **Route:** `/api/state`, `/api/checkin`, `/api/survey`, `/api/result` with the emotion + stress models mocked.
- Target the project's 80% coverage standard for new modules.

## 13. Deployment Notes

- Add `SQLAlchemy` + `psycopg2-binary` to `requirements.txt`.
- Set `DATABASE_URL` to the Supabase Postgres connection string (prefer the connection-pooler URL on Render's free tier).
- `render.yaml` unchanged except dependency install; `gunicorn app:app` start command remains.
