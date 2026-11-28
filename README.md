# MAXA — 30-Day Emotion Diary

MAXA is a small Flask web app that turns a daily mood check-in into a 30-day
emotional-wellbeing journey. Each day the user uploads a face photo, an on-device
model infers an emotion (**Happy / Neutral / Sad**), and only the *result* is
stored — never the image. After 30 days a stress survey unlocks, and the app
combines the mood history with the survey into a final 4-level wellbeing readout.

It runs comfortably on a free 512 MB host because the emotion model is shipped as
an ONNX file and served with `onnxruntime` — no `torch` at runtime.

---

## ✨ Features

- **Daily emotion check-in** — upload a face photo, get Happy/Neutral/Sad with a confidence score. The photo is processed in memory and discarded; only the label/score is saved.
- **30-day journey** — a state machine tracks progress from the first entry; the UI charts the mood arc over time (Chart.js).
- **Stress survey** — a 20-question survey unlocks on day 30 and feeds a stress model.
- **Combined result** — mood history + survey are merged via a rule engine into a 4-level wellbeing result.
- **Accounts** — open self-registration (username + password ≥ 8 chars); one diary per account, identity read from a signed session cookie.
- **Portable storage** — SQLite locally, Postgres (Supabase) in production, same code.

---

## 🚀 Run it locally (easiest path)

You need **Python 3.11** (see `runtime.txt`).

### 1. Get the code
```bash
git clone https://github.com/DrunkMacintosh/Bmax.git
cd Bmax
```

### 2. Create a virtual environment & install deps

**Windows (PowerShell):**
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Set the two required environment variables

The app **will not start without `SECRET_KEY`** (it fails fast by design), and it
needs a database. For local use, point `DATABASE_URL` at a throwaway SQLite file.

**Windows (PowerShell):**
```powershell
$env:SECRET_KEY = "any-long-random-string-for-local-dev"
$env:DATABASE_URL = "sqlite:///diary_dev.db"
```

**macOS / Linux:**
```bash
export SECRET_KEY="any-long-random-string-for-local-dev"
export DATABASE_URL="sqlite:///diary_dev.db"
```

### 4. Start the server
```bash
python app.py
```

Open **http://localhost:5000** → register an account → start your diary. Done. 🎉

> The SQLite tables are created automatically on first boot — no migration step.

---

## 🔐 Environment variables

| Variable        | Required | Purpose                                                                                          |
| --------------- | :------: | ------------------------------------------------------------------------------------------------ |
| `SECRET_KEY`    |   Yes    | Signs the login session cookie. App refuses to start if missing.                                 |
| `DATABASE_URL`  |   Yes*   | SQLAlchemy connection string. Use `sqlite:///diary_dev.db` locally, Postgres in prod. Legacy `postgres://` is auto-upgraded to `postgresql://`. |
| `COOKIE_SECURE` |    No    | Set to `1` in production (HTTPS) so cookies are only sent over HTTPS. Leave unset for local http. |
| `PORT`          |    No    | Port to bind (defaults to `5000`).                                                               |

\* The prediction-only endpoints will still boot without a database, but the diary/auth features need it.

---

## 🌐 API

### Public
- `GET  /` — the diary UI
- `GET  /health` — model + label status
- `POST /predict_stress` — JSON survey → stress level
- `POST /predict_emotion` — multipart `image` → emotion label
- `POST /predict_combined` — `{survey_label, image_label}` → combined result

### Auth
- `POST /api/register` — `{username, password}`, auto-logs in
- `POST /api/login` — `{username, password}`
- `POST /api/logout`
- `GET  /api/me` — current user, or `401`

### Diary (login required)
- `GET  /api/state` — journey status + 30-day summary
- `POST /api/checkin` — multipart `image`, records today's entry
- `POST /api/survey` — JSON of 20 answers (unlocks after 30 days)
- `GET  /api/result` — final combined result

---

## 🧱 Architecture

| Layer | Files | Responsibility |
| --- | --- | --- |
| Models & rules | `emotion.py`, `stress.py`, `rules.py` | Inference + the combine/recommendation rules |
| Storage | `db.py`, `diary_repository.py`, `user_repository.py` | SQLAlchemy tables & data access |
| Domain logic | `diary_logic.py` | Mood scoring + the 30-day state machine (pure, easily tested) |
| Orchestration | `diary_service.py`, `diary_routes.py`, `auth.py`, `auth_routes.py` | Services + Flask blueprints |
| Web entry | `app.py` | Flask app, prediction endpoints, blueprint wiring |
| UI | `templates/diary.html`, `static/diary.js`, `static/style.css` | Minimal front end (Chart.js) |

### Emotion model (ONNX, lightweight)
The emotion model is an **InceptionResNetV1** (VGGFace2 face-pretrained backbone)
with a 3-class head: **88.9% test accuracy** on the combined
FER-2013 + AffectNet + RAF-DB dataset (v7 in the
[training repo](https://github.com/DrunkMacintosh/EFFICIENTNET_B0-for-emotion-recognition-of-FER-2013-dataset)).
It runs through **onnxruntime** (`model_weights.onnx`, ~94 MB) — no torch at
runtime, keeping the install small enough for a free 512 MB tier
(~340 MB peak for the whole app; the ONNX memory arena is turned off for this).

- Input: 160×160 RGB scaled to [-1, 1] (`emotion.preprocess`).
- The ONNX graph averages the photo with its horizontal mirror (test-time
  augmentation), the same way the model was evaluated.

Why both a `.pth` and a `.onnx`? Training produces a PyTorch `.pth`, which can
only be read with torch (a ~700 MB+ install). The app instead ships the `.onnx`
export, which the much smaller `onnxruntime` can run. The `.pth` is only needed
to regenerate the `.onnx`; it is ~112 MB (over GitHub's 100 MB limit), so it lives
in the private Hugging Face repo `Hieule1/face-emotion-retrain` (`v7/face_emotion_v7.pth`)
rather than here. To regenerate:

```bash
pip install torch torchvision onnx onnxruntime
pip install facenet-pytorch --no-deps
python tools/convert_to_onnx.py path/to/face_emotion_v7.pth
```

---

## 🧪 Tests

```bash
pip install -r requirements.txt
pytest
```

The suite covers domain logic, repositories, services, routes, and auth.
`tests/test_domain.py` exercises the real models (needs `onnxruntime` + `h5py`,
both already in `requirements.txt`).

---

## ☁️ Deploy to Render

The repo ships a `render.yaml` blueprint.

1. Push to GitHub.
2. Render → **New +** → **Web Service** → pick the repo. Render reads `render.yaml`.
3. Set `DATABASE_URL` (your Supabase Postgres string) in the dashboard. `SECRET_KEY` is auto-generated and `COOKIE_SECURE=1` is preset.
4. Deploy.

Manual config (if not using the blueprint):
- **Build:** `pip install -r requirements.txt`
- **Start:** `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 120`

---

## 🛠️ Notes

- A one-command local launcher is included for demos: `python demo_server.py`
  auto-sets a dev `SECRET_KEY` + SQLite and serves on port `5050`.
- If your real model labels differ in order, edit `STRESS_LABELS` in `stress.py`
  and `EMOTION_LABELS` in `emotion.py`.
- Face uploads are capped at 10 MB to limit memory-exhaustion / decompression-bomb risk.
</content>
</invoke>
