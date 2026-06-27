from __future__ import annotations

from datetime import date

LABEL_SCORES = {"Happy": 1, "Neutral": 0, "Sad": -1}
ALL_LABELS = ("Happy", "Neutral", "Sad")
POSITIVE_BAND = 0.33
NEGATIVE_BAND = -0.33
SURVEY_UNLOCK_DAYS = 30


MAX_USER_KEY_LEN = 120


def normalize_user_key(raw: str) -> str:
    key = (raw or "").strip().lower()
    if not key:
        raise ValueError("Tên/ID không được để trống.")
    if len(key) > MAX_USER_KEY_LEN:
        raise ValueError("Tên/ID quá dài (tối đa 120 ký tự).")
    return key


def label_to_score(label: str) -> int:
    if label not in LABEL_SCORES:
        raise ValueError(f"Nhãn cảm xúc không hợp lệ: {label!r}")
    return LABEL_SCORES[label]


def daily_values(entries: list[dict]) -> dict[date, float]:
    buckets: dict[date, list[int]] = {}
    for e in entries:
        buckets.setdefault(e["entry_date"], []).append(e["mood_score"])
    return {d: sum(scores) / len(scores) for d, scores in buckets.items()}


def overall_average(daily: dict[date, float]) -> float | None:
    if not daily:
        return None
    return round(sum(daily.values()) / len(daily), 3)


def average_band(average: float | None) -> str:
    if average is None:
        return "none"
    if average >= POSITIVE_BAND:
        return "positive"
    if average <= NEGATIVE_BAND:
        return "attention"
    return "mixed"


def representative_emotion(average: float | None) -> str:
    if average is None:
        return "Neutral"
    if average >= POSITIVE_BAND:
        return "Happy"
    if average <= NEGATIVE_BAND:
        return "Sad"
    return "Neutral"


def frequency_breakdown(entries: list[dict]) -> dict[str, int]:
    counts = {label: 0 for label in ALL_LABELS}
    for e in entries:
        if e["label"] in counts:
            counts[e["label"]] += 1
    return counts


def trend_series(daily: dict[date, float]) -> list[dict]:
    return [
        {"date": d.isoformat(), "score": round(daily[d], 3)}
        for d in sorted(daily.keys())
    ]


def build_summary(entries: list[dict]) -> dict:
    daily = daily_values(entries)
    average = overall_average(daily)
    return {
        "trend": trend_series(daily),
        "breakdown": frequency_breakdown(entries),
        "average": average,
        "band": average_band(average),
        "representative": representative_emotion(average),
        "total_entries": len(entries),
        "days_logged": len(daily),
    }


def days_until_survey(first_date: date | None, today: date) -> int:
    if first_date is None:
        return 0
    elapsed = (today - first_date).days
    return max(0, SURVEY_UNLOCK_DAYS - elapsed)


def compute_state(first_date: date | None, has_survey: bool, today: date) -> str:
    if has_survey:
        return "COMPLETE"
    if first_date is None:
        return "NEW"
    if (today - first_date).days >= SURVEY_UNLOCK_DAYS:
        return "SURVEY_READY"
    return "COLLECTING"
