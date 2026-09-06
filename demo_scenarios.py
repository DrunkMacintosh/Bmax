"""Synthetic month generation for the judge demo.

Pure and database-free. Each route targets a mood average far enough from the
±0.33 band edges that the judge's two real photos cannot flip the outcome the
route promised — see tests/test_demo_scenarios.py for the guarantee.
"""
from __future__ import annotations

from datetime import date, timedelta

import diary_logic as dl
from stress import FEATURE_CONFIG

SYNTHETIC_DAYS = 28
JOURNEY_DAYS = 30

# route -> (happy days, sad days) out of SYNTHETIC_DAYS
ROUTE_MIX: dict[str, tuple[int, int]] = {
    "good": (22, 6),
    "hard": (6, 22),
    "mixed": (14, 14),
}

# Survey field name -> (min, max), read once from the live feature config so
# build_answers never invents a value a field cannot actually hold.
_FIELD_RANGE: dict[str, tuple[int, int]] = {
    item["name"]: (item["min"], item["max"]) for item in FEATURE_CONFIG
}

_LABEL_FOR_SCORE = {1: "Happy", 0: "Neutral", -1: "Sad"}


def _spread(major_count: int, minor_count: int, major: int, minor: int) -> list[int]:
    """Distribute minor_count items evenly among the total, Bresenham style, so
    the chart reads as a believable arc instead of two solid blocks."""
    total = major_count + minor_count
    out: list[int] = []
    acc = 0
    for _ in range(total):
        acc += minor_count
        if acc >= total:
            acc -= total
            out.append(minor)
        else:
            out.append(major)
    return out


def _require_route(route: str) -> None:
    if route not in ROUTE_MIX:
        raise ValueError(f"Kịch bản không hợp lệ: {route!r}")


def build_entries(route: str, today: date) -> list[dict]:
    """The 28 simulated days that precede the judge's two real photos.

    Days are the start of a 30-day journey ending today; the judge supplies the
    final two. Oldest first.
    """
    _require_route(route)
    happy, sad = ROUTE_MIX[route]
    if happy >= sad:
        scores = _spread(happy, sad, 1, -1)
    else:
        scores = _spread(sad, happy, -1, 1)
    start = today - timedelta(days=JOURNEY_DAYS - 1)
    return [
        {
            "entry_date": start + timedelta(days=index),
            "label": _LABEL_FOR_SCORE[score],
            "mood_score": dl.label_to_score(_LABEL_FOR_SCORE[score]),
        }
        for index, score in enumerate(scores)
    ]


def _route_bounds(route: str, field_min: int, field_max: int) -> tuple[int, int]:
    """The (low, high) pair a route wants for one field, positioned relative
    to that field's own min/max so the result never exceeds what the field
    can hold. "good" sits at the low end, "hard" at the high end, "mixed" in
    the middle -- matching the historical 0-5 constants (0,1) / (4,5) / (2,3)
    for every field that actually spans 0-5, and shrinking gracefully for a
    field like q2 (min=0, max=4) that does not."""
    if route == "good":
        low = field_min
        high = min(field_min + 1, field_max)
    elif route == "hard":
        high = field_max
        low = max(field_max - 1, field_min)
    else:  # "mixed"
        mid = (field_min + field_max) // 2
        low = mid
        high = min(mid + 1, field_max)
    return low, high


def build_answers(route: str) -> dict[str, int]:
    """Survey answers consistent with the chosen route, alternated so the
    auto-fill animation looks hand-entered rather than a flat line. Each
    answer is clamped to its own field's min/max (they are not all 0-5)."""
    _require_route(route)
    answers: dict[str, int] = {}
    for i in range(1, 21):
        name = f"q{i}"
        field_min, field_max = _FIELD_RANGE[name]
        low, high = _route_bounds(route, field_min, field_max)
        answers[name] = low if i % 2 else high
    return answers
