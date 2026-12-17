"""Tests for brands asking to be listed."""
import pytest

from app.api.routes.submissions import PERMISSION
from app.core.rate_limit import limiter

VALID = {
    "brand_name": "Acme", "website": "https://acme.test", "contact_email": "hello@acme.test",
    "sells": "women", "aesthetics": ["cottagecore"], "permission": True,
}


@pytest.fixture(autouse=True)
def fresh_limits():
    limiter.reset()
    yield
    limiter.reset()


async def test_submission_is_recorded_with_what_they_agreed_to(client, mock_db):
    response = await client.post("/brand-submissions", json=VALID)
    assert response.status_code == 201
    assert response.json() == {"status": "received"}   # contact details aren't echoed
    saved = mock_db.add.call_args.args[0]
    assert (saved.brand_name, saved.permission_text) == ("Acme", PERMISSION)
    mock_db.commit.assert_awaited()


@pytest.mark.parametrize("change", [
    {"permission": False}, {"website": "javascript:alert(1)"}, {"website": "acme"}, {"contact_email": "nope"},
    {"brand_name": "  "}, {"aesthetics": ["y2k", "sport", "preppy", "vintage"]}, {"sells": "kids"}, {"feed_url": "ftp://x.test/a"},
])
async def test_bad_submissions_are_rejected(client, mock_db, change):
    assert (await client.post("/brand-submissions", json={**VALID, **change})).status_code == 422
    mock_db.add.assert_not_called()


async def test_new_sessions_do_not_get_round_the_limit(client):
    codes = [
        (await client.post("/brand-submissions", json=VALID, headers={"X-Session-ID": f"session-{n}"})).status_code
        for n in range(6)
    ]
    assert codes == [201] * 5 + [429]
