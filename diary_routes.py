from __future__ import annotations

from flask import Blueprint, jsonify, request

import diary_service as svc
from auth import current_user_key, login_required


def create_diary_blueprint(engine, emotion_model, stress_model, combine_rule,
                           normalize_survey_input, stress_labels) -> Blueprint:
    bp = Blueprint("diary", __name__)

    @bp.get("/api/state")
    @login_required
    def state():
        user_key = current_user_key()
        payload = svc.get_state_payload(engine, user_key)
        # fill combined verdict for COMPLETE users
        if payload["state"] == "COMPLETE":
            payload["result"] = svc.build_result_payload(engine, combine_rule, user_key)
        return jsonify(payload)

    @bp.post("/api/checkin")
    @login_required
    def checkin():
        if "image" not in request.files or request.files["image"].filename == "":
            return jsonify({"ok": False, "message": "Bạn chưa chọn ảnh khuôn mặt."}), 400
        try:
            image_bytes = request.files["image"].read()
            payload = svc.process_checkin(engine, emotion_model, current_user_key(), image_bytes)
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        except RuntimeError as exc:  # emotion model not loaded
            return jsonify({"ok": False, "message": str(exc)}), 503
        return jsonify(payload)

    @bp.post("/api/survey")
    @login_required
    def survey():
        payload = request.get_json(silent=True) or {}
        answers = {k: v for k, v in payload.items() if k != "user_key"}
        try:
            out = svc.process_survey(
                engine, stress_model, combine_rule, normalize_survey_input,
                stress_labels, current_user_key(), answers,
            )
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        except svc.SurveyNotUnlocked as exc:
            return jsonify({"ok": False, "message": str(exc)}), 409
        return jsonify(out)

    @bp.get("/api/result")
    @login_required
    def result():
        payload = svc.build_result_payload(engine, combine_rule, current_user_key())
        if payload is None:
            return jsonify({"ok": False, "message": "Chưa có kết quả khảo sát."}), 404
        return jsonify({"ok": True, "result": payload})

    return bp
