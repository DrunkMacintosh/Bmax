"""Synthetic month generation for the judge demo.

Pure and database-free. Each route targets a mood average far enough from the
±0.33 band edges that the judge's two real photos cannot flip the outcome the
route promised — see tests/test_demo_scenarios.py for the guarantee.
"""
from __future__ import annotations

from datetime import date, timedelta

import diary_logic as dl
from stress import FEATURE_RANGES

SYNTHETIC_DAYS = 28
JOURNEY_DAYS = 30

# route -> (happy days, sad days) out of SYNTHETIC_DAYS
# route -> (happy days, neutral days, sad days) out of SYNTHETIC_DAYS.
#
# The neutral days matter for believability, not arithmetic: a month made only
# of +1 and -1 draws a sawtooth no real person produces, and a judge notices
# that immediately. Each mix keeps the same sum as its two-mood predecessor
# (good/hard = +/-16, mixed = 0), so the average — and therefore the band
# guarantee these routes exist to provide — is unchanged.
ROUTE_MIX: dict[str, tuple[int, int, int]] = {
    "good": (20, 4, 4),
    "hard": (4, 4, 20),
    "mixed": (9, 10, 9),
}

_LABEL_FOR_SCORE = {1: "Happy", 0: "Neutral", -1: "Sad"}


# Fixed so the demo month is identical on every run — a judge and the tests
# see the same chart, and there is no hidden dependence on global RNG state.
_ORDER_SEED = 20260906


def _organic_order(scores: list[int]) -> list[int]:
    """Arrange the month's moods so the chart reads like a real person's.

    Ordering never touches the average, so the band guarantee in
    ``test_route_band_survives_two_opposite_photos`` is unaffected by anything
    this function does — only the shape of the line changes.

    An even distribution (the obvious choice) is exactly wrong here: spreading
    14 good and 14 bad days evenly produces a perfect zigzag, which looks
    generated rather than lived. A seeded shuffle gives the runs and clusters
    real mood data has.
    """
    out = list(scores)
    rng = _ORDER_SEED
    for i in range(len(out) - 1, 0, -1):
        rng = (rng * 1103515245 + 12345) % (1 << 31)
        j = rng % (i + 1)
        out[i], out[j] = out[j], out[i]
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
    happy, neutral, sad = ROUTE_MIX[route]
    scores = _organic_order([1] * happy + [0] * neutral + [-1] * sad)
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
        field_min, field_max = FEATURE_RANGES[name]
        low, high = _route_bounds(route, field_min, field_max)
        answers[name] = low if i % 2 else high
    return answers
