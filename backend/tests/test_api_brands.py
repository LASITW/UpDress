"""
Integration tests for /brands endpoints

Tests cover:
  - GET /brands/recommended — returns ranked list
  - GET /brands/{name} — found / not found / name too long
  - GET /brands/{name}/listings — pagination
  - POST /brands/{name}/follow — follow / idempotent
  - DELETE /brands/{name}/follow — unfollow
"""
import uuid
from unittest.mock import MagicMock, AsyncMock

import pytest

from tests.conftest import make_brand, make_listing


class TestGetRecommendedBrands:
    async def test_returns_200_with_empty_list(self, client, mock_db):
        r_followed = MagicMock(); r_followed.fetchall.return_value = []
        r_brands = MagicMock(); r_brands.scalars.return_value.all.return_value = []
        r_emb = MagicMock(); r_emb.fetchall.return_value = []
        mock_db.execute.side_effect = [r_followed, r_brands, r_emb]

        response = await client.get("/brands/recommended")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    async def test_limit_param_accepted(self, client, mock_db):
        r_followed = MagicMock(); r_followed.fetchall.return_value = []
        r_brands = MagicMock(); r_brands.scalars.return_value.all.return_value = []
        r_emb = MagicMock(); r_emb.fetchall.return_value = []
        mock_db.execute.side_effect = [r_followed, r_brands, r_emb]

        response = await client.get("/brands/recommended?limit=5")
        assert response.status_code == 200

    async def test_limit_above_50_returns_422(self, client, mock_db):
        response = await client.get("/brands/recommended?limit=100")
        assert response.status_code == 422


class TestGetBrand:
    async def test_returns_brand_when_found(self, client, mock_db, test_session_id):
        brand = make_brand(name="Supreme")
        r_brand = MagicMock(); r_brand.scalar_one_or_none.return_value = brand
        r_follow = MagicMock(); r_follow.scalar_one_or_none.return_value = None
        mock_db.execute.side_effect = [r_brand, r_follow]

        response = await client.get("/brands/Supreme")
        assert response.status_code == 200

    async def test_returns_404_when_not_found(self, client, mock_db):
        r_brand = MagicMock(); r_brand.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = r_brand

        response = await client.get("/brands/NonExistentBrand")
        assert response.status_code == 404

    async def test_brand_name_too_long_returns_422(self, client, mock_db):
        long_name = "A" * 256
        response = await client.get(f"/brands/{long_name}")
        assert response.status_code == 422


class TestGetBrandListings:
    async def test_returns_listings_for_brand(self, client, mock_db):
        listings = [make_listing(brand="Nike"), make_listing(brand="Nike")]
        r = MagicMock(); r.scalars.return_value.all.return_value = listings
        mock_db.execute.return_value = r

        response = await client.get("/brands/Nike/listings")
        assert response.status_code == 200

    async def test_empty_results_for_unknown_brand(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/brands/XYZUnknownBrand123/listings")
        assert response.status_code == 200
        assert response.json() == []

    async def test_pagination_params_accepted(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/brands/Nike/listings?page=2&page_size=20")
        assert response.status_code == 200


class TestFollowBrand:
    async def test_follow_brand_returns_204(self, client, mock_db, test_session_id):
        r_existing = MagicMock(); r_existing.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = r_existing

        response = await client.post("/brands/Supreme/follow")
        assert response.status_code == 204

    async def test_follow_idempotent(self, client, mock_db, test_session_id):
        existing_follow = MagicMock()
        r_existing = MagicMock(); r_existing.scalar_one_or_none.return_value = existing_follow
        mock_db.execute.return_value = r_existing

        response = await client.post("/brands/Supreme/follow")
        assert response.status_code == 204
        mock_db.add.assert_not_called()


class TestUnfollowBrand:
    async def test_unfollow_brand_returns_204(self, client, mock_db, test_session_id):
        r = MagicMock()
        mock_db.execute.return_value = r

        response = await client.delete("/brands/Supreme/follow")
        assert response.status_code == 204

    async def test_unfollow_idempotent_when_not_followed(self, client, mock_db):
        r = MagicMock()
        mock_db.execute.return_value = r

        response = await client.delete("/brands/Supreme/follow")
        assert response.status_code == 204
