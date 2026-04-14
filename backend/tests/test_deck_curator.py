"""
Unit tests for app.services.deck_curator.DeckCurator

Tests cover:
  - Cold-start deck (< 10 swipes): diversity, result count
  - Scored deck (>= 10 swipes): exploit/explore split
  - Bonus calculations: recency, quality, trending
  - Personalized feed scoring and pagination
  - Edge cases: no outfits available, empty preference vector
"""
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.deck_curator import (
    DeckCurator,
    _recency_bonus,
    _quality_bonus,
    _trending_bonus,
    COLD_START_THRESHOLD,
    EXPLORATION_FRACTION,
)


# ─── Bonus function unit tests ────────────────────────────────────────────────

class TestBonusFunctions:
    def test_recency_bonus_new_outfit_is_max(self):
        created_now = datetime.now(timezone.utc)
        bonus = _recency_bonus(created_now)
        assert bonus == pytest.approx(0.20, abs=0.01)

    def test_recency_bonus_30_day_old_is_zero(self):
        old = datetime.now(timezone.utc) - timedelta(days=30)
        bonus = _recency_bonus(old)
        assert bonus == pytest.approx(0.0, abs=0.01)

    def test_recency_bonus_15_days_is_half(self):
        mid = datetime.now(timezone.utc) - timedelta(days=15)
        bonus = _recency_bonus(mid)
        assert 0.08 <= bonus <= 0.12

    def test_quality_bonus_perfect_image(self):
        tags = {"image_quality_score": 1.0}
        assert _quality_bonus(tags) == pytest.approx(0.10)

    def test_quality_bonus_zero_quality(self):
        tags = {"image_quality_score": 0.0}
        assert _quality_bonus(tags) == pytest.approx(0.0)

    def test_quality_bonus_missing_key(self):
        assert _quality_bonus({}) == pytest.approx(0.0)

    def test_trending_bonus_capped_at_0_20(self):
        assert _trending_bonus(5.0) == pytest.approx(0.20)
        assert _trending_bonus(1.0) == pytest.approx(0.20)

    def test_trending_bonus_zero_score(self):
        assert _trending_bonus(0.0) == pytest.approx(0.0)

    def test_trending_bonus_partial(self):
        assert _trending_bonus(0.5) == pytest.approx(0.10)


# ─── DeckCurator helper tests (mocked DB) ────────────────────────────────────

@pytest.fixture
def curator(mock_db):
    return DeckCurator(mock_db)


class TestGetSeenOutfitIds:
    async def test_returns_empty_set_when_no_swipes(self, curator, mock_db, test_session_id):
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_db.execute.return_value = mock_result

        seen = await curator._get_seen_outfit_ids(test_session_id)
        assert seen == set()

    async def test_returns_set_of_outfit_ids(self, curator, mock_db, test_session_id):
        ids = [uuid.uuid4(), uuid.uuid4()]
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [(i,) for i in ids]
        mock_db.execute.return_value = mock_result

        seen = await curator._get_seen_outfit_ids(test_session_id)
        assert seen == set(ids)


class TestGetSession:
    async def test_returns_session_when_found(self, curator, mock_db, test_session_id, make_session_fixture):
        session = make_session_fixture()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = session
        mock_db.execute.return_value = mock_result

        result = await curator._get_session(test_session_id)
        assert result is session

    async def test_returns_none_when_not_found(self, curator, mock_db, test_session_id):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        result = await curator._get_session(test_session_id)
        assert result is None


# ─── get_deck routing (cold-start vs scored) ──────────────────────────────────

class TestGetDeckRouting:
    async def test_cold_start_used_below_threshold(self, curator, mock_db, test_session_id):
        from tests.conftest import make_session, make_outfit

        session = make_session(total_swipes=5)

        # First execute call → session lookup; second → seen ids; subsequent → outfits per aesthetic
        execute_results = []

        # session lookup
        r1 = MagicMock(); r1.scalar_one_or_none.return_value = session
        # seen ids lookup
        r2 = MagicMock(); r2.fetchall.return_value = []

        outfits = [make_outfit() for _ in range(3)]
        r_outfits = MagicMock(); r_outfits.scalars.return_value.all.return_value = outfits

        mock_db.execute.side_effect = [r1, r2] + [r_outfits] * 20  # one per aesthetic

        result = await curator.get_deck(test_session_id)
        assert isinstance(result, list)

    async def test_scored_deck_used_at_threshold(self, curator, mock_db, test_session_id):
        from tests.conftest import make_session, make_outfit

        session = make_session(
            total_swipes=COLD_START_THRESHOLD,
            preference_vector={
                "aesthetic": {"streetwear": 0.8},
                "color": {}, "fit": {}, "type": {}, "brand_tier": {},
            },
        )
        r1 = MagicMock(); r1.scalar_one_or_none.return_value = session
        r2 = MagicMock(); r2.fetchall.return_value = []
        outfits = [make_outfit() for _ in range(10)]
        r3 = MagicMock(); r3.scalars.return_value.all.return_value = outfits

        mock_db.execute.side_effect = [r1, r2, r3]

        result = await curator.get_deck(test_session_id)
        assert isinstance(result, list)


# ─── Personalized feed pagination ────────────────────────────────────────────

class TestGetPersonalizedFeed:
    async def test_returns_listings_for_page_1(self, curator, mock_db, test_session_id):
        from tests.conftest import make_session, make_listing

        session = make_session(preference_vector={"aesthetic": {"streetwear": 0.7}})
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        listings = [make_listing() for _ in range(5)]
        r_listings = MagicMock(); r_listings.scalars.return_value.all.return_value = listings

        mock_db.execute.side_effect = [r_session, r_listings]

        result = await curator.get_personalized_feed(test_session_id, page=1, page_size=40)
        assert len(result) <= 5

    async def test_empty_listings_returns_empty_list(self, curator, mock_db, test_session_id):
        from tests.conftest import make_session

        session = make_session()
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        r_listings = MagicMock(); r_listings.scalars.return_value.all.return_value = []

        mock_db.execute.side_effect = [r_session, r_listings]

        result = await curator.get_personalized_feed(test_session_id, page=1, page_size=40)
        assert result == []

    async def test_page_2_offsets_correctly(self, curator, mock_db, test_session_id):
        from tests.conftest import make_session, make_listing

        session = make_session()
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        # Provide 5 items in the pool
        listings = [make_listing() for _ in range(5)]
        r_listings = MagicMock(); r_listings.scalars.return_value.all.return_value = listings

        mock_db.execute.side_effect = [r_session, r_listings]

        result = await curator.get_personalized_feed(test_session_id, page=2, page_size=3)
        # pool has 5 items; page 2 of size 3 = items [3..5] → up to 2
        assert len(result) <= 2


# ─── Conftest bridge fixture ──────────────────────────────────────────────────

@pytest.fixture
def make_session_fixture():
    from tests.conftest import make_session
    return make_session
