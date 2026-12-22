from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException, Response
from routes import comment_follows as follows


def test_private_list_access_checked_before_follow(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(follows, "create_service_client", lambda: client)
    monkeypatch.setattr(follows, "one", lambda *args: {"id": 2, "reading_list_id": "private"})
    def deny(*args):
        raise HTTPException(404, "Not found")
    monkeypatch.setattr(follows, "_load_viewable_list", deny)
    with pytest.raises(HTTPException) as error:
        follows.follow_comment("list_review", 2, ("viewer", None))
    assert error.value.status_code == 404
    client.table.return_value.upsert.assert_not_called()


def test_follow_uses_session_identity_and_preserves_original_date(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(follows, "create_service_client", lambda: client)
    monkeypatch.setattr(follows, "load_target", lambda *args: {})
    assert follows.follow_comment("novel_reply", 4, ("viewer", None)) == {"following": True}
    call = client.table.return_value.upsert.call_args
    assert call.args[0] == {"user_id": "viewer", "target_type": "novel_reply", "target_id": 4}
    assert call.kwargs["ignore_duplicates"] is True


def test_unavailable_follow_hides_content_and_list_is_private(monkeypatch):
    client = MagicMock()
    query = client.table.return_value
    query.select.return_value.eq.return_value.order.return_value.order.return_value.order.return_value.range.return_value.execute.return_value = SimpleNamespace(data=[{
        "user_id": "viewer", "target_type": "list_review", "target_id": 4, "created_at": "today"}])
    monkeypatch.setattr(follows, "create_service_client", lambda: client)
    def unavailable(*args):
        raise HTTPException(404, "Private list")
    monkeypatch.setattr(follows, "load_target", unavailable)
    response = Response()
    result = follows.list_follows(response, 1, ("viewer", None))
    assert result["items"] == [{"target_type": "list_review", "target_id": 4, "created_at": "today", "unavailable": True}]
    query.select.return_value.eq.assert_called_once_with("user_id", "viewer")
    assert response.headers["cache-control"] == "no-store"


def test_unfollow_only_deletes_own_subscription_without_access_requirement(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(follows, "create_service_client", lambda: client)
    assert follows.unfollow_comment("novel_reply", 4, ("viewer", None)) == {"following": False}
    client.table.return_value.delete.return_value.eq.assert_called_once_with("user_id", "viewer")


def test_every_route_requires_authentication():
    for route in follows.router.routes:
        assert any(d.call is follows.get_current_user for d in route.dependant.dependencies)
