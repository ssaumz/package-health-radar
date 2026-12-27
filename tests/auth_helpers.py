import os

from fastapi.testclient import TestClient

from app import auth, main, quota

PASSWORD = "test-owner-password"
ORIGIN = "http://127.0.0.1:8000"


def anonymous_client(monkeypatch, password: str = PASSWORD, **kwargs) -> TestClient:
    monkeypatch.setenv("OWNER_PASSWORD", password)
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    monkeypatch.delenv("VISITOR_SECRET", raising=False)
    if not os.getenv("GROQ_API_KEY"):
        monkeypatch.setenv("GROQ_API_KEY", "test-key")  # investigations require a configured provider
    auth.reset_state()
    quota.reset_lookups()
    return TestClient(main.app, base_url=ORIGIN, **kwargs)


def sign_in(client: TestClient) -> TestClient:
    reply = client.post("/api/auth/login", json={"password": PASSWORD}, headers={"Origin": ORIGIN})
    assert reply.status_code == 200, reply.text
    client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": reply.json()["csrf_token"]})
    return client


def owner_client(monkeypatch) -> TestClient:
    return sign_in(anonymous_client(monkeypatch))
