"""Tests for the Stage 1 accept/reject rule.

The rule was chosen from measurement, not intuition: `validate_stage1_gate.py`
scores candidate rules on repeated held-out splits over 100 positives and 219
negatives, and the relative-margin rule beat the shipped absolute threshold by
+13 points of recall at equal or better specificity.

These tests pin the rule's *semantics* so the shipped behaviour cannot drift
silently. They deliberately do not assert real-world accuracy, which belongs to the
benchmark scripts.
"""

import pytest

from water_meter_ocr.config import Settings
from water_meter_ocr.stage1_filter import (
    NEGATIVE_PROMPTS,
    POSITIVE_PROMPTS,
    is_meter,
    stage1_margin,
    stage1_probability,
)

N_POS = len(POSITIVE_PROMPTS)


def test_prompt_sets_are_disjoint_and_non_trivial():
    assert not set(POSITIVE_PROMPTS) & set(NEGATIVE_PROMPTS)
    assert len(POSITIVE_PROMPTS) >= 2
    assert len(NEGATIVE_PROMPTS) >= 2


def test_probability_is_the_max_sigmoid_over_positive_prompts():
    logits = [2.0, -2.0] + [0.0] * (len(NEGATIVE_PROMPTS))

    # sigmoid(2.0) = 0.8808; the negative prompts must not influence it.
    assert stage1_probability(logits, N_POS) == pytest.approx(0.8808, abs=1e-3)


def test_margin_is_best_positive_minus_best_negative_logit():
    logits = [9.0, 4.0] + [1.0, 2.0, -3.0]

    # best positive = 9.0, best negative = 2.0
    assert stage1_margin(logits, N_POS) == pytest.approx(7.0)


def test_margin_mode_accepts_when_positive_prompts_win_clearly():
    logits = [9.0, 4.0] + [1.0, 2.0, -3.0]

    assert is_meter(logits, N_POS, mode="margin", margin_threshold=6.0) is True


def test_margin_mode_rejects_when_the_margin_is_too_small():
    logits = [3.0, 2.0] + [1.0, 2.0, -3.0]

    # margin = 3.0 - 2.0 = 1.0, below the 6.0 threshold
    assert is_meter(logits, N_POS, mode="margin", margin_threshold=6.0) is False


def test_margin_mode_is_relative_not_absolute():
    """A margin rule must not be fooled by uniformly high scores."""
    logits = [12.0, 11.0] + [11.5, 11.2, 10.0]

    assert stage1_margin(logits, N_POS) == pytest.approx(0.5)
    assert is_meter(logits, N_POS, mode="margin", margin_threshold=6.0) is False


def test_absolute_mode_preserves_the_legacy_behaviour():
    accepts = [2.0, -2.0] + [1.0, 1.0, 1.0]
    rejects = [-4.0, -5.0] + [1.0, 1.0, 1.0]

    assert is_meter(accepts, N_POS, mode="absolute", min_probability=0.5) is True
    assert is_meter(rejects, N_POS, mode="absolute", min_probability=0.5) is False


def test_unknown_mode_falls_back_to_margin():
    logits = [9.0, 4.0] + [1.0, 2.0, -3.0]

    assert is_meter(logits, N_POS, mode="nonsense", margin_threshold=6.0) is True


def test_default_settings_ship_the_validated_rule():
    settings = Settings()

    assert settings.siglip_decision == "margin"
    assert settings.siglip_margin_threshold == 6.0
