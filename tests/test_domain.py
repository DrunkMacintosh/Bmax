import numpy as np

import emotion
import rules
import stress


def test_labels_are_canonical():
    assert emotion.EMOTION_LABELS == ["Happy", "Neutral", "Sad"]
    assert stress.STRESS_LABELS == ["Normal", "Stress level 1", "Stress level 2"]
    assert len(stress.FEATURE_CONFIG) == 20


def test_combine_rule_levels():
    assert rules.combine_rule("Normal", "Happy")["level"].startswith("Mức I ")
    assert rules.combine_rule("Normal", "Sad")["level"].startswith("Mức II ")
    assert rules.combine_rule("Stress level 1", "Neutral")["level"].startswith("Mức III ")
    assert rules.combine_rule("Stress level 2", "Happy")["level"].startswith("Mức III ")
    assert rules.combine_rule("Stress level 2", "Sad")["level"].startswith("Mức IV ")


def test_combine_rule_covers_every_valid_pair():
    # No valid stress/emotion combination should fall through to "Chưa xác định".
    for survey in ("Normal", "Stress level 1", "Stress level 2"):
        for emotion in ("Happy", "Neutral", "Sad"):
            level = rules.combine_rule(survey, emotion)["level"]
            assert level != "Chưa xác định", f"uncovered pair: {survey} + {emotion}"


def test_normalize_survey_input_shape():
    payload = {f"q{i}": 1 for i in range(1, 21)}
    arr = stress.normalize_survey_input(payload)
    assert arr.shape == (1, 20)


def test_emotion_preprocess_matches_training_input():
    # The model was trained on 160x160 RGB scaled to [-1, 1] (InceptionResNetV1).
    from PIL import Image

    white = emotion.preprocess(Image.new("RGB", (640, 480), (255, 255, 255)))
    black = emotion.preprocess(Image.new("L", (48, 48), 0))  # grayscale input works too
    assert white.shape == black.shape == (1, 3, 160, 160)
    assert white.dtype == np.float32
    assert np.allclose(white, 1.0) and np.allclose(black, -1.0)
