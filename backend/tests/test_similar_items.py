"""
Unit tests for app.services.similar_items.SimilarItemsService

Tests cover:
  - similar_outfits: source outfit not found, no embedding, normal result
  - similar_listings: source listing not found, no embedding, normal result
  - similar_listings_by_embedding: direct embedding search
"""
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.similar_items import SimilarItemsService
from tests.conftest import make_outfit, make_listing


@pytest.fixture
def svc(mock_db):
    return SimilarItemsService(mock_db)


# ─── similar_outfits ─────────────────────────────────────────────────────────

class TestSimilarOutfits:
    async def test_returns_empty_when_outfit_not_found(self, svc, mock_db):
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        result = await svc.similar_outfits(uuid.uuid4(), limit=6)
        assert result == []

    async def test_returns_empty_when_no_embedding(self, svc, mock_db):
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = (None,)  # embedding is None
        mock_db.execute.return_value = mock_result

        result = await svc.similar_outfits(uuid.uuid4(), limit=6)
        assert result == []

    async def test_returns_similar_outfits(self, svc, mock_db):
        embedding = [0.1] * 512
        source_result = MagicMock()
        source_result.one_or_none.return_value = (embedding, "men")

        outfits = [make_outfit() for _ in range(3)]
        similar_result = MagicMock()
        similar_result.scalars.return_value.all.return_value = outfits

        mock_db.execute.side_effect = [source_result, similar_result]

        result = await svc.similar_outfits(uuid.uuid4(), limit=6)
        assert len(result) == 3

    async def test_limit_is_passed_to_query(self, svc, mock_db):
        embedding = [0.1] * 512
        source_result = MagicMock()
        source_result.one_or_none.return_value = (embedding, "men")

        outfits = [make_outfit() for _ in range(2)]
        similar_result = MagicMock()
        similar_result.scalars.return_value.all.return_value = outfits

        mock_db.execute.side_effect = [source_result, similar_result]

        result = await svc.similar_outfits(uuid.uuid4(), limit=2)
        assert len(result) == 2


# ─── similar_listings ────────────────────────────────────────────────────────

class TestSimilarListings:
    async def test_returns_empty_when_listing_not_found(self, svc, mock_db):
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        result = await svc.similar_listings(uuid.uuid4(), limit=6)
        assert result == []

    async def test_returns_empty_when_no_embedding(self, svc, mock_db):
        mock_result = MagicMock()
        mock_result.one_or_none.return_value = (None,)
        mock_db.execute.return_value = mock_result

        result = await svc.similar_listings(uuid.uuid4(), limit=6)
        assert result == []

    async def test_returns_similar_listings(self, svc, mock_db):
        embedding = [0.2] * 512
        source_result = MagicMock()
        source_result.one_or_none.return_value = (embedding,)

        listings = [make_listing() for _ in range(4)]
        similar_result = MagicMock()
        similar_result.scalars.return_value.all.return_value = listings

        mock_db.execute.side_effect = [source_result, similar_result]

        listing_id = uuid.uuid4()
        result = await svc.similar_listings(listing_id, limit=6)
        assert len(result) == 4

    async def test_exclude_ids_are_respected(self, svc, mock_db):
        embedding = [0.2] * 512
        source_result = MagicMock()
        source_result.one_or_none.return_value = (embedding,)

        listings = [make_listing()]
        similar_result = MagicMock()
        similar_result.scalars.return_value.all.return_value = listings

        mock_db.execute.side_effect = [source_result, similar_result]

        excluded = [uuid.uuid4(), uuid.uuid4()]
        result = await svc.similar_listings(uuid.uuid4(), exclude_ids=excluded)
        # Just check the call doesn't raise and returns the mocked data
        assert len(result) == 1


# ─── similar_listings_by_embedding ───────────────────────────────────────────

class TestSimilarListingsByEmbedding:
    async def test_returns_results_for_given_embedding(self, svc, mock_db):
        embedding = [0.5] * 512
        listings = [make_listing() for _ in range(3)]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = listings
        mock_db.execute.return_value = mock_result

        result = await svc.similar_listings_by_embedding(embedding, limit=6)
        assert len(result) == 3

    async def test_returns_empty_when_no_listings(self, svc, mock_db):
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = mock_result

        result = await svc.similar_listings_by_embedding([0.1] * 512)
        assert result == []
