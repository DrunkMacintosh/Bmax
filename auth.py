from __future__ import annotations

from functools import wraps

from flask import jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

MIN_PASSWORD_LEN = 8
SESSION_KEY = "user_key"


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


# Precomputed hash used to equalize login timing when a username does not exist,
# preventing user-enumeration via response-time differences.
_DUMMY_HASH = generate_password_hash("timing-equalization-placeholder")


def dummy_verify(password: str) -> None:
    check_password_hash(_DUMMY_HASH, password or "")


def validate_password(password: str) -> None:
    """Raise ValueError if the password does not meet the policy."""
    if not password or len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"Mật khẩu phải có ít nhất {MIN_PASSWORD_LEN} ký tự.")


def current_user_key() -> str | None:
    return session.get(SESSION_KEY)


def login_user(user_key: str) -> None:
    session[SESSION_KEY] = user_key


def logout_user() -> None:
    session.pop(SESSION_KEY, None)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user_key() is None:
            return jsonify({"ok": False, "message": "Vui lòng đăng nhập."}), 401
        return view(*args, **kwargs)

    return wrapped
