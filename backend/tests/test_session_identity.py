"""The browser's session ID must survive its first request, or taste is never kept."""
import uuid
from unittest.mock import MagicMock

from app.core.dependencies import get_session_id


async def test_unknown_id_is_kept(mock_db):
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = result
    browser_id = uuid.uuid4()

    assert await get_session_id(str(browser_id), mock_db) == browser_id

    insert = mock_db.execute.call_args_list[-1].args[0]
    assert insert.compile().params["session_id"] == browser_id
    mock_db.commit.assert_awaited()
