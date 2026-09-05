# MAXA Judge Demo — Design

**Date:** 2026-09-05
**Status:** Approved design, ready for implementation planning

---

## 1. Problem

MAXA is a 30-day emotional-wellbeing journey: a daily face photo feeds an emotion
model, and after 30 days a stress survey unlocks and combines with the mood
history into a final verdict.

A competition judge has minutes, not a month. They need to see the whole product
story — emotion model, stress model, combination rule — in a single sitting, and
understand what they are looking at while it happens.

## 2. Goals

- A judge experiences the full pipeline end to end in a few minutes.
- Both AI models genuinely run on the judge's own input. Nothing is faked.
- Every step is explained, in Vietnamese, before it happens. A judge who has
  never seen the product understands what the app is doing at all times.
- The demo cannot break in front of a judge.

## 3. Non-goals

- Demonstrating persistence or the 30-day state machine. The demo is stateless
  by design; see Decision D2.
- Replacing the real app. The existing diary flow is untouched.
- Multi-language support. Vietnamese only, matching the existing UI.

---

## 4. User flow

Nine steps. Each is preceded by a Vietnamese modal that explains what is about to
happen and why, then the judge acts.

| # | Step | What the modal explains |
|---|------|-------------------------|
| 1 | Judge clicks **"Thử bản demo"** on the login screen | What MAXA is; what they are about to do |
| 2 | **Day 1 photo** — camera or bundled sample face | This is a real AI model reading their face |
| 3 | Detected emotion shown (label + confidence) | What the model found; only the label is kept, never the photo |
| 4 | **Judge picks a route**: Tháng tốt / Tháng khó khăn / Tháng hỗn hợp | Why we simulate — nobody can wait 30 days |
| 5 | Days 2–29 animate onto the chart (~3–4s) | We are simulating 28 days of check-ins |
| 6 | **Day 30 photo** — camera or sample face | The final day is really them again |
| 7 | Survey auto-fills with an animation matching the chosen route | Answers reflect the month they picked; any slider can be adjusted |
| 8 | Final verdict + combination rule table | How emotion history and stress score combined |
| 9 | **"Thử kịch bản khác"** restarts with a different route | — |

Totals: 2 real photos (day 1, day 30) + 28 synthetic days = 30 days.

---

## 5. Architecture

### 5.1 Stateless by construction

The demo writes nothing and reads nothing from Postgres. There is no login, no
account, no row, no cleanup job, and no shared state. Ten judges at once are ten
independent browser sessions.

This is possible because three existing endpoints are defined directly on `app`
in `app.py`, outside the database-guarded blueprints, and are already public:

- `POST /predict_emotion` — image → emotion label + confidence
- `POST /predict_stress` — 20 answers → stress label + confidence
- `POST /predict_combined` — labels → combined verdict

The demo calls `POST /predict_emotion` directly for both photos. It does **not**
call the other two: the verdict needs the stress score, the mood summary and the
combination applied together against the same entry list, so a single new
endpoint (§5.3) does all three server-side in one round trip. The existence of
those two public endpoints is what proves the pattern is safe — inference on this
app has never required a database.

### 5.2 Files

New:

- `templates/demo.html` — served at `GET /demo`
- `static/demo.js` — flow controller, scenario generator, animations
- `static/demo.css` — modal and tutorial styling

Changed:

- `static/camera.js` — **extracted** from `diary.js`, then shared by both

The camera extraction is the only change to working code. `getUserMedia`,
`facingMode` switching, and the permission-denied fallback are the most
failure-prone logic in the frontend and the likeliest thing to break on an
unknown venue laptop. One implementation used twice is safer than two that drift.
Everything else in `diary.js` is untouched; the real app behaves exactly as it
does today.

### 5.3 New endpoint

```
POST /api/demo/result
Request:  { entries: [{entry_date, label, mood_score}, ...], answers: {q1..q20} }
Response: { ok, stress: {...}, summary: {...}, combined: {...}, representative }
```

`entry_date` is required on every entry and must be an ISO date string, which the
handler parses to a `date` before passing the list on. `build_summary` groups by
`entry_date` to compute the daily averages and the trend series
(`diary_logic.daily_values`), so omitting it raises `KeyError`. The browser
generates the 30 dates as the 29 days preceding today plus today itself, matching
the 30-day window the real app reads.

The handler contains **no new business logic**. It calls the existing, already
pure and database-free functions:

