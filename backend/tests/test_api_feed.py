"""
Integration tests for GET /feed

Tests cover:
  - 200 with valid session
  - Pagination params validated
  - Empty feed when no listings
"""
import uuid
from unittest.mock import MagicMock

import pytest

from tests.conftest import make_listing, make_session


class TestGetFeed:
    async def test_returns_200(self, client, mock_db):
        session = make_session()
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        r_listings = MagicMock(); r_listings.scalars.return_value.all.return_value = []
        mock_db.execute.side_effect = [r_session, r_listings]

        response = await client.get("/feed")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    async def test_returns_listings(self, client, mock_db):
        session = make_session(preference_vector={"aesthetic": {"streetwear": 0.8}})
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        listings = [make_listing() for _ in range(5)]
        r_listings = MagicMock(); r_listings.scalars.return_value.all.return_value = listings
        mock_db.execute.side_effect = [r_session, r_listings]

        response = await client.get("/feed")
        assert response.status_code == 200
        assert len(response.json()) <= 5

    async def test_page_size_above_100_returns_422(self, client, mock_db):
        response = await client.get("/feed?page_size=999")
        assert response.status_code == 422

    async def test_page_zero_returns_422(self, client, mock_db):
        response = await client.get("/feed?page=0")
        assert response.status_code == 422

    async def test_page_2_accepted(self, client, mock_db):
        session = make_session()
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        r_listings = MagicMock(); r_listings.scalars.return_value.all.return_value = []
        mock_db.execute.side_effect = [r_session, r_listings]

        response = await client.get("/feed?page=2&page_size=20")
        assert response.status_code == 200
