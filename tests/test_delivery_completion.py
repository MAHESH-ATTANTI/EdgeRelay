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
            "package": ("demo.txt", b"EdgeRelay completion test", "text/plain")
        },
    )
    assert response.status_code == 201
    return response.json()


def create_test_node(client, name="edge-node-01"):
    response = client.post(
        "/nodes",
        data={"name": name},
    )
    assert response.status_code == 201
    return response.json()


def create_test_job(client):
    release = create_test_release(client)
    node = create_test_node(client)

    response = client.post(
        "/delivery-jobs",
        data={
            "release_id": release["id"],
            "edge_node_id": node["id"],
        },
    )
    assert response.status_code == 201

    return response.json(), release, node


def test_successful_delivery_completion(client):
    job, release, node = create_test_job(client)

    response = client.patch(
        f"/delivery-jobs/{job['id']}/complete",
        data={"verified_sha256": release["sha256"]},
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Delivery completed successfully"
    assert response.json()["job"]["status"] == "completed"
    assert response.json()["job"]["error_message"] is None


def test_delivery_completion_with_invalid_sha256(client):
    job, release, node = create_test_job(client)

    response = client.patch(
        f"/delivery-jobs/{job['id']}/complete",
        data={"verified_sha256": "invalid_checksum"},
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "SHA-256 verification failed"


def test_completion_from_wrong_edge_node(client):
    job, release, assigned_node = create_test_job(client)
    other_node = create_test_node(client, name="edge-node-02")

    response = client.patch(
        f"/delivery-jobs/{job['id']}/complete",
        data={"verified_sha256": release["sha256"]},
        headers={"Authorization": f"Bearer {other_node['node_token']}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Node credentials do not match the delivery job"


def test_already_completed_job_cannot_be_completed_again(client):
    job, release, node = create_test_job(client)
    headers = {"Authorization": f"Bearer {node['node_token']}"}

    first_response = client.patch(
        f"/delivery-jobs/{job['id']}/complete",
        data={"verified_sha256": release["sha256"]},
        headers=headers,
    )

    assert first_response.status_code == 200

    second_response = client.patch(
        f"/delivery-jobs/{job['id']}/complete",
        data={"verified_sha256": release["sha256"]},
        headers=headers,
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"] == "Delivery job is not queued"
