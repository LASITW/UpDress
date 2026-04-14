"""
Integration tests for /bookmarks endpoints

Tests cover:
  - GET /bookmarks returns user's saved listings
  - POST /bookmarks/{id} saves a listing (201 idempotent)
  - DELETE /bookmarks/{id} removes a bookmark
  - 404 when listing not found during add
  - Invalid UUID → 422
"""
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import make_listing


class TestGetBookmarks:
    async def test_returns_empty_list_when_no_bookmarks(self, client, mock_db):
        r = MagicMock(); r.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = r

        response = await client.get("/bookmarks")
        assert response.status_code == 200
        assert response.json() == []

    async def test_returns_bookmarked_listings(self, client, mock_db):
        listings = [make_listing(), make_listing()]
        r = MagicMock(); r.scalars.return_value.all.return_value = listings
        mock_db.execute.return_value = r

        response = await client.get("/bookmarks")
        assert response.status_code == 200
        assert len(response.json()) == 2


class TestAddBookmark:
    async def test_adds_bookmark_successfully(self, client, mock_db):
        listing = make_listing()
        mock_db.get = AsyncMock(return_value=listing)

        r_existing = MagicMock(); r_existing.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = r_existing

        response = await client.post(f"/bookmarks/{listing.id}")
        assert response.status_code == 204

    async def test_idempotent_when_already_bookmarked(self, client, mock_db):
        listing = make_listing()
        mock_db.get = AsyncMock(return_value=listing)

        existing_bookmark = MagicMock()
        r_existing = MagicMock(); r_existing.scalar_one_or_none.return_value = existing_bookmark
        mock_db.execute.return_value = r_existing

        response = await client.post(f"/bookmarks/{listing.id}")
        assert response.status_code == 204
        # Should NOT call db.add again
        mock_db.add.assert_not_called()

    async def test_returns_404_when_listing_not_found(self, client, mock_db):
        mock_db.get = AsyncMock(return_value=None)

        response = await client.post(f"/bookmarks/{uuid.uuid4()}")
        assert response.status_code == 404

    async def test_invalid_uuid_returns_422(self, client, mock_db):
        response = await client.post("/bookmarks/not-a-uuid")
        assert response.status_code == 422


class TestRemoveBookmark:
    async def test_removes_bookmark_successfully(self, client, mock_db):
        r = MagicMock()
        mock_db.execute.return_value = r

        response = await client.delete(f"/bookmarks/{uuid.uuid4()}")
        assert response.status_code == 204

    async def test_idempotent_when_not_bookmarked(self, client, mock_db):
        """Deleting a non-existent bookmark should still return 204."""
        r = MagicMock()
        mock_db.execute.return_value = r

        response = await client.delete(f"/bookmarks/{uuid.uuid4()}")
        assert response.status_code == 204

    async def test_invalid_uuid_returns_422(self, client, mock_db):
        response = await client.delete("/bookmarks/xyz")
        assert response.status_code == 422
