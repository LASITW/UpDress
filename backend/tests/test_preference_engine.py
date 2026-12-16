"""
Unit tests for app.services.preference_engine.PreferenceEngine

Tests cover:
  - Signal strength per event type and direction
  - Vector dimension updates (aesthetic, color, fit, type, brand_tier)
  - Value clipping to [-1.0, +1.0]
  - Time decay factor calculation
  - Outfit and listing scoring
  - Empty / missing tag handling
"""
import math
from datetime import datetime, timezone, timedelta

import pytest

from app.services.preference_engine import (
    PreferenceEngine,
    _clip,
    _get_signal,
    _time_decay,
    LEARNING_RATE,
    DIMENSION_WEIGHTS,
)


# ─── Helpers ─────────────────────────────────────────────────────────────────

engine = PreferenceEngine()


def fresh_vector() -> dict:
    return {}


def right_swipe_tags() -> dict:
    return {
        "aesthetic_blend": {"streetwear": 0.80, "minimalist": 0.20},
        "color_palette": ["black", "grey"],
        "fits": ["oversized"],
        "item_types": ["hoodie"],
        "brand_tier_dominant": "streetwear",
    }


# ─── _clip ───────────────────────────────────────────────────────────────────

class TestClip:
    def test_clips_above_max(self):
        assert _clip(1.5) == 1.0

    def test_clips_below_min(self):
        assert _clip(-2.0) == -1.0

    def test_passthrough_within_range(self):
        assert _clip(0.5) == pytest.approx(0.5)

    def test_clips_exactly_at_boundaries(self):
        assert _clip(1.0) == 1.0
        assert _clip(-1.0) == -1.0


# ─── _get_signal ─────────────────────────────────────────────────────────────

class TestGetSignal:
    def test_swipe_right_positive(self):
        assert _get_signal("swipe", "right") > 0

    def test_swipe_left_negative(self):
        assert _get_signal("swipe", "left") < 0

    def test_swipe_after_detail_left_more_negative_than_plain_left(self):
        plain = _get_signal("swipe", "left")
        deliberate = _get_signal("swipe_after_detail", "left")
        assert deliberate < plain   # looking at detail then swiping left is stronger rejection

    def test_save_signal_stronger_than_right_swipe(self):
        assert _get_signal("save", "right") > _get_signal("swipe", "right")

    def test_buy_is_strongest(self):
        buy = _get_signal("buy", "right")
        for event in ("swipe", "save", "share", "tap"):
            assert buy >= _get_signal(event, "right")

    def test_tap_is_positive(self):
        assert _get_signal("tap", "right") > 0

    def test_unknown_event_returns_zero(self):
        assert _get_signal("unknown_event", "right") == 0.0


# ─── _time_decay ─────────────────────────────────────────────────────────────

class TestTimeDecay:
    def test_no_decay_when_just_updated(self):
        now_iso = datetime.now(timezone.utc).isoformat()
        assert _time_decay(now_iso) == pytest.approx(1.0, abs=0.01)

    def test_decay_less_than_one_after_days_pass(self):
        old = (datetime.now(timezone.utc) - timedelta(days=35)).isoformat()
        decay = _time_decay(old)
        assert decay < 1.0
        assert decay > 0.0

    def test_decay_at_35_days_is_roughly_half(self):
        # DECAY_LAMBDA=0.02, half-life ≈ 35 days → e^(-0.02*35) ≈ 0.496
        old = (datetime.now(timezone.utc) - timedelta(days=35)).isoformat()
        decay = _time_decay(old)
        assert 0.45 <= decay <= 0.55

    def test_returns_one_for_none(self):
        assert _time_decay(None) == 1.0

    def test_returns_one_for_invalid_string(self):
        assert _time_decay("not-a-date") == 1.0


# ─── PreferenceEngine.update ──────────────────────────────────────────────────

class TestPreferenceEngineUpdate:
    def test_right_swipe_increases_aesthetic_weight(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "right")
        assert vector["aesthetic"]["streetwear"] > 0

    def test_left_swipe_decreases_aesthetic_weight(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "left")
        assert vector["aesthetic"]["streetwear"] < 0

    def test_update_is_proportional_to_aesthetic_probability(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "right")
        # streetwear prob = 0.75, techwear = 0.15 → streetwear weight > techwear weight
        assert vector["aesthetic"]["streetwear"] > vector["aesthetic"]["techwear"]

    def test_primary_color_updated(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "right")
        assert "black" in vector["color"]
        assert vector["color"]["black"] > 0

    def test_secondary_color_updated_less_than_primary(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "right")
        assert vector["color"]["black"] > vector["color"].get("grey", 0)

    def test_fit_dimension_updated(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "right")
        assert vector["fit"]["oversized"] > 0

    def test_type_dimension_updated(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "right")
        assert vector["type"]["hoodie"] > 0

    def test_brand_tier_updated(self, outfit_tags_streetwear):
        vector = engine.update(fresh_vector(), outfit_tags_streetwear, "swipe", "right")
        assert vector["brand_tier"]["streetwear"] > 0

    def test_values_clipped_to_one(self):
        # Apply many strong positive signals to force saturation
        tags = {
            "aesthetic_blend": {"streetwear": 1.0},
            "color_palette": ["black"],
            "fits": ["oversized"],
            "item_types": ["hoodie"],
            "brand_tier_dominant": "streetwear",
        }
        vector: dict = {}
        for _ in range(100):
            vector = engine.update(vector, tags, "buy", "right")

        assert vector["aesthetic"]["streetwear"] <= 1.0

    def test_values_clipped_to_minus_one(self):
        tags = {
            "aesthetic_blend": {"streetwear": 1.0},
            "color_palette": ["black"],
            "fits": [],
            "item_types": [],
            "brand_tier_dominant": None,
        }
        vector: dict = {}
        for _ in range(100):
            vector = engine.update(vector, tags, "swipe_after_detail", "left")

        assert vector["aesthetic"]["streetwear"] >= -1.0

    def test_zero_signal_events_dont_mutate_vector(self):
        """tap with direction left has no signal in our schema — vector unchanged."""
        # 'tap' has a positive fixed signal regardless of direction
        # but an unknown event type should return 0.0 and not mutate
        tags = right_swipe_tags()
        vector = {"aesthetic": {"streetwear": 0.5}}
        result = engine.update(vector, tags, "unknown_event", "right")
        assert result["aesthetic"]["streetwear"] == pytest.approx(0.5)

    def test_last_updated_is_set(self, outfit_tags_streetwear):
        vector = engine.update({}, outfit_tags_streetwear, "swipe", "right")
        assert "last_updated" in vector

    def test_empty_tags_produce_no_dimension_update(self):
        vector = engine.update({}, {}, "swipe", "right")
        for dim in ("aesthetic", "color", "fit", "type", "brand_tier"):
            assert vector.get(dim, {}) == {}

    def test_accumulated_swipes_converge(self, outfit_tags_streetwear):
        vector: dict = {}
        for _ in range(20):
            vector = engine.update(vector, outfit_tags_streetwear, "swipe", "right")
        # After 20 right swipes on same tags, streetwear weight should be near 1.0
        assert vector["aesthetic"]["streetwear"] > 0.80


