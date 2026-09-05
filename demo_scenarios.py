"""Synthetic month generation for the judge demo.

Pure and database-free. Each route targets a mood average far enough from the
±0.33 band edges that the judge's two real photos cannot flip the outcome the
route promised — see tests/test_demo_scenarios.py for the guarantee.
"""
from __future__ import annotations

from datetime import date, timedelta

import diary_logic as dl

SYNTHETIC_DAYS = 28
JOURNEY_DAYS = 30

# route -> (happy days, sad days) out of SYNTHETIC_DAYS
ROUTE_MIX: dict[str, tuple[int, int]] = {
    "good": (22, 6),
    "hard": (6, 22),
    "mixed": (14, 14),
}

# route -> (low, high) survey answer values; alternated across the 20 questions
ROUTE_ANSWER_RANGE: dict[str, tuple[int, int]] = {
    "good": (0, 1),
    "hard": (4, 5),
    "mixed": (2, 3),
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


def build_answers(route: str) -> dict[str, int]:
    """Survey answers consistent with the chosen route, alternated so the
    auto-fill animation looks hand-entered rather than a flat line."""
    _require_route(route)
    low, high = ROUTE_ANSWER_RANGE[route]
    return {f"q{i}": (low if i % 2 else high) for i in range(1, 21)}
