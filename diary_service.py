from __future__ import annotations

import io
from datetime import datetime, timezone

import numpy as np
from PIL import Image

import diary_logic as dl
import diary_repository as repo
from rules import survey_analysis, survey_recommendations

# Reject absurdly large images before handing them to the model (DoS / decompression-bomb guard).
MAX_IMAGE_EDGE = 4096


class SurveyNotUnlocked(Exception):
    """Raised when a survey is submitted before the 30-day unlock."""


def _today(today):
    return today or datetime.now(timezone.utc).date()


def _state_for(engine, user_key, today) -> str:
    first = repo.first_checkin_date(engine, user_key)
    logged = repo.count_logged_days(engine, user_key)
    return dl.compute_state(first, repo.has_survey(engine, user_key), today, logged)


def get_state_payload(engine, raw_user_key, today=None) -> dict:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    first = repo.first_checkin_date(engine, user_key)
    logged = repo.count_logged_days(engine, user_key)
    state = dl.compute_state(first, repo.has_survey(engine, user_key), today, logged)
    summary = dl.build_summary(repo.fetch_window_entries(engine, user_key, today=today))
    # The combined verdict needs combine_rule, which is injected at the route layer.
    # The route fills payload["result"] for COMPLETE users; keep this independent of the rule.
    return {
        "ok": True,
        "state": state,
        "user_key": user_key,
        "days_until_survey": dl.days_until_survey(first, today, logged),
        "summary": summary,
        "result": None,
    }


def process_checkin(engine, emotion_model, raw_user_key, image_bytes, today=None) -> dict:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    image = Image.open(io.BytesIO(image_bytes))
    if image.width > MAX_IMAGE_EDGE or image.height > MAX_IMAGE_EDGE:
        raise ValueError("Ảnh quá lớn. Vui lòng dùng ảnh nhỏ hơn 4096px mỗi cạnh.")
    prediction = emotion_model.predict(image)
    label = prediction["label"]
    score = dl.label_to_score(label)
    repo.insert_entry(engine, user_key, label, score, prediction["confidence"])
    first = repo.first_checkin_date(engine, user_key)
    logged = repo.count_logged_days(engine, user_key)
    summary = dl.build_summary(repo.fetch_window_entries(engine, user_key, today=today))
    return {
        "ok": True,
        "today": {"label": label, "confidence": prediction["confidence"], "score": score},
        "state": dl.compute_state(first, repo.has_survey(engine, user_key), today, logged),
        "days_until_survey": dl.days_until_survey(first, today, logged),
        "summary": summary,
    }


def process_survey(engine, stress_model, combine_rule, normalize_survey_input,
                   stress_labels, raw_user_key, answers, today=None) -> dict:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    state = _state_for(engine, user_key, today)
    if state not in ("SURVEY_READY", "COMPLETE"):
        raise SurveyNotUnlocked("Khảo sát chưa mở khóa. Cần đủ 30 ngày kể từ lần ghi nhật ký đầu tiên.")
    probs = stress_model.predict_proba(normalize_survey_input(answers))[0]
    idx = int(np.argmax(probs))
    stress_label = stress_labels[idx]
    confidence = round(float(probs[idx]) * 100, 2)
    repo.save_survey(engine, user_key, stress_label, confidence)
    return {"ok": True, "result": build_result_payload(engine, combine_rule, user_key, today=today)}


def build_result_payload(engine, combine_rule, raw_user_key, today=None) -> dict | None:
    user_key = dl.normalize_user_key(raw_user_key)
    today = _today(today)
    survey = repo.fetch_survey(engine, user_key)
    if survey is None:
        return None
    summary = dl.build_summary(repo.fetch_window_entries(engine, user_key, today=today))
    representative = summary["representative"]
    stress_label = survey["stress_label"]
    color, icon, analysis = survey_analysis(stress_label)
    combined = combine_rule(stress_label, representative) if combine_rule else None
    return {
        "stress": {
            "label": stress_label,
            "confidence": survey["stress_confidence"],
            "color": color,
            "icon": icon,
            "analysis": analysis,
            "recommendations": survey_recommendations(stress_label),
        },
        "summary": summary,
        "combined": combined,
        "representative": representative,
    }
