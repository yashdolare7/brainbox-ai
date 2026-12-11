import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app.services.auth_service import AuthError, AuthService


class FakeVectorStore:
    def set_document_owner(self, document_id, owner_id):
        return None

    def delete_document(self, document_id, owner_id=None):
        return None


def create_service(tmp_path):
    return AuthService(tmp_path / "brainbox.db", FakeVectorStore())


def test_registration_hashes_password_and_logout_revokes_session(tmp_path):
    service = create_service(tmp_path)

    result = service.register("Test User", "person@example.com", "StrongPass1!")

    with sqlite3.connect(service.db_path) as db:
        password_hash = db.execute(
            "SELECT password_hash FROM users WHERE user_id = ?",
            (result["user"]["id"],),
        ).fetchone()[0]
    assert password_hash.startswith("$argon2id$")
    assert password_hash != "StrongPass1!"
    assert service.get_principal(result["token"]).id == result["user"]["id"]

    service.logout(result["token"])

    assert service.get_principal(result["token"]) is None


def test_registration_rejects_case_insensitive_duplicate_email(tmp_path):
    service = create_service(tmp_path)
    service.register("Test User", "Person@example.com", "StrongPass1!")

    with pytest.raises(AuthError) as error:
        service.register("Another User", "person@EXAMPLE.com", "StrongPass1!")

    assert error.value.code == "EMAIL_ALREADY_REGISTERED"


def test_login_issues_session_and_rejects_incorrect_password(tmp_path):
    service = create_service(tmp_path)
    service.register("Test User", "person@example.com", "StrongPass1!")

    result = service.login("PERSON@example.com", "StrongPass1!")
    assert service.get_principal(result["token"]).id == result["user"]["id"]

    with pytest.raises(AuthError) as error:
        service.login("person@example.com", "WrongPass1!")
    assert error.value.code == "INVALID_CREDENTIALS"


def test_demo_sessions_have_isolated_owner_ids(tmp_path):
    service = create_service(tmp_path)

    first = service.create_demo_session()
    second = service.create_demo_session()

    assert first["user"]["id"] != second["user"]["id"]
    assert service.get_principal(first["token"]).id == first["user"]["id"]
    assert service.get_principal(second["token"]).id == second["user"]["id"]


def test_expired_demo_workspace_is_removed_when_next_demo_starts(
    tmp_path, monkeypatch
):
    import app.services.auth_service as auth_module

    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(auth_module, "_utcnow", lambda: now)
    service = create_service(tmp_path)
    first = service.create_demo_session()
    with sqlite3.connect(service.db_path) as db:
        db.execute(
            """
            INSERT INTO documents
                (document_id, filename, file_type, status, created_at, owner_id)
            VALUES ('demo_doc', 'notes.txt', 'txt', 'indexed', ?, ?)
            """,
            (auth_module._isoformat(now), first["user"]["id"]),
        )

    monkeypatch.setattr(auth_module, "_utcnow", lambda: now + timedelta(hours=3))
    service.create_demo_session()

    with sqlite3.connect(service.db_path) as db:
        old_session = db.execute(
            "SELECT COUNT(*) FROM auth_sessions WHERE token_hash = ?",
            (auth_module._hash_token(first["token"]),),
        ).fetchone()[0]
        old_documents = db.execute(
            "SELECT COUNT(*) FROM documents WHERE owner_id = ?",
            (first["user"]["id"],),
        ).fetchone()[0]
    assert old_session == 0
    assert old_documents == 0


def test_expired_session_is_rejected_and_removed(tmp_path, monkeypatch):
    import app.services.auth_service as auth_module

    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(auth_module, "_utcnow", lambda: now)
    service = create_service(tmp_path)
    result = service.register("Test User", "person@example.com", "StrongPass1!")

    monkeypatch.setattr(auth_module, "_utcnow", lambda: now + timedelta(hours=13))

    assert service.get_principal(result["token"]) is None
    with sqlite3.connect(service.db_path) as db:
        sessions = db.execute("SELECT COUNT(*) FROM auth_sessions").fetchone()[0]
    assert sessions == 0
