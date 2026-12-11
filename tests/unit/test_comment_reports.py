from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from routes import comment_reports as reports


def client_with(rows):
    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.side_effect = [SimpleNamespace(data=row) for row in rows]
    return client


def test_submission_uses_authenticated_identity_and_preserves_snapshot(monkeypatch):
    comment = {"id": 4, "user_id": "author", "novel_id": 8, "comment": "Original"}
    client = client_with([[comment], [{"id": "author", "username": "Writer"}], [{"id": 8, "title": "Book"}], [{"id": "reader", "username": "Reader"}]])
    monkeypatch.setattr(reports, "create_service_client", lambda: client)
    reports.submit_report(reports.ReportCreate(target_type="novel_review", target_id=4, reason="spam"), ("reader", None))
    payload = client.table.return_value.insert.call_args.args[0]
    assert payload["reporter_id"] == "reader"
    assert payload["snapshot"]["comment"]["comment"] == "Original"
    assert payload["snapshot"]["author"]["id"] == "author"


def test_private_list_is_checked_before_report_write(monkeypatch):
    client = client_with([[{"id": 2, "user_id": "author", "reading_list_id": "private", "comment": "Secret"}]])
    monkeypatch.setattr(reports, "create_service_client", lambda: client)
    def deny(*args):
        raise HTTPException(404, "Reading list not found.")
    monkeypatch.setattr(reports, "_load_viewable_list", deny)
    with pytest.raises(HTTPException) as error:
        reports.submit_report(reports.ReportCreate(target_type="list_review", target_id=2, reason="other"), ("reader", None))
    assert error.value.status_code == 404
    client.table.return_value.insert.assert_not_called()


def test_payload_rejects_spoofed_reporter():
    with pytest.raises(ValidationError):
        reports.ReportCreate(target_type="novel_review", target_id=1, reason="spam", reporter_id="someone")


def test_admin_routes_require_special():
    for route in reports.router.routes:
        if route.path.startswith("/api/admin/"):
            assert any(dependency.call is reports.require_special for dependency in route.dependant.dependencies)


def test_duplicate_does_not_replace_original_snapshot(monkeypatch):
    comment={"id": 1, "user_id": "author", "novel_id": 8, "comment": "Text"}
    client=client_with([[comment], [{"username": "Author"}], [{"id": 8, "title": "Book"}], [{"username": "Reader"}]])
    client.table.return_value.insert.return_value.execute.side_effect=Exception("23505 duplicate key")
    monkeypatch.setattr(reports, "create_service_client", lambda: client)
    result=reports.submit_report(reports.ReportCreate(target_type="novel_review", target_id=1, reason="spam"), ("reader", None))
    assert "already reported" in result["message"]
    client.table.return_value.update.assert_not_called()
