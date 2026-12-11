import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


class FakeVectorStore:
    def set_document_owner(self, document_id, owner_id):
        return None

    def delete_document(self, document_id, owner_id=None):
        return None


@pytest.fixture
def auth_service(tmp_path, monkeypatch):
    from app.services.auth_service import AuthService

    service = AuthService(tmp_path / "auth.sqlite3", FakeVectorStore())
    monkeypatch.setattr(app.state, "auth_service", service)
    return service


@pytest.fixture
def auth_headers(auth_service):
    registration = client.post(
        "/auth/register",
        json={
            "full_name": "Test User",
            "email": "test@example.com",
            "password": "StrongPass1!",
            "confirm_password": "StrongPass1!",
        },
    )
    assert registration.status_code == 201
    return {"Authorization": f"Bearer {registration.json()['token']}"}


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_protected_chat_rejects_missing_authentication():
    response = client.post("/chat/ask", json={"question": "What is an API?"})
    assert response.status_code == 401


def test_logout_revokes_the_api_session(auth_headers):
    response = client.post("/auth/logout", headers=auth_headers)
    assert response.status_code == 200

    current_user = client.get("/auth/me", headers=auth_headers)
    assert current_user.status_code == 401


def test_empty_question_validation(auth_headers):
    response = client.post(
        "/chat/ask",
        json={"question": "   "},
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_chat_uses_general_knowledge_when_no_context(monkeypatch, auth_headers):
    from app.api import routes_chat

    monkeypatch.setattr(routes_chat, "retrieve_chunks", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        routes_chat,
        "generate_answer",
        lambda system_prompt, prompt: "An API lets software systems communicate.",
    )

    response = client.post(
        "/chat/ask",
        json={"question": "What is an API?"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"].startswith(
        "**General answer (not found in your documents):**"
    )
    assert body["sources"] == []
    assert body["retrieval_count"] == 0


def test_demo_can_upload_and_delete_its_own_documents(auth_service):
    demo = auth_service.create_demo_session()
    headers = {"Authorization": f"Bearer {demo['token']}"}
    response = client.post(
        "/documents/upload",
        files={"file": ("notes.txt", b"sample document", "text/plain")},
        headers=headers,
    )

    assert response.status_code == 200
    document_id = response.json()["document_id"]
    listed = client.get("/documents", headers=headers)
    assert listed.status_code == 200
    assert any(
        document["document_id"] == document_id
        for document in listed.json()["documents"]
    )

    deleted = client.delete(f"/documents/{document_id}", headers=headers)
    assert deleted.status_code == 200
