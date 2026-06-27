import pytest
from flask import Flask

import auth
import user_repository as users
from auth_routes import create_auth_blueprint


def test_hash_and_verify_roundtrip():
    h = auth.hash_password("correct horse")
    assert h != "correct horse"
    assert auth.verify_password("correct horse", h) is True
    assert auth.verify_password("wrong", h) is False


def test_validate_password_rejects_short():
    with pytest.raises(ValueError):
        auth.validate_password("short")
    auth.validate_password("longenough")  # 10 chars, no raise


def test_user_repository_create_and_get(sqlite_engine):
    assert users.username_exists(sqlite_engine, "lan") is False
    users.create_user(sqlite_engine, "lan", auth.hash_password("password1"))
    assert users.username_exists(sqlite_engine, "lan") is True
    row = users.get_user(sqlite_engine, "lan")
    assert row["username"] == "lan"
    assert auth.verify_password("password1", row["password_hash"]) is True


def _client(engine):
    app = Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(create_auth_blueprint(engine))
    return app.test_client()


def test_register_logs_in_and_me_works(sqlite_engine):
    client = _client(sqlite_engine)
    resp = client.post("/api/register", json={"username": "Lan", "password": "password1"})
    assert resp.status_code == 200
    assert resp.get_json()["username"] == "lan"
    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.get_json()["username"] == "lan"


def test_register_rejects_weak_password(sqlite_engine):
    client = _client(sqlite_engine)
    resp = client.post("/api/register", json={"username": "lan", "password": "short"})
    assert resp.status_code == 400


def test_register_duplicate_returns_409(sqlite_engine):
    client = _client(sqlite_engine)
    client.post("/api/register", json={"username": "lan", "password": "password1"})
    resp = client.post("/api/register", json={"username": "Lan", "password": "password2"})
    assert resp.status_code == 409


def test_login_success_and_failure(sqlite_engine):
    client = _client(sqlite_engine)
    client.post("/api/register", json={"username": "lan", "password": "password1"})
    client.post("/api/logout")
    ok = client.post("/api/login", json={"username": "Lan", "password": "password1"})
    assert ok.status_code == 200
    bad = client.post("/api/login", json={"username": "lan", "password": "nope"})
    assert bad.status_code == 401
    assert "Sai tên đăng nhập hoặc mật khẩu" in bad.get_json()["message"]
    unknown = client.post("/api/login", json={"username": "ghost", "password": "whatever"})
    assert unknown.status_code == 401


def test_logout_clears_session(sqlite_engine):
    client = _client(sqlite_engine)
    client.post("/api/register", json={"username": "lan", "password": "password1"})
    client.post("/api/logout")
    assert client.get("/api/me").status_code == 401


def test_me_requires_login(sqlite_engine):
    client = _client(sqlite_engine)
    assert client.get("/api/me").status_code == 401
