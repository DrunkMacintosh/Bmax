from __future__ import annotations

from flask import Blueprint, jsonify, request

import auth
import diary_logic as dl
import user_repository as users


def create_auth_blueprint(engine) -> Blueprint:
    bp = Blueprint("auth", __name__)

    @bp.post("/api/register")
    def register():
        payload = request.get_json(silent=True) or {}
        try:
            username = dl.normalize_user_key(payload.get("username", ""))
            auth.validate_password(payload.get("password", ""))
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        if users.username_exists(engine, username):
            return jsonify({"ok": False, "message": "Tên đăng nhập đã tồn tại."}), 409
        users.create_user(engine, username, auth.hash_password(payload["password"]))
        auth.login_user(username)
        return jsonify({"ok": True, "username": username})

    @bp.post("/api/login")
    def login():
        payload = request.get_json(silent=True) or {}
        try:
            username = dl.normalize_user_key(payload.get("username", ""))
        except ValueError:
            return jsonify({"ok": False, "message": "Sai tên đăng nhập hoặc mật khẩu."}), 401
        user = users.get_user(engine, username)
        password = payload.get("password", "")
        if user is None:
            auth.dummy_verify(password)  # equalize timing vs. the real-user path
            return jsonify({"ok": False, "message": "Sai tên đăng nhập hoặc mật khẩu."}), 401
        if not auth.verify_password(password, user["password_hash"]):
            return jsonify({"ok": False, "message": "Sai tên đăng nhập hoặc mật khẩu."}), 401
        auth.login_user(username)
        return jsonify({"ok": True, "username": username})

    @bp.post("/api/logout")
    def logout():
        auth.logout_user()
        return jsonify({"ok": True})

    @bp.get("/api/me")
    def me():
        user_key = auth.current_user_key()
        if user_key is None:
            return jsonify({"ok": False, "message": "Chưa đăng nhập."}), 401
        return jsonify({"ok": True, "username": user_key})

    return bp
