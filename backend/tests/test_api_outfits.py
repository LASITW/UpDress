"""
Integration tests for /outfits endpoints

Tests cover:
  - GET /outfits/{id} — found / not found / invalid UUID
  - GET /outfits/{id}/similar — returns list, handles missing embedding
"""
import uuid
from unittest.mock import MagicMock

import pytest

from tests.conftest import make_outfit


class TestGetOutfit:
    async def test_returns_outfit_when_found(self, client, mock_db):
        outfit = make_outfit()
        # outfit.__dict__ needs to serialize properly
        outfit.items = []
        r = MagicMock(); r.scalar_one_or_none.return_value = outfit
        mock_db.execute.return_value = r

        response = await client.get(f"/outfits/{outfit.id}")
        assert response.status_code == 200

    async def test_returns_404_when_not_found(self, client, mock_db):
        r = MagicMock(); r.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = r

        response = await client.get(f"/outfits/{uuid.uuid4()}")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    async def test_invalid_uuid_returns_422(self, client, mock_db):
        response = await client.get("/outfits/not-a-uuid")
        assert response.status_code == 422


class TestGetSimilarOutfits:
    async def test_returns_similar_outfits_list(self, client, mock_db):
        outfit_id = uuid.uuid4()
        embedding = [0.1] * 512

        r_source = MagicMock(); r_source.one_or_none.return_value = (embedding, "men")
        similar_outfits = [make_outfit() for _ in range(3)]
        r_similar = MagicMock(); r_similar.scalars.return_value.all.return_value = similar_outfits
        mock_db.execute.side_effect = [r_source, r_similar]

        response = await client.get(f"/outfits/{outfit_id}/similar")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    async def test_returns_empty_when_no_embedding(self, client, mock_db):
        outfit_id = uuid.uuid4()
        r_source = MagicMock(); r_source.one_or_none.return_value = (None,)
        mock_db.execute.return_value = r_source

        response = await client.get(f"/outfits/{outfit_id}/similar")
        assert response.status_code == 200
        assert response.json() == []

    async def test_limit_param_accepted(self, client, mock_db):
        outfit_id = uuid.uuid4()
        r_source = MagicMock(); r_source.one_or_none.return_value = None
        mock_db.execute.return_value = r_source

        response = await client.get(f"/outfits/{outfit_id}/similar?limit=3")
        assert response.status_code == 200

    async def test_limit_above_max_returns_422(self, client, mock_db):
        response = await client.get(f"/outfits/{uuid.uuid4()}/similar?limit=100")
        assert response.status_code == 422
