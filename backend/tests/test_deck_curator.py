"""
Behavioural tests for taste scoring, the swipe deck and listing ranking.

They use a synthetic catalogue in which each aesthetic is a direction in vector
space, so "looks similar" and "shares an aesthetic" agree, as they do with CLIP.
"""
import uuid

import numpy as np
import pytest

from app.services.catalog_index import build_index
from app.services.deck_curator import BRAND_GAP, explore_share, filter_mask, pick_deck
from app.services.taste import Taste, rank, score

AESTHETICS = ["streetwear", "workwear", "preppy", "minimalist"]
BRANDS = ["A", "B", "C", "D", "E"]
TYPES = ["jacket", "shirt", "jeans"]


def direction(aesthetic: str) -> np.ndarray:
    v = np.zeros(512, dtype=np.float32)
    v[AESTHETICS.index(aesthetic)] = 1
    return v


@pytest.fixture
def index():
    rng = np.random.default_rng(1)
    rows = []
    for n in range(400):
        aesthetic = AESTHETICS[n % 4]
        vector = direction(aesthetic) + rng.normal(0, 0.02, 512) + 0.5
        rows.append({
            "id": uuid.UUID(int=n), "gender": ["men", "women", "unisex"][n % 3],
            "brand": BRANDS[n % 5], "type": TYPES[(n // 4) % 3], "aesthetic": aesthetic,
            "vector": vector / np.linalg.norm(vector), "price": float(n), "date": None, "condition": "new",
            "tags": {"aesthetic": [aesthetic], "aesthetic_blend": {aesthetic: 0.9}, "color_primary": "navy"},
        })
    return build_index(rows)


def vectors_like(aesthetic: str, n: int) -> np.ndarray:
    v = direction(aesthetic) + 0.5
    return np.tile(v / np.linalg.norm(v), (n, 1)).astype(np.float32)


def liking(aesthetic: str, n: int = 5, **kwargs) -> Taste:
    return Taste(liked=vectors_like(aesthetic, n), liked_weights=np.ones(n), **kwargs)


def share(index, ids, aesthetic) -> float:
    by_id = dict(zip(index.ids, index.aesthetic))
    return sum(by_id[i] == aesthetic for i in ids) / len(ids)


def everything(index):
    return np.ones(len(index), dtype=bool)


# ─── Ranking ──────────────────────────────────────────────────────────────────

def test_likes_bring_up_similar_items(index):
    ids = rank(index, everything(index), liking("workwear"), 1, 40)
    assert share(index, ids, "workwear") >= 0.9


def test_passes_push_similar_items_down(index):
    taste = Taste(passed=vectors_like("preppy", 5), passed_weights=np.ones(5))
    assert share(index, rank(index, everything(index), taste, 1, 40), "preppy") == 0


def test_two_tastes_both_show_up(index):
    taste = Taste(
        liked=np.vstack([vectors_like("workwear", 4), vectors_like("preppy", 4)]),
        liked_weights=np.ones(8),
    )
    ids = rank(index, everything(index), taste, 1, 40)
    assert share(index, ids, "workwear") >= 0.25
    assert share(index, ids, "preppy") >= 0.25


def test_vibes_lead_before_any_swipes(index):
    ids = rank(index, everything(index), Taste(vibes=["streetwear"]), 1, 40)
    assert share(index, ids, "streetwear") >= 0.9


def test_swipes_outgrow_vibes(index):
    taste = liking("workwear", n=40, vibes=["streetwear"])
    ids = rank(index, everything(index), taste, 1, 40)
    assert share(index, ids, "workwear") > share(index, ids, "streetwear")


def test_pages_do_not_overlap_and_cover_everything(index):
    pages = [rank(index, everything(index), liking("workwear"), p, 40) for p in range(1, 11)]
    flat = [i for page in pages for i in page]
    assert len(flat) == len(set(flat)) == 400
    assert rank(index, everything(index), Taste(), 11, 40) == []


def test_brands_are_spread_out(index):
    ids = rank(index, everything(index), Taste(), 1, 20)
    by_id = dict(zip(index.ids, index.brand))
    assert len({by_id[i] for i in ids[:5]}) >= 4


def test_no_candidates(index):
    nothing = np.zeros(len(index), dtype=bool)
    assert rank(index, nothing, liking("workwear"), 1, 40) == []
    assert len(score(index, np.array([], dtype=int), Taste())) == 0


def test_empty_catalogue():
    assert len(build_index([])) == 0


# ─── Men's and women's ────────────────────────────────────────────────────────

@pytest.mark.parametrize("shop_for,hidden", [("men", "women"), ("women", "men")])
def test_sections_exclude_each_other(index, shop_for, hidden):
    shown = set(index.gender[index.serves(shop_for)])
    assert shown == {shop_for, "unisex"}
    assert hidden not in shown


def test_unisex_items_styled_for_the_other_section_sink(index):
    for i in np.flatnonzero(index.gender == "unisex"):
        index.tags[i]["styled_for"] = "men" if i % 2 else "women"
    by_id = dict(zip(index.ids, index.tags))
    ids = rank(index, index.serves("women"), Taste(shop_for="women"), 1, 40)
    assert "men" not in {by_id[i].get("styled_for") for i in ids}


@pytest.mark.parametrize("shop_for", ["all", None])
def test_all_shows_everything(index, shop_for):
    assert index.serves(shop_for).all()


# ─── Swipe deck ───────────────────────────────────────────────────────────────

def deck(index, taste, total_swipes, n=20):
    return pick_deck(index, everything(index), taste, total_swipes, n, np.random.default_rng(0))


def test_first_deck_samples_every_aesthetic_evenly(index):
    ids = deck(index, Taste(), 0)
    assert len(ids) == len(set(ids)) == 20
    for aesthetic in AESTHETICS:
        assert share(index, ids, aesthetic) == pytest.approx(0.25)


def test_deck_follows_taste_but_keeps_exploring(index):
    ids = deck(index, liking("workwear"), total_swipes=40)
    assert share(index, ids, "workwear") >= 0.7
    assert share(index, ids, "workwear") < 1


def test_exploration_shrinks_then_holds():
    assert explore_share(0) == pytest.approx(0.5)
    assert explore_share(20) < explore_share(0)
    assert explore_share(40) == explore_share(500) == pytest.approx(0.2)


def test_deck_shorter_than_asked_when_catalogue_runs_out(index):
    mask = np.zeros(len(index), dtype=bool)
    mask[:3] = True
    assert len(pick_deck(index, mask, liking("workwear"), 10, 20, np.random.default_rng(0))) == 3


# ─── Browse filters ───────────────────────────────────────────────────────────

def test_filters_combine(index):
    mask = filter_mask(index, aesthetic=["preppy"], type="jacket", price_min=50, price_max=200)
    assert mask.any()
    assert set(index.aesthetic[mask]) == {"preppy"}
    assert set(index.type[mask]) == {"jacket"}
    assert index.price[mask].min() >= 50 and index.price[mask].max() <= 200


def test_brand_filter_ignores_case(index):
    assert set(index.brand[filter_mask(index, brand="a")]) == {"A"}


# ── Brand variety while swiping ───────────────────────────────────────────

def brands_of(index, ids):
    by_id = dict(zip(index.ids, index.brand))
    return [by_id[i] for i in ids]


def closest_repeat(brands):
    """Cards between the two nearest looks from the same brand."""
    return min(
        (j - i - 1 for i in range(len(brands)) for j in range(i + 1, len(brands)) if brands[i] == brands[j]),
        default=len(brands),
    )


@pytest.fixture
def one_favourite(index):
    """Every look matching the taste is brand A; the rest is spread over other brands."""
    index.brand[:] = ["A" if a == "workwear" else f"B{n % 6}" for n, a in enumerate(index.aesthetic)]
    return index


@pytest.mark.parametrize("seed", range(20))
def test_a_favourite_brand_never_comes_in_a_row(one_favourite, seed):
    ids = pick_deck(
        one_favourite, everything(one_favourite), liking("workwear"), 60, 20, np.random.default_rng(seed)
    )
    brands = brands_of(one_favourite, ids)
    assert len(ids) == 20
    assert 1 <= brands.count("A") <= 4
    assert closest_repeat(brands) >= BRAND_GAP


@pytest.mark.parametrize("seed", range(20))
def test_spacing_carries_over_from_queued_cards(one_favourite, seed):
    before = ["B1", "B2", "A"]
    ids = pick_deck(
        one_favourite, everything(one_favourite), liking("workwear"), 60, 20, np.random.default_rng(seed), before
    )
    assert closest_repeat(before + brands_of(one_favourite, ids)) >= BRAND_GAP


def test_deck_is_still_full_when_one_brand_is_left(index):
    index.brand[:] = "A"
    ids = deck(index, liking("workwear"), 60)
    assert len(ids) == len(set(ids)) == 20


def test_two_brands_alternate(index):
    index.brand[:] = ["A" if n % 2 else "B" for n in range(len(index))]
    ids = pick_deck(index, everything(index), Taste(), 0, 8, np.random.default_rng(0))
    brands = brands_of(index, ids)
    assert sorted(brands) != [brands[0]] * 8
    assert sum(a == b for a, b in zip(brands, brands[1:])) <= abs(brands.count("A") - brands.count("B"))
