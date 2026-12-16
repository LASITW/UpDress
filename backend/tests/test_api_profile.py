"""Tests for /profile and /vibes."""
from unittest.mock import MagicMock

import pytest

from app.api.routes import profile
from tests.conftest import make_session


@pytest.fixture
def session(mock_db):
    s = make_session(
        preference_vector={"aesthetic": {"workwear": 0.5, "y2k": -0.4, "preppy": 0.05}, "color": {"navy": 0.3}},
        total_swipes=12,
    )
    s.shop_for, s.vibes = "men", ["workwear"]
    result = MagicMock()
    result.scalar_one.return_value = s
    mock_db.execute.return_value = result
    return s


async def test_profile_reports_only_real_preferences(client, session):
    body = (await client.get("/profile")).json()
    assert body["shop_for"] == "men"
    assert body["leaning"] == {"aesthetic": ["workwear"], "color": ["navy"], "type": []}


async def test_save_profile(client, session, mock_db):
    response = await client.put("/profile", json={"shop_for": "men", "vibes": ["workwear"]})
    assert response.status_code == 200
    mock_db.commit.assert_awaited()


@pytest.mark.parametrize("body", [
    {"shop_for": "kids"},
    {"shop_for": "men", "vibes": ["cybergoth"]},
    {"shop_for": "men", "vibes": ["y2k", "sport", "preppy", "vintage", "workwear", "techwear"]},
])
async def test_bad_profile_is_rejected(client, session, body):
    assert (await client.put("/profile", json=body)).status_code == 422


async def test_vibes_with_empty_catalogue(client, mock_db, monkeypatch, catalog):
    from app.services import deck_curator
    monkeypatch.setattr(profile, "outfit_index", deck_curator.outfit_index)
    response = await client.get("/vibes?shop_for=women")
    assert response.status_code == 200
    assert response.json() == []