# ─── PreferenceEngine.score_outfit ───────────────────────────────────────────

class TestScoreOutfit:
    def test_matching_outfit_scores_higher_than_mismatching(
        self, populated_vector, outfit_tags_streetwear, outfit_tags_minimalist
    ):
        street_score = engine.score_outfit(outfit_tags_streetwear, populated_vector)
        minimal_score = engine.score_outfit(outfit_tags_minimalist, populated_vector)
        # populated_vector has high streetwear weight; streetwear outfit should score higher
        assert street_score > minimal_score

    def test_empty_vector_returns_near_zero(self, outfit_tags_streetwear):
        score = engine.score_outfit(outfit_tags_streetwear, {})
        assert score == pytest.approx(0.0, abs=0.01)

    def test_empty_tags_returns_near_zero(self, populated_vector):
        score = engine.score_outfit({}, populated_vector)
        assert score == pytest.approx(0.0, abs=0.01)

    def test_score_is_affected_by_decay(self, outfit_tags_streetwear):
        recent_vector = {
            "aesthetic": {"streetwear": 0.8},
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
        stale_vector = {
            "aesthetic": {"streetwear": 0.8},
            "last_updated": (datetime.now(timezone.utc) - timedelta(days=100)).isoformat(),
        }
        recent_score = engine.score_outfit(outfit_tags_streetwear, recent_vector)
        stale_score = engine.score_outfit(outfit_tags_streetwear, stale_vector)
        assert recent_score > stale_score

    def test_score_respects_dimension_weights(self):
        """aesthetic has highest weight (0.40) — changing it should affect score most."""
        base_vector = {
            "aesthetic":  {"streetwear": 0.5},
            "color":      {"black": 0.5},
            "fit":        {},
            "type":       {},
            "brand_tier": {},
        }
        tags_with_aesthetic = {"aesthetic_blend": {"streetwear": 1.0}, "color_palette": []}
        tags_with_color = {"aesthetic_blend": {}, "color_palette": ["black"]}

        aesthetic_score = engine.score_outfit(tags_with_aesthetic, base_vector)
        color_score = engine.score_outfit(tags_with_color, base_vector)
        # aesthetic weight 0.40 > color weight 0.15
        assert aesthetic_score > color_score


# ─── PreferenceEngine.score_listing ──────────────────────────────────────────

class TestScoreListing:
    def test_matching_listing_scores_positively(self, populated_vector):
        listing_tags = {
            "aesthetic": ["streetwear"],
            "color_primary": "black",
            "fit": "oversized",
            "type": "hoodie",
            "brand_tier": "streetwear",
        }
        score = engine.score_listing(listing_tags, populated_vector)
        assert score > 0

    def test_mismatching_listing_scores_lower(self, populated_vector):
        matching_tags = {"aesthetic": ["streetwear"], "color_primary": "black"}
        mismatching_tags = {"aesthetic": ["luxury-casual"], "color_primary": "pink"}

        matching_score = engine.score_listing(matching_tags, populated_vector)
        mismatching_score = engine.score_listing(mismatching_tags, populated_vector)
        assert matching_score > mismatching_score

    def test_multiple_aesthetics_dilutes_score(self, populated_vector):
        one_aesthetic = {"aesthetic": ["streetwear"]}
        many_aesthetics = {"aesthetic": ["streetwear", "minimalist", "y2k", "gorpcore"]}

        single_score = engine.score_listing(one_aesthetic, populated_vector)
        diluted_score = engine.score_listing(many_aesthetics, populated_vector)
        # With one aesthetic, its full weight is assigned; with many it's split
        assert single_score >= diluted_score

    def test_empty_listing_tags_returns_near_zero(self, populated_vector):
        score = engine.score_listing({}, populated_vector)
        assert score == pytest.approx(0.0, abs=0.01)


def test_update_accepts_an_outfit_with_no_known_color():
    tags = {"aesthetic_blend": {"workwear": 0.9}, "color_palette": [], "fits": [], "item_types": []}
    vector = PreferenceEngine().update({}, tags, "swipe", "right")
    assert vector["aesthetic"]["workwear"] > 0
    assert vector["color"] == {}
