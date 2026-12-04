import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.security import require_admin


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("EDGERELAY_ADMIN_TOKEN", "a" * 64)

    test_app = FastAPI()

    @test_app.get("/admin-check")
    def admin_check(admin=Depends(require_admin)):
        return {"authenticated": True, "role": admin}

    return TestClient(test_app)


def test_missing_admin_token_rejected(client):
    response = client.get("/admin-check")

    assert response.status_code == 401


def test_invalid_admin_token_rejected(client):
    response = client.get(
        "/admin-check",
        headers={"Authorization": "Bearer wrong-token"},
    )

    assert response.status_code == 401


def test_valid_admin_token_accepted(client):
    response = client.get(
        "/admin-check",
        headers={"Authorization": f"Bearer {'a' * 64}"},
    )

    assert response.status_code == 200
    assert response.json()["authenticated"] is True
    assert response.json()["role"] == "admin"


def test_short_server_admin_token_rejected(client, monkeypatch):
    monkeypatch.setenv("EDGERELAY_ADMIN_TOKEN", "short-token")

    response = client.get(
        "/admin-check",
        headers={"Authorization": "Bearer short-token"},
    )

    assert response.status_code == 503


@pytest.fixture
def edge_client(tmp_path, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "DB_PATH", tmp_path / "edge-test.db")
    monkeypatch.setattr(main, "STORAGE_DIR", tmp_path / "releases")
    monkeypatch.setenv("EDGERELAY_ADMIN_TOKEN", "a" * 64)

    with TestClient(main.app) as test_client:
        yield test_client


def test_actual_admin_route_rejects_missing_token(edge_client):
    response = edge_client.get("/releases")
    assert response.status_code == 401


def test_actual_admin_route_rejects_invalid_token(edge_client):
    response = edge_client.get(
        "/releases",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert response.status_code == 401


def test_actual_admin_route_accepts_valid_token(edge_client):
    response = edge_client.get(
        "/releases",
        headers={"Authorization": f"Bearer {'a' * 64}"},
    )
    assert response.status_code == 200
    assert response.json() == {"count": 0, "releases": []}


def test_node_token_rotation_requires_admin(edge_client):
    admin_headers = {
        "Authorization": f"Bearer {'a' * 64}"
    }

    registration = edge_client.post(
        "/nodes",
        data={"name": "rotation-security-test"},
        headers=admin_headers,
    )
    assert registration.status_code == 201

    node = registration.json()

    # Missing admin token must be rejected.
    missing = edge_client.post(
        f"/nodes/{node['id']}/rotate-token"
    )
    assert missing.status_code == 401

    # Invalid admin token must be rejected.
    invalid = edge_client.post(
        f"/nodes/{node['id']}/rotate-token",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert invalid.status_code == 401

    # Valid admin token must be accepted.
    valid = edge_client.post(
        f"/nodes/{node['id']}/rotate-token",
        headers=admin_headers,
    )
    assert valid.status_code == 200
    assert valid.json()["node_token"] != node["node_token"]
