"""Flask blueprint for the judge demo.

The demo has no page of its own: it runs inside the real diary UI at ``/``,
driven by a client-side tour that swaps the app's API calls for these
endpoints. That way a judge sees the genuine interface, not a replica.

Deliberately takes no database engine: the demo must keep working when
DATABASE_URL is misconfigured, which is exactly when a live demo would
otherwise fail.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from flask import Blueprint, jsonify, request

import demo_scenarios
import demo_service as svc
import diary_logic as dl

# The stress model is injected as a duck-typed object exposing
# predict_proba(features) -> array-like of probabilities (real callers pass
# stress.H5DenseSurveyModel; tests pass a lightweight fake with the same
# shape), so a precise type isn't reasonable here.
StressModel = Any
NormalizeSurveyInput = Callable[[dict[str, Any]], Any]
CombineRule = Callable[[str, str], dict[str, Any]]

# The month a demo judge is shown. "mixed" reads as an ordinary person's
# month rather than a scripted extreme, and it leaves the judge's own survey
# answers as the variable that actually moves the final verdict.
DEMO_ROUTE = "mixed"


def _serialize_month(today: date) -> list[dict[str, Any]]:
    """The simulated days that sit between the judge's two real photos.

    The journey is thirty distinct days ending today: the judge's first photo
    is day 1 (``today - 29``), their last is day 30 (``today``), and these
    twenty-eight fill days 2..29 (``today - 28`` .. ``today - 1``).

    The dates are assigned here rather than taken from ``build_entries``,
    whose own dating places the whole month *before* today and would collide
    with day 1 — and ``build_summary`` groups by date, so a collision would
    silently yield 29 distinct days and never unlock the survey.
    """
    generated = demo_scenarios.build_entries(DEMO_ROUTE, today)
    first_gap_day = today - timedelta(days=len(generated))
    return [
        {
            "entry_date": (first_gap_day + timedelta(days=offset)).isoformat(),
            "label": entry["label"],
            "mood_score": entry["mood_score"],
        }
        for offset, entry in enumerate(generated)
    ]


def create_demo_blueprint(
    stress_model: StressModel,
    normalize_survey_input: NormalizeSurveyInput,
    stress_labels: list[str],
    combine_rule: CombineRule,
) -> Blueprint:
    bp = Blueprint("demo", __name__)

    @bp.get("/api/demo/month")
    def demo_month():
        """The synthetic month plus a set of plausible survey answers.

        Generated server-side so the band guarantee stays under test rather
        than being re-derived in untested JavaScript.
        """
        today = datetime.now(timezone.utc).date()
        return jsonify({
            "ok": True,
            "today": today.isoformat(),
            "entries": _serialize_month(today),
            "suggested_answers": demo_scenarios.build_answers(DEMO_ROUTE),
        })

    @bp.post("/api/demo/summary")
    def demo_summary():
        """The 30-day summary for a set of days, from the real build_summary.

        The tour feeds this straight into the diary UI's own chart renderer, so
        the demo's charts are produced by the same code the product uses rather
        than a JavaScript copy of the banding rules.
        """
        payload = request.get_json(silent=True) or {}
        try:
            entries = svc.parse_entries(payload.get("entries"))
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "summary": dl.build_summary(entries)})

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
