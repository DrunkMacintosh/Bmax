# Password Login / Auth — Design Spec

**Date:** 2026-06-27
**Status:** Approved (ready for implementation)
**Base:** extends the 30-day emotion diary ([2026-06-27-emotion-diary-design.md](2026-06-27-emotion-diary-design.md))

## 1. Summary

Replace the diary's typed name/ID identity with required password-based accounts. Each account owns exactly one 30-day diary; the account username becomes the `user_key`. Open self-registration with username + password. Identity is carried by Flask's signed session cookie; the diary API endpoints derive the user from the session and ignore any client-supplied `user_key`. No data migration (nothing deployed yet).

## 2. Goals & Non-Goals

### Goals
- Required login; one account = one diary; username is the `user_key`.
- Open self-registration (username + password), auto-login on success.
- Server-side session auth via Flask signed cookie + Werkzeug password hashing.
- Protect all diary endpoints; identity comes from the session, never client input.
- Login/register/logout UI replacing the "type your name" screen.

### Non-Goals
- No email, password reset, OAuth, roles/admin (YAGNI — no email system).
- No migration of existing name-based diaries.
- Legacy `/predict_*` demo endpoints stay public (touch no user data).

## 3. Key Decisions

| Decision | Choice |
|---|---|
| Identity | Account username **is** the `user_key` (normalized strip+lower); login required |
| Registration | Open self-registration; auto-login after register |
| Mechanism | Flask signed-cookie session + Werkzeug `generate_password_hash`/`check_password_hash` |
| Session secret | `SECRET_KEY` env var, fail-fast if missing |
| Cookie flags | `HttpOnly`, `SameSite=Lax`, `Secure` in production |
| Password policy | Minimum 8 characters; generic login error (never reveal which field was wrong) |
| CSRF | `SameSite=Lax` + require `Content-Type: application/json` on state-changing POSTs (token upgrade noted) |

## 4. Schema — new `users` table

| column | type | notes |
|---|---|---|
| `id` | bigserial PK | |
| `username` | text, unique, indexed | normalized strip+lower; this is the `user_key` |
| `password_hash` | text | Werkzeug hash |
| `created_at` | timestamptz | default now() |

`emotion_entries.user_key` / `diary_surveys.user_key` continue to hold this username. Generic SQLAlchemy column types (runs on SQLite in tests).

## 5. Modules

- `auth.py` — `hash_password(pw) -> str`, `verify_password(pw, hash) -> bool`, `login_required` decorator (reads `session["user_key"]`, returns 401 JSON if absent), and a `current_user_key()` helper.
- `user_repository.py` — `create_user(engine, username, password_hash)`, `get_user(engine, username) -> dict | None`, `username_exists(engine, username) -> bool`.
- `auth_routes.py` — `create_auth_blueprint(engine)` exposing register/login/logout.
- `diary_routes.py` — modified: the four diary endpoints become `@login_required` and pass `current_user_key()` into the service instead of reading `user_key` from the request.

## 6. Endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/register` | `{username, password}` → validate (unique, ≥8 chars), hash, insert, set session. 409 on duplicate, 400 on weak/empty. |
| `POST` | `/api/login` | verify credentials, set `session["user_key"]`. 401 generic "Sai tên đăng nhập hoặc mật khẩu." |
| `POST` | `/api/logout` | clear session, 200. |
| `GET` | `/api/me` | `{username}` if logged in, else 401. Lets the frontend decide which view to show on load. |
| `GET/POST` | `/api/state`, `/api/checkin`, `/api/survey`, `/api/result` | now `@login_required`; identity from session. |

## 7. Frontend

The Identify (name) view becomes an **Auth view** with a login form and a register form (toggle link). On load, `diary.js` calls `GET /api/me`: if 200 → fetch `/api/state` and show the diary; if 401 → show the Auth view. After login/register success → load state. `diary.js` stops sending `user_key` (the cookie carries it). A "Đăng xuất" link calls `/api/logout` and returns to the Auth view. Same calm wellness styling.

## 8. Security

- `SECRET_KEY` from env; app refuses to start without it (signing key for sessions).
- `app.config`: `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE='Lax'`, `SESSION_COOKIE_SECURE=True` when not in debug.
- Werkzeug password hashing (scrypt/pbkdf2); never store or log plaintext.
- Generic login failure message; identical timing path for unknown-user vs bad-password where practical.
- Username normalized + length-capped (≤120, reuse diary_logic rules); password ≥8 chars.
- State-changing POSTs require JSON content-type; `SameSite=Lax` blocks cross-site form posts. CSRF-token upgrade path documented.
- Rate limiting on `/api/login` and `/api/register` recommended (brute force / signup spam) — flagged for follow-up with the broader rate-limit work.

## 9. Testing

- Unit: `hash_password`/`verify_password` round-trip; wrong password fails; weak-password rejection.
- Repository: `create_user` + `get_user` + duplicate detection on SQLite.
- Routes: register→auto-login; login success sets session; login failure → 401 generic; duplicate username → 409; logout clears session; **diary endpoints return 401 unauthenticated and use the session user_key, ignoring a forged `user_key` in the request body.**

## 10. Deployment

- Add `SECRET_KEY` env var (a long random string) on Render alongside `DATABASE_URL`.
- No new pip dependencies (Werkzeug ships with Flask).
