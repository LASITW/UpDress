"""
Preference Engine — updates the session preference vector on each swipe event
and scores outfits/listings against a vector.

Vector structure:
{
  "aesthetic":   {"streetwear": 0.82, "minimalist": -0.30, ...},
  "color":       {"black": 0.75, ...},
  "fit":         {"oversized": 0.85, ...},
  "type":        {"hoodie": 0.90, ...},
  "brand_tier":  {"streetwear": 0.80, ...},
  "total_swipes": 47,
  "last_updated": "2026-04-06T12:00:00Z"
}
All weights are clipped to [-1.0, +1.0].
"""
import math
from datetime import datetime, timezone

LEARNING_RATE = 0.15
DECAY_LAMBDA = 0.02          # half-life ≈ 35 days
CLIP_MIN = -1.0
CLIP_MAX = 1.0

# Signal strength per event type
EVENT_SIGNALS: dict[str, float] = {
    "swipe":             None,    # determined by direction
    "tap":               0.3,
    "save":              1.5,
    "buy":               2.0,
    "share":             1.8,
    "swipe_after_detail": None,   # determined by direction
}

# Direction signals
DIRECTION_SIGNALS: dict[str, float] = {
    "right":  1.0,
    "left":  -0.5,
}

# Direction signals when event is swipe_after_detail (deliberate rejection)
DIRECTION_SIGNALS_AFTER_DETAIL: dict[str, float] = {
    "right":  1.0,
    "left":  -1.0,
}

DIMENSION_WEIGHTS = {
    "aesthetic":  0.40,
    "color":      0.15,
    "fit":        0.15,
    "type":       0.10,
    "brand_tier": 0.20,
}


def _clip(value: float) -> float:
    return max(CLIP_MIN, min(CLIP_MAX, value))


def _get_signal(event_type: str, direction: str) -> float:
    if event_type in ("swipe", "swipe_after_detail"):
        if event_type == "swipe_after_detail":
            return DIRECTION_SIGNALS_AFTER_DETAIL.get(direction, 0.0)
        return DIRECTION_SIGNALS.get(direction, 0.0)
    return EVENT_SIGNALS.get(event_type, 0.0)


def _time_decay(last_updated_iso: str | None) -> float:
    """Exponential decay factor based on days since last swipe."""
    if not last_updated_iso:
        return 1.0
    try:
        last = datetime.fromisoformat(last_updated_iso)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - last).total_seconds() / 86400
        return math.exp(-DECAY_LAMBDA * days)
    except Exception:
        return 1.0


class PreferenceEngine:

    def update(
        self,
        vector: dict,
        outfit_tags: dict,
        event_type: str,
        direction: str,
    ) -> dict:
        """
        Apply a single interaction event to the preference vector.
        Returns updated vector dict (to be stored in sessions.preference_vector).
        """
        signal = _get_signal(event_type, direction)
        if signal == 0.0:
            return vector

        vector = dict(vector)  # shallow copy to avoid mutating in place
        for dim in ("aesthetic", "color", "fit", "type", "brand_tier"):
            if dim not in vector:
                vector[dim] = {}

        # --- Aesthetic dimension: use aesthetic_blend probabilities as tag_relevance ---
        aesthetic_blend: dict[str, float] = outfit_tags.get("aesthetic_blend", {})
        for aesthetic, probability in aesthetic_blend.items():
            delta = LEARNING_RATE * signal * probability
            old = vector["aesthetic"].get(aesthetic, 0.0)
            vector["aesthetic"][aesthetic] = _clip(old + delta)

        # --- Color dimension ---
        primary_color = (outfit_tags.get("color_palette") or [None])[0]
        if primary_color:
            delta = LEARNING_RATE * signal * 1.0
            vector["color"][primary_color] = _clip(
                vector["color"].get(primary_color, 0.0) + delta
            )
        for secondary_color in outfit_tags.get("color_palette", [])[1:]:
            delta = LEARNING_RATE * signal * 0.5
            vector["color"][secondary_color] = _clip(
                vector["color"].get(secondary_color, 0.0) + delta
            )

        # --- Fit dimension ---
        fits: list[str] = outfit_tags.get("fits", [])
        for i, fit in enumerate(fits):
            relevance = 1.0 if i == 0 else 0.5
            delta = LEARNING_RATE * signal * relevance
            vector["fit"][fit] = _clip(vector["fit"].get(fit, 0.0) + delta)

        # --- Type dimension ---
        types: list[str] = outfit_tags.get("item_types", [])
        if types:
            delta = LEARNING_RATE * signal * 1.0
            vector["type"][types[0]] = _clip(
                vector["type"].get(types[0], 0.0) + delta
            )

        # --- Brand tier dimension ---
        brand_tier = outfit_tags.get("brand_tier_dominant")
        if brand_tier:
            delta = LEARNING_RATE * signal * 1.0
            vector["brand_tier"][brand_tier] = _clip(
                vector["brand_tier"].get(brand_tier, 0.0) + delta
            )

        vector["last_updated"] = datetime.now(timezone.utc).isoformat()
        return vector

    def score_outfit(self, outfit_tags: dict, vector: dict) -> float:
        """
        Score an outfit against the preference vector.
        Higher = better match. Applies time decay to vector weights.
        """
        decay = _time_decay(vector.get("last_updated"))

        def w(dim: str, key: str) -> float:
            raw = vector.get(dim, {}).get(key, 0.0)
            return raw * decay

        score = 0.0

        # Aesthetic: dot product of blend × user weights
        blend = outfit_tags.get("aesthetic_blend", {})
        for aesthetic, prob in blend.items():
            score += prob * w("aesthetic", aesthetic) * DIMENSION_WEIGHTS["aesthetic"]

        # Color
        primary_color = (outfit_tags.get("color_palette") or [None])[0]
        if primary_color:
            score += w("color", primary_color) * DIMENSION_WEIGHTS["color"]

        # Fit
        for fit in outfit_tags.get("fits", []):
            score += w("fit", fit) * DIMENSION_WEIGHTS["fit"]

        # Type
        types = outfit_tags.get("item_types", [])
        if types:
            score += w("type", types[0]) * DIMENSION_WEIGHTS["type"]

        # Brand tier
        brand_tier = outfit_tags.get("brand_tier_dominant")
        if brand_tier:
            score += w("brand_tier", brand_tier) * DIMENSION_WEIGHTS["brand_tier"]

        return score

    def score_listing(self, listing_tags: dict, vector: dict) -> float:
        """Score an individual listing (slightly different tag keys)."""
        decay = _time_decay(vector.get("last_updated"))

        def w(dim: str, key: str) -> float:
            return vector.get(dim, {}).get(key, 0.0) * decay

        score = 0.0

        # Listing aesthetics are a list, not a blend — treat each equally
        aesthetics = listing_tags.get("aesthetic", [])
        if aesthetics:
            per_aesthetic = 1.0 / len(aesthetics)
            for aesthetic in aesthetics:
                score += per_aesthetic * w("aesthetic", aesthetic) * DIMENSION_WEIGHTS["aesthetic"]

        color = listing_tags.get("color_primary")
        if color:
            score += w("color", color) * DIMENSION_WEIGHTS["color"]

        fit = listing_tags.get("fit")
        if fit:
            score += w("fit", fit) * DIMENSION_WEIGHTS["fit"]

        item_type = listing_tags.get("type")
        if item_type:
            score += w("type", item_type) * DIMENSION_WEIGHTS["type"]

        brand_tier = listing_tags.get("brand_tier")
        if brand_tier:
            score += w("brand_tier", brand_tier) * DIMENSION_WEIGHTS["brand_tier"]

        return score
