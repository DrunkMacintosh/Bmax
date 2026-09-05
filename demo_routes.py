"""Flask blueprint for the judge demo.

Deliberately takes no database engine: the demo must keep working when
DATABASE_URL is misconfigured, which is exactly when a live demo would
otherwise fail.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Callable

from flask import Blueprint, jsonify, render_template, request

import demo_scenarios
import demo_service as svc

# The stress model is injected as a duck-typed object exposing
# predict_proba(features) -> array-like of probabilities (real callers pass
# stress.H5DenseSurveyModel; tests pass a lightweight fake with the same
# shape), so a precise type isn't reasonable here.
StressModel = Any
NormalizeSurveyInput = Callable[[dict[str, Any]], Any]
CombineRule = Callable[[str, str], dict[str, Any]]


def _serialize_scenarios(today: date) -> dict:
    return {
        route: [
            {
                "entry_date": entry["entry_date"].isoformat(),
                "label": entry["label"],
                "mood_score": entry["mood_score"],
            }
            for entry in demo_scenarios.build_entries(route, today)
        ]
        for route in demo_scenarios.ROUTE_MIX
    }


def create_demo_blueprint(
    stress_model: StressModel,
    normalize_survey_input: NormalizeSurveyInput,
    stress_labels: list[str],
    combine_rule: CombineRule,
    feature_config: list[dict[str, Any]],
) -> Blueprint:
    bp = Blueprint("demo", __name__)

    @bp.get("/demo")
    def demo_page():
        today = datetime.now(timezone.utc).date()
        return render_template(
            "demo.html",
            feature_config=feature_config,
            scenarios=_serialize_scenarios(today),
            scenario_answers={
                route: demo_scenarios.build_answers(route)
                for route in demo_scenarios.ROUTE_MIX
            },
            today=today.isoformat(),
        )

    @bp.post("/api/demo/result")
    def demo_result():
        payload = request.get_json(silent=True) or {}
        try:
            entries = svc.parse_entries(payload.get("entries"))
            answers = svc.parse_answers(payload.get("answers"))
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400

        try:
            result = svc.build_demo_result(
                stress_model, normalize_survey_input, stress_labels, combine_rule,
                entries, answers,
            )
        except Exception as exc:
            print(f"[ERROR] demo_result: {exc}")
            return jsonify({
                "ok": False,
                "message": "Lỗi xử lý demo. Vui lòng thử lại.",
            }), 500

        return jsonify({"ok": True, **result})

    return bp
