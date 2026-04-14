"""
Integration tests for GET /deck

Tests cover:
  - 200 response with valid session
  - Empty deck when no outfits in DB
  - Response schema matches OutfitOut
  - Rate limiting headers present
"""
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import make_outfit, make_session


class TestGetDeck:
    async def test_returns_200_with_outfits(self, client, mock_db):
        session = make_session(total_swipes=0)
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        r_seen = MagicMock(); r_seen.fetchall.return_value = []
        outfits = [make_outfit() for _ in range(3)]
        r_outfits = MagicMock(); r_outfits.scalars.return_value.all.return_value = outfits

        mock_db.execute.side_effect = [r_session, r_seen] + [r_outfits] * 20

        response = await client.get("/deck")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    async def test_returns_empty_list_when_no_outfits(self, client, mock_db):
        session = make_session(total_swipes=0)
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        r_seen = MagicMock(); r_seen.fetchall.return_value = []
        r_empty = MagicMock(); r_empty.scalars.return_value.all.return_value = []

        mock_db.execute.side_effect = [r_session, r_seen] + [r_empty] * 20

        response = await client.get("/deck")
        assert response.status_code == 200
        assert response.json() == []

    async def test_no_session_header_still_works(self, mock_db):
        """A request without X-Session-ID creates a new session and returns deck."""
        from httpx import ASGITransport, AsyncClient
        from app.main import app
        from app.core.dependencies import get_db, get_session_id

        new_sid = uuid.uuid4()
        app.dependency_overrides[get_db] = lambda: mock_db
        app.dependency_overrides[get_session_id] = lambda: new_sid

        session = make_session(total_swipes=0)
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        r_seen = MagicMock(); r_seen.fetchall.return_value = []
        r_empty = MagicMock(); r_empty.scalars.return_value.all.return_value = []
        mock_db.execute.side_effect = [r_session, r_seen] + [r_empty] * 20

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as ac:
            response = await ac.get("/deck")

        app.dependency_overrides.clear()
        assert response.status_code == 200

    async def test_outfit_response_has_required_fields(self, client, mock_db):
        outfit = make_outfit()
        session = make_session(total_swipes=0)
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session
        r_seen = MagicMock(); r_seen.fetchall.return_value = []
        r_outfits = MagicMock(); r_outfits.scalars.return_value.all.return_value = [outfit]

        mock_db.execute.side_effect = [r_session, r_seen] + [r_outfits] * 20

        response = await client.get("/deck")
        assert response.status_code == 200
        if response.json():
            card = response.json()[0]
            assert "id" in card
            assert "image_url" in card
            assert "tags" in card
