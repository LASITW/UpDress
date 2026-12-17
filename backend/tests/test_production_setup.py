"""What keeps the live site inside its free plans and safe."""
import subprocess
import sys
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest
from sqlalchemy.exc import IntegrityError
from vercel.schedules import get_registered_schedules

from app.core.rate_limit import client_address
from app.db.base import connection_options
from app.ml import local_clip
from app.services import upkeep
from app.services.catalog_index import unpack


def test_the_api_loads_none_of_the_heavy_import_tools():
    heavy = ["fastembed", "onnxruntime", "playwright", "celery", "scipy"]
    code = f"import sys, app.main; print([m for m in {heavy} if m in sys.modules])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip().splitlines()[-1] == "[]"


def test_jobs_load_without_the_local_only_packages():
    code = ("import sys\nfor m in ('playwright', 'celery', 'redis', 'imagehash', 'colorthief', 'bs4'): sys.modules[m] = None\n"
            "import app.jobs, app.services.catalog")
    subprocess.run([sys.executable, "-c", code], capture_output=True, check=True)


def test_jobs_fit_the_free_plan():
    import app.jobs  # noqa: F401
    jobs = {s.name: s for s in get_registered_schedules()}
    assert set(jobs) == {"import-products", "daily-upkeep"}
    assert app.jobs.TURN.total_seconds() <= 300


def test_shared_connections_never_reuse_prepared_statements():
    options = connection_options("postgresql+asyncpg://u:p@pooler.test:6543/postgres")["connect_args"]
    assert options["statement_cache_size"] == 0 and options["ssl"] == "require"
    assert options["prepared_statement_name_func"]() != options["prepared_statement_name_func"]()
    assert connection_options("postgresql+asyncpg://u:p@localhost:5432/x") == {}


@pytest.mark.parametrize("on_vercel, expected", [("1", "9.9.9.9"), ("", "1.2.3.4")])
def test_limits_follow_the_address_not_the_session(monkeypatch, on_vercel, expected):
    monkeypatch.setenv("VERCEL", on_vercel)
    request = SimpleNamespace(headers={"X-Real-IP": "9.9.9.9", "X-Session-ID": "made-up"},
                              client=SimpleNamespace(host="1.2.3.4"))
    assert client_address(request) == expected


def test_half_precision_vectors_unpack():
    values = np.array([0.5, -0.25, 0.125], dtype=">f2")
    assert unpack(b"\x00\x03\x00\x00" + values.tobytes()).tolist() == [0.5, -0.25, 0.125]


def test_saved_text_vectors_cover_every_prompt():
    assert local_clip.aesthetic_vectors().shape == (len(local_clip.AESTHETICS), 512)
    assert local_clip._styling_vectors().shape == (2, 512)


async def test_a_swipe_sent_twice_counts_once(client, mock_db):
    outfit, first = MagicMock(tags={}), MagicMock(direction="right", event_type="swipe", id=uuid.uuid4(), outfit_id=uuid.uuid4())
    from datetime import datetime, timezone
    first.timestamp = datetime.now(timezone.utc)
    session = MagicMock(preference_vector={}, total_swipes=4)
    mock_db.execute.side_effect = [MagicMock(scalar_one_or_none=lambda: outfit), MagicMock(scalar_one_or_none=lambda: session)]
    mock_db.flush.side_effect = IntegrityError("", {}, Exception())
    mock_db.scalar.return_value = first
    response = await client.post("/swipes", json={"outfit_id": str(first.outfit_id), "direction": "right"})
    assert response.status_code == 200 and response.json()["id"] == str(first.id)
    assert session.total_swipes == 4


@pytest.mark.parametrize("payload, status", [
    ({"kind": "remove_photos", "brand": "Acme", "message": "Please remove", "contact_email": "a@acme.test"}, 201),
    ({"kind": "remove_photos", "message": "Please remove"}, 422),
    ({"kind": "wrong_label", "message": "That's a skirt"}, 201),
    ({"kind": "other", "message": "  "}, 422),
])
async def test_reports(client, payload, status):
    assert (await client.post("/reports", json=payload)).status_code == status


async def test_upkeep_health_gives_no_details(client, monkeypatch):
    async def problems():
        return ["Not updated for 3 days: Acme"]
    monkeypatch.setattr("app.main.find_problems", problems)
    response = await client.get("/health/upkeep")
    assert response.status_code == 503 and response.json() == {"ok": False}


async def test_a_failed_alert_does_not_reveal_its_link(monkeypatch):
    import httpx
    real = httpx.AsyncClient
    monkeypatch.setattr(upkeep.settings, "ALERT_WEBHOOK_URL", "https://hooks.test/secret")
    monkeypatch.setattr(upkeep.httpx, "AsyncClient",
                        lambda **_: real(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    with pytest.raises(RuntimeError) as e:
        await upkeep.alert(["x"])
    assert "secret" not in str(e.value)
