import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "STORAGE_DIR", tmp_path / "releases")

    with TestClient(main.app) as test_client:
        yield test_client


NODE_ENDPOINTS = [
    ("POST", "/nodes/1/heartbeat", None),
    ("GET", "/nodes/1/pending-jobs", None),
    ("GET", "/delivery-jobs/1/download", None),
    ("PATCH", "/delivery-jobs/1/complete",
     {"verified_sha256": "a" * 64}),
    ("PATCH", "/delivery-jobs/1/fail",
     {"error_message": "Test failure"}),
]


@pytest.mark.parametrize("method,path,data", NODE_ENDPOINTS)
@pytest.mark.parametrize(
    "authorization",
    [None, "Bearer invalid-node-token"],
    ids=["missing-token", "invalid-token"],
)
def test_node_routes_reject_missing_or_invalid_tokens(
    client, method, path, data, authorization
):
    headers = {}
    if authorization is not None:
        headers["Authorization"] = authorization

    response = client.request(
        method,
        path,
        data=data,
        headers=headers,
    )

    assert response.status_code == 401
