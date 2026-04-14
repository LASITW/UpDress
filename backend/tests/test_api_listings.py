"""
Integration tests for GET /listings and GET /listings/{id}

Tests cover:
  - 200 with empty filter set
  - Filter validation (invalid condition, brand_tier, aesthetic → 422)
  - Price range validation (min > max → 422)
  - Brand name pattern validation
  - Listing not found → 404
  - Pagination parameters validated
"""
import uuid
from unittest.mock import MagicMock

import pytest

from tests.conftest import make_listing


class TestBrowseListings:
    async def test_returns_200_with_no_filters(self, client, mock_db):
        listings = [make_listing() for _ in range(5)]
        r = MagicMock(); r.scalars.return_value.all.return_value = listings
        mock_db.execute.return_value = r

        response = await client.get("/listings")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    async def test_returns_empty_list_when_no_results(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/listings")
        assert response.status_code == 200
        assert response.json() == []

    async def test_invalid_condition_returns_422(self, client, mock_db):
        response = await client.get("/listings?condition=mint")
        assert response.status_code == 422

    async def test_valid_condition_returns_200(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/listings?condition=new")
        assert response.status_code == 200

    async def test_invalid_brand_tier_returns_422(self, client, mock_db):
        response = await client.get("/listings?brand_tier=premium-luxury-ultra")
        assert response.status_code == 422

    async def test_valid_brand_tier_returns_200(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/listings?brand_tier=luxury")
        assert response.status_code == 200

    async def test_invalid_aesthetic_returns_422(self, client, mock_db):
        response = await client.get("/listings?aesthetic=cybergoth")
        assert response.status_code == 422

    async def test_valid_aesthetic_returns_200(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/listings?aesthetic=streetwear")
        assert response.status_code == 200

    async def test_price_min_greater_than_max_returns_422(self, client, mock_db):
        response = await client.get("/listings?price_min=200&price_max=100")
        assert response.status_code == 422

    async def test_price_range_valid_returns_200(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/listings?price_min=50&price_max=200")
        assert response.status_code == 200

    async def test_negative_price_min_returns_422(self, client, mock_db):
        response = await client.get("/listings?price_min=-10")
        assert response.status_code == 422

    async def test_page_must_be_positive(self, client, mock_db):
        response = await client.get("/listings?page=0")
        assert response.status_code == 422

    async def test_page_size_exceeds_max_returns_422(self, client, mock_db):
        response = await client.get("/listings?page_size=999")
        assert response.status_code == 422

    async def test_brand_name_with_sql_injection_pattern_returns_422(self, client, mock_db):
        response = await client.get("/listings?brand='; DROP TABLE listings;--")
        assert response.status_code == 422

    async def test_multiple_aesthetics_accepted(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/listings?aesthetic=streetwear&aesthetic=minimalist")
        assert response.status_code == 200


class TestGetListingById:
    async def test_returns_listing_when_found(self, client, mock_db):
        listing = make_listing()
        r = MagicMock(); r.scalar_one_or_none.return_value = listing
        mock_db.execute.return_value = r

        response = await client.get(f"/listings/{listing.id}")
        assert response.status_code == 200

    async def test_returns_404_when_not_found(self, client, mock_db):
        r = MagicMock(); r.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = r

        response = await client.get(f"/listings/{uuid.uuid4()}")
        assert response.status_code == 404

    async def test_invalid_uuid_returns_422(self, client, mock_db):
        response = await client.get("/listings/not-a-uuid")
        assert response.status_code == 422
