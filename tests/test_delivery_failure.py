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
            "package": ("demo.txt", b"EdgeRelay failure test", "text/plain")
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


def test_successful_delivery_failure_report(client):
    job, release, node = create_test_job(client)

    response = client.patch(
        f"/delivery-jobs/{job['id']}/fail",
        data={"error_message": "Package download failed"},
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Delivery marked as failed"
    assert response.json()["job"]["status"] == "failed"
    assert response.json()["job"]["retry_count"] == 1
    assert response.json()["job"]["error_message"] == "Package download failed"


def test_failure_report_from_wrong_edge_node(client):
    job, release, assigned_node = create_test_job(client)
    other_node = create_test_node(client, name="edge-node-02")

    response = client.patch(
        f"/delivery-jobs/{job['id']}/fail",
        data={"error_message": "Package download failed"},
        headers={"Authorization": f"Bearer {other_node['node_token']}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Node credentials do not match the delivery job"


def test_already_failed_job_cannot_fail_again(client):
    job, release, node = create_test_job(client)
    headers = {"Authorization": f"Bearer {node['node_token']}"}

    first_response = client.patch(
        f"/delivery-jobs/{job['id']}/fail",
        data={"error_message": "First failure"},
        headers=headers,
    )

    assert first_response.status_code == 200

    second_response = client.patch(
        f"/delivery-jobs/{job['id']}/fail",
        data={"error_message": "Second failure"},
        headers=headers,
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"] == "Delivery job is not queued"


def test_failure_report_for_nonexistent_job(client):
    node = create_test_node(client)

    response = client.patch(
        "/delivery-jobs/99999/fail",
        data={"error_message": "Package download failed"},
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Delivery job not found"

def test_failure_report_rejects_empty_error_message(client):
    job, release, node = create_test_job(client)

    response = client.patch(
        f"/delivery-jobs/{job['id']}/fail",
        data={"error_message": ""},
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 422


def test_failure_report_rejects_error_message_over_1000_characters(client):
    job, release, node = create_test_job(client)

    response = client.patch(
        f"/delivery-jobs/{job['id']}/fail",
        data={"error_message": "A" * 1001},
        headers={"Authorization": f"Bearer {node['node_token']}"},
    )

    assert response.status_code == 422
