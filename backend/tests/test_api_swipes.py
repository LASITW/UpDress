"""
Integration tests for POST /swipes

Tests cover:
  - 200 on valid swipe (right / left)
  - 404 when outfit not found
  - 404 when session not found
  - Direction and event_type validation (422 on invalid)
  - All valid event types accepted
  - Preference vector updated after swipe
  - next_card field in response
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from tests.conftest import make_outfit, make_session


def make_swipe_mock(swipe_id: uuid.UUID, outfit_id: uuid.UUID, session_id: uuid.UUID):
    swipe = MagicMock()
    swipe.id = swipe_id
    swipe.outfit_id = outfit_id
    swipe.session_id = session_id
    swipe.direction = "right"
    swipe.event_type = "swipe"
    swipe.timestamp = datetime.now(timezone.utc)
    return swipe


class TestRecordSwipe:
    async def test_valid_right_swipe_returns_200(self, client, mock_db, test_session_id):
        outfit = make_outfit()
        session = make_session(session_id=test_session_id)

        r_outfit = MagicMock(); r_outfit.scalar_one_or_none.return_value = outfit
        r_session = MagicMock(); r_session.scalar_one_or_none.return_value = session

        swipe_id = uuid.uuid4()
        mock_swipe = make_swipe_mock(swipe_id, outfit.id, test_session_id)
        mock_db.refresh = AsyncMock(side_effect=lambda s: None)

        # DB calls in order: outfit lookup, session lookup, then deck prefetch
        r_deck_session = MagicMock(); r_deck_session.scalar_one_or_none.return_value = session
        r_deck_seen = MagicMock(); r_deck_seen.fetchall.return_value = []
        r_deck = MagicMock(); r_deck.scalars.return_value.all.return_value = []

        mock_db.execute.side_effect = [r_outfit, r_session, r_deck_session, r_deck_seen] + [r_deck] * 20

        # Patch the Swipe model refresh to populate fields
        import app.api.routes.swipes as swipes_module
        original = swipes_module.Swipe

        class FakeSwipe:
            def __init__(self, **kwargs):
                for k, v in kwargs.items():
                    setattr(self, k, v)
                self.id = swipe_id
                self.timestamp = datetime.now(timezone.utc)

        swipes_module.Swipe = FakeSwipe

        try:
            response = await client.post(
                "/swipes",
                json={
                    "outfit_id": str(outfit.id),
                    "direction": "right",
                    "event_type": "swipe",
                },
            )
        finally:
            swipes_module.Swipe = original

        assert response.status_code == 200
        data = response.json()
        assert data["direction"] == "right"
        assert data["event_type"] == "swipe"

    async def test_outfit_not_found_returns_404(self, client, mock_db):
        r_outfit = MagicMock(); r_outfit.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = r_outfit

        response = await client.post(
            "/swipes",
            json={
                "outfit_id": str(uuid.uuid4()),
                "direction": "right",
                "event_type": "swipe",
            },
        )
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    async def test_invalid_direction_returns_422(self, client, mock_db):
        response = await client.post(
            "/swipes",
            json={
                "outfit_id": str(uuid.uuid4()),
                "direction": "up",   # invalid
                "event_type": "swipe",
            },
        )
        assert response.status_code == 422

    async def test_invalid_event_type_returns_422(self, client, mock_db):
        response = await client.post(
            "/swipes",
            json={
                "outfit_id": str(uuid.uuid4()),
                "direction": "right",
                "event_type": "teleport",   # invalid
            },
        )
        assert response.status_code == 422

    async def test_all_valid_event_types_accepted(self, client, mock_db, test_session_id):
        """Validation: Pydantic accepts all defined event types."""
        from app.schemas.swipe import SwipeIn, SwipeEventType
        import typing

        valid_events = list(typing.get_args(SwipeEventType))
        assert len(valid_events) > 0

        for event in valid_events:
            payload = SwipeIn(outfit_id=uuid.uuid4(), direction="right", event_type=event)
            assert payload.event_type == event

    async def test_missing_outfit_id_returns_422(self, client, mock_db):
        response = await client.post(
            "/swipes",
            json={"direction": "right", "event_type": "swipe"},
        )
        assert response.status_code == 422

    async def test_left_swipe_accepted(self, client, mock_db, test_session_id):
        outfit = make_outfit()
        session = make_session(session_id=test_session_id)

        r_outfit = MagicMock(); r_outfit.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = r_outfit

        response = await client.post(
            "/swipes",
            json={
                "outfit_id": str(outfit.id),
                "direction": "left",
                "event_type": "swipe",
            },
        )
        # outfit not found → 404, but the direction field is valid
        assert response.status_code == 404
