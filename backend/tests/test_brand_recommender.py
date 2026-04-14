"""
Unit tests for app.services.brand_recommender.BrandRecommender and helpers.

Tests cover:
  - cosine similarity math
  - user aesthetic embedding computation
  - brand scoring and ranking
  - filtering of already-followed brands
  - edge cases: no swipes, no brand vectors
"""
import math
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.brand_recommender import (
    BrandRecommender,
    _cosine_similarity,
    _get_user_aesthetic_embedding,
)
from tests.conftest import make_brand, make_session


# ─── _cosine_similarity ───────────────────────────────────────────────────────

class TestCosineSimilarity:
    def test_identical_vectors_return_one(self):
        v = [1.0, 0.5, -0.3]
        assert _cosine_similarity(v, v) == pytest.approx(1.0, abs=1e-6)

    def test_orthogonal_vectors_return_zero(self):
        a = [1.0, 0.0]
        b = [0.0, 1.0]
        assert _cosine_similarity(a, b) == pytest.approx(0.0, abs=1e-6)

    def test_opposite_vectors_return_minus_one(self):
        a = [1.0, 0.0]
        b = [-1.0, 0.0]
        assert _cosine_similarity(a, b) == pytest.approx(-1.0, abs=1e-6)

    def test_zero_vector_returns_zero(self):
        a = [0.0, 0.0]
        b = [1.0, 0.0]
        assert _cosine_similarity(a, b) == 0.0

    def test_both_zero_returns_zero(self):
        assert _cosine_similarity([0.0], [0.0]) == 0.0

    def test_result_in_range_minus_one_to_one(self):
        import random
        for _ in range(20):
            a = [random.gauss(0, 1) for _ in range(64)]
            b = [random.gauss(0, 1) for _ in range(64)]
            sim = _cosine_similarity(a, b)
            assert -1.0 <= sim <= 1.0


# ─── _get_user_aesthetic_embedding ───────────────────────────────────────────

class TestGetUserAestheticEmbedding:
    async def test_returns_none_when_no_right_swipes(self):
        db = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        db.execute.return_value = mock_result

        result = await _get_user_aesthetic_embedding(db, uuid.uuid4())
        assert result is None

    async def test_returns_mean_of_embeddings(self):
        db = AsyncMock()
        embeddings = [[1.0, 0.0], [0.0, 1.0]]
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [(e,) for e in embeddings]
        db.execute.return_value = mock_result

        result = await _get_user_aesthetic_embedding(db, uuid.uuid4())
        assert result is not None
        assert len(result) == 2
        assert result[0] == pytest.approx(0.5)
        assert result[1] == pytest.approx(0.5)

    async def test_single_embedding_returned_as_is(self):
        db = AsyncMock()
        emb = [0.3, 0.7, 0.1]
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [(emb,)]
        db.execute.return_value = mock_result

        result = await _get_user_aesthetic_embedding(db, uuid.uuid4())
        assert result == pytest.approx(emb)

    async def test_none_embeddings_are_filtered(self):
        db = AsyncMock()
        mock_result = MagicMock()
        # mix of None and real embedding
        mock_result.fetchall.return_value = [(None,), ([1.0, 0.0],)]
        db.execute.return_value = mock_result

        result = await _get_user_aesthetic_embedding(db, uuid.uuid4())
        assert result == pytest.approx([1.0, 0.0])


# ─── BrandRecommender.get_new_to_you ─────────────────────────────────────────

class TestBrandRecommenderGetNewToYou:
    @pytest.fixture
    def recommender(self, mock_db):
        return BrandRecommender(mock_db)

    async def test_returns_empty_when_no_brands(self, recommender, mock_db, test_session_id):
        # No followed brands
        r_followed = MagicMock(); r_followed.fetchall.return_value = []
        # No brands in DB
        r_brands = MagicMock(); r_brands.scalars.return_value.all.return_value = []
        # No user embedding
        r_emb = MagicMock(); r_emb.fetchall.return_value = []

        mock_db.execute.side_effect = [r_followed, r_brands, r_emb]

        result = await recommender.get_new_to_you(test_session_id, limit=20)
        assert result == []

    async def test_followed_brands_are_excluded(self, recommender, mock_db, test_session_id):
        followed_name = "Nike"
        r_followed = MagicMock()
        r_followed.fetchall.return_value = [(followed_name,)]

        brand_not_followed = make_brand(name="Stussy")
        brand_followed = make_brand(name=followed_name)

        r_brands = MagicMock()
        r_brands.scalars.return_value.all.return_value = [brand_not_followed]

        r_emb = MagicMock(); r_emb.fetchall.return_value = []

        mock_db.execute.side_effect = [r_followed, r_brands, r_emb]

        result = await recommender.get_new_to_you(test_session_id, limit=20)
        names = [b.name for b in result]
        assert "Nike" not in names
        assert "Stussy" in names

    async def test_brands_ranked_by_cosine_similarity(self, recommender, mock_db, test_session_id):
        user_emb = [1.0, 0.0, 0.0]

        brand_close = make_brand(name="HighMatch", vector=[0.9, 0.1, 0.0])
        brand_far   = make_brand(name="LowMatch",  vector=[0.0, 0.0, 1.0])

        r_followed = MagicMock(); r_followed.fetchall.return_value = []
        r_brands = MagicMock(); r_brands.scalars.return_value.all.return_value = [brand_far, brand_close]
        r_emb = MagicMock(); r_emb.fetchall.return_value = [(user_emb,)]

        mock_db.execute.side_effect = [r_followed, r_brands, r_emb]

        result = await recommender.get_new_to_you(test_session_id, limit=20)
        assert result[0].name == "HighMatch"

    async def test_limit_is_respected(self, recommender, mock_db, test_session_id):
        r_followed = MagicMock(); r_followed.fetchall.return_value = []
        brands = [make_brand(name=f"Brand{i}") for i in range(10)]
        r_brands = MagicMock(); r_brands.scalars.return_value.all.return_value = brands
        r_emb = MagicMock(); r_emb.fetchall.return_value = []

        mock_db.execute.side_effect = [r_followed, r_brands, r_emb]

        result = await recommender.get_new_to_you(test_session_id, limit=3)
        assert len(result) <= 3

    async def test_brand_without_vector_gets_zero_score(self, recommender, mock_db, test_session_id):
        user_emb = [1.0, 0.0]
        brand_no_vec = make_brand(name="NoVec", vector=None)

        r_followed = MagicMock(); r_followed.fetchall.return_value = []
        r_brands = MagicMock(); r_brands.scalars.return_value.all.return_value = [brand_no_vec]
        r_emb = MagicMock(); r_emb.fetchall.return_value = [(user_emb,)]

        mock_db.execute.side_effect = [r_followed, r_brands, r_emb]

        result = await recommender.get_new_to_you(test_session_id, limit=5)
        assert len(result) == 1
        assert result[0].score == pytest.approx(0.0)
