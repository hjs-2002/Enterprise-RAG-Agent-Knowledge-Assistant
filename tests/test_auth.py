from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import init_db
from app.main import app


def test_register_login_token_and_protected_route():
    init_db()
    client = TestClient(app)
    username = f"user_{uuid4().hex[:10]}"
    password = "strong-password"

    register = client.post("/auth/register", json={"username": username, "password": password})
    assert register.status_code == 200
    assert register.json()["username"] == username

    login = client.post("/auth/login", json={"username": username, "password": password})
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert token

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == username

    protected = client.get("/memories")
    assert protected.status_code == 401