- `diary_logic.build_summary(entries)`
- `stress.normalize_survey_input(answers)`
- `stress.stress_model.predict_proba(...)`
- `rules.combine_rule(stress_label, representative)`
- `rules.survey_analysis`, `rules.survey_recommendations`

Because the verdict comes from the same code the real product uses, the demo
cannot silently diverge from real behaviour.

### 5.4 Validation

All of the following are currently missing and are required regardless of the
demo:

- `entries` capped at 60 items
- `label` restricted to `Happy` / `Neutral` / `Sad`
- All 20 answers required, numeric, within 0–5

The last item closes a real defect: `normalize_survey_input` currently defaults
any missing answer to `0` and never validates completeness, so an empty survey
returns a confident-looking "Normal" verdict derived from nothing.

---

## 6. Scenarios

Each route targets a mood average far enough from the band edges that the judge's
two real photos cannot flip the promised outcome. Bands are ±0.33
(`diary_logic.POSITIVE_BAND` / `NEGATIVE_BAND`).

Daily scores are integers (`Happy` +1, `Neutral` 0, `Sad` −1), so a route target is
approximated by the mix of labels rather than hit exactly.

| Route | Target avg | Mix (of 28) | Worst case after 2 opposite photos | Resulting band |
|-------|-----------|-------------|-------------------------------------|----------------|
| Tháng tốt | +0.60 | 22 Happy / 6 Sad | **+0.467** | `positive` → Happy |
| Tháng khó khăn | −0.60 | 6 Happy / 22 Sad | **−0.467** | `attention` → Sad |
| Tháng hỗn hợp | 0.00 | 14 Happy / 14 Sad | **±0.067** | `mixed` → Neutral |

These worst-case figures are measured, not estimated: each was run through the
real `diary_logic.build_summary` with two maximally opposed photos appended, and
every case landed in the intended band with margin against the ±0.33 threshold.
The implementation plan should keep that check as a unit test. A judge pulling the most exaggerated
face possible still gets the outcome their chosen route promised, so the demo
never contradicts itself.

The same route also drives the survey auto-fill: low answers for Tháng tốt, high
for Tháng khó khăn, mid for Tháng hỗn hợp. One choice drives the whole narrative.

---

## 7. Failure modes and mitigations

| Risk | Mitigation |
|------|------------|
| Database unavailable | Eliminated — the demo never touches it |
| Camera denied or absent | Three bundled sample faces, offered always, not only on failure |
| Concurrent judges | Eliminated — no shared state |
| Blank survey submitted | Validation rejects it (§5.4) |
| Animation stutters on a slow machine | Every animation skippable; `prefers-reduced-motion` respected |
| Render free-tier cold start (~30s) | Welcome modal renders while the container wakes |
| Judge loses track of what is happening | Modals gate every step |

---

## 8. Testing

- Unit tests for the scenario generator, asserting the §6 band math holds against
  adversarial photo inputs (e.g. two `Sad` photos on the Tháng tốt route).
- Unit tests for `/api/demo/result` validation: oversized `entries`, bad labels,
  missing answers, out-of-range answers.
- Manual pass on the deployed URL under three conditions: camera allowed, camera
  denied, and a throttled connection.

---

## 9. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D1 | One-click entry, no account | Zero friction; every judge isolated automatically |
| D2 | Stateless, no database | Removes the most fragile dependency from a live demo |
| D3 | Judge picks the route; photos are honest entries | Transparent — the month is clearly simulated, the face is not |
| D4 | Two real photos (day 1 and day 30) | Immediate payoff at the start, real anchor at the end |
| D5 | Modal overlays between steps | Chosen for guaranteed comprehension over inline narration |
| D6 | Animated month fill and survey fill | Makes the time-skip visible rather than something to miss |
| D7 | Vietnamese only | Matches the existing UI and survey questions |
| D8 | Reuse real logic via one pure endpoint | Demo verdict cannot drift from product verdict |

---

## 10. Open tasks

1. **Source three sample face images** (happy / neutral / sad). These must be
   AI-generated or permissively licensed — never photos of real people used
   without rights. Until supplied, the demo falls back to camera and gallery
   upload only, which is a live-demo risk.
2. **Assumption to confirm:** sliders remain adjustable after the auto-fill
   animation, so a judge can prove the model reacts to their input. Locking them
   would make the demo more scripted but less convincing.

---

## 11. Dependency

The demo itself does not need the database, but the surrounding site does.
`DATABASE_URL` on the Render service currently points at an unsubstituted
placeholder host, so the auth and diary blueprints fail to register and the real
app's login is dead. That must be fixed before judging, independently of this
work.
