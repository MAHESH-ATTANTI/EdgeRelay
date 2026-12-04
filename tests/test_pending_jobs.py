import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "STORAGE_DIR", tmp_path / "releases")

    with TestClient(main.app, headers={"Authorization": "Bearer " + "a" * 64}) as test_client:
        yield test_client


def create_test_release(client):
    response = client.post(
        "/releases",
        data={"name": "demo-app", "version": "1.0.0"},
        files={
            "package": ("demo.txt", b"EdgeRelay pending job package", "text/plain")
        },
    )
    assert response.status_code == 201
    return response.json()


def create_test_node(client):
    response = client.post(
        "/nodes",
        data={"name": "edge-node-01"},
    )
    assert response.status_code == 201
    return response.json()


def test_online_node_fetches_pending_jobs(client):
    release = create_test_release(client)
    node = create_test_node(client)
    node_id = node["id"]

    client.post(
        "/delivery-jobs",
        data={
            "release_id": release["id"],
            "edge_node_id": node_id,
        },
    )

    client.patch(
        f"/nodes/{node_id}/status",
        data={"status": "online"},
    )

    response = client.get(
        f"/nodes/{node_id}/pending-jobs",
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["release_name"] == "demo-app"
    assert response.json()[0]["release_version"] == "1.0.0"
    assert response.json()[0]["job_status"] == "queued"
    assert response.json()[0]["sha256"] == release["sha256"]


def test_offline_node_cannot_fetch_pending_jobs(client):
    node = create_test_node(client)
    node_id = node["id"]

    response = client.get(
        f"/nodes/{node_id}/pending-jobs",
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Edge node is offline"


def test_node_cannot_fetch_another_nodes_pending_jobs(client):
    node = create_test_node(client)

    response = client.get(
        "/nodes/99999/pending-jobs",
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Node credentials do not match the requested node"


def test_online_node_with_no_pending_jobs(client):
    node = create_test_node(client)
    node_id = node["id"]

    client.patch(
        f"/nodes/{node_id}/status",
        data={"status": "online"},
    )

    response = client.get(
        f"/nodes/{node_id}/pending-jobs",
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_completed_job_is_not_returned_as_pending(client):
    release = create_test_release(client)
    node = create_test_node(client)
    node_id = node["id"]

    job_response = client.post(
        "/delivery-jobs",
        data={
            "release_id": release["id"],
            "edge_node_id": node_id,
        },
    )
    assert job_response.status_code == 201

    client.patch(
        f"/nodes/{node_id}/status",
        data={"status": "online"},
    )

    headers = {"Authorization": f"Bearer {node['node_token']}"}

    completion_response = client.patch(
        f"/delivery-jobs/{job_response.json()['id']}/complete",
        data={"verified_sha256": release["sha256"]},
        headers=headers,
    )
    assert completion_response.status_code == 200

    pending_response = client.get(
        f"/nodes/{node_id}/pending-jobs",
        headers=headers,
    )

    assert pending_response.status_code == 200
    assert pending_response.json() == []
