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
        payload = request.get_json(silent=True) or {}
        user_key = payload.get("user_key", "")
        answers = {k: v for k, v in payload.items() if k != "user_key"}
        try:
            out = svc.process_survey(
                engine, stress_model, combine_rule, normalize_survey_input,
                stress_labels, user_key, answers,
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
