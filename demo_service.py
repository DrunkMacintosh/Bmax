"""Validation and verdict assembly for the judge demo.

Pure and database-free. Everything here operates on values handed in by the
caller, so the demo depends on no persistent state.
"""
from __future__ import annotations

from datetime import date

import numpy as np

import diary_logic as dl
from rules import survey_analysis, survey_recommendations
from stress import FEATURE_RANGES

MAX_ENTRIES = 60
ANSWER_COUNT = 20
_VALID_LABELS = frozenset(dl.ALL_LABELS)


def parse_entries(raw) -> list[dict]:
    """Validate client-supplied journey days.

    ``mood_score`` is always derived from the label rather than trusted, so a
    hostile client cannot skew the average.
    """
    if not isinstance(raw, list) or not raw:
        raise ValueError("Cần ít nhất một ngày dữ liệu.")
    if len(raw) > MAX_ENTRIES:
        raise ValueError(f"Tối đa {MAX_ENTRIES} ngày dữ liệu.")

    entries: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Dữ liệu ngày không hợp lệ.")
        label = item.get("label")
        if not isinstance(label, str) or label not in _VALID_LABELS:
            raise ValueError(f"Nhãn cảm xúc không hợp lệ: {label!r}")
        try:
            entry_date = date.fromisoformat(str(item.get("entry_date", "")))
        except ValueError:
            raise ValueError("entry_date phải là ngày dạng YYYY-MM-DD.") from None
        entries.append({
            "entry_date": entry_date,
            "label": label,
            "mood_score": dl.label_to_score(label),
        })
    return entries


def parse_answers(raw) -> dict[str, float]:
    """Require all 20 survey answers, numeric and within their own field's
    range.

    Closes the silent-zeros gap in ``stress.normalize_survey_input``, which
    defaults any missing answer to 0 and would otherwise return a confident
    verdict for a blank survey. Ranges are not uniform across fields (q2
    caps at 4 while the other 19 cap at 5), so each answer is checked
    against its own ``FEATURE_RANGES`` bounds rather than one blanket range.
    """
    if not isinstance(raw, dict):
        raise ValueError("Câu trả lời khảo sát không hợp lệ.")

    answers: dict[str, float] = {}
    for index in range(1, ANSWER_COUNT + 1):
        name = f"q{index}"
        if name not in raw:
            raise ValueError(f"Thiếu câu trả lời cho {name}.")
        try:
            value = float(raw[name])
        except (TypeError, ValueError):
            raise ValueError(f"Câu trả lời {name} phải là số.") from None
        field_min, field_max = FEATURE_RANGES[name]
        if not field_min <= value <= field_max:
            raise ValueError(
                f"Câu trả lời {name} phải trong khoảng {field_min}-{field_max}."
            )
        answers[name] = value
    return answers


def build_demo_result(stress_model, normalize_survey_input, stress_labels,
                      combine_rule, entries, answers) -> dict:
    """Assemble the demo verdict from the real models and rules.

    Contains no business logic of its own: the summary, stress prediction and
    combination all come from the same code the real product uses, so the demo
    verdict cannot drift from a real one.
    """
    probabilities = stress_model.predict_proba(normalize_survey_input(answers))[0]
    index = int(np.argmax(probabilities))
    stress_label = stress_labels[index]
    confidence = round(float(probabilities[index]) * 100, 2)

    summary = dl.build_summary(entries)
    representative = summary["representative"]
    color, icon, analysis = survey_analysis(stress_label)

    return {
        "stress": {
            "label": stress_label,
            "confidence": confidence,
            "color": color,
            "icon": icon,
            "analysis": analysis,
            "recommendations": survey_recommendations(stress_label),
        },
        "summary": summary,
        "combined": combine_rule(stress_label, representative),
        "representative": representative,
    }
