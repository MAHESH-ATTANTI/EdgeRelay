import hashlib
import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests


@pytest.fixture
def agent(tmp_path, monkeypatch):
    agent_path = (
        Path(__file__).resolve().parents[1]
        / "edge-node-01"
        / "agent.py"
    )

    spec = importlib.util.spec_from_file_location(
        "edge_node_agent", agent_path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    monkeypatch.setattr(module, "SERVER_URL", "http://127.0.0.1:8000")
    monkeypatch.setattr(module, "NODE_ID", "1")
    monkeypatch.setattr(module, "NODE_TOKEN", "t" * 64)
    monkeypatch.setattr(module, "PACKAGE_DIR", tmp_path)

    return module


def test_validate_config_returns_bearer_token(agent):
    headers = agent.validate_config()

    assert headers == {"Authorization": "Bearer " + "t" * 64}


@pytest.mark.parametrize("node_id", [None, "", "0", "-1", "abc"])
def test_validate_config_rejects_invalid_node_id(agent, monkeypatch, node_id):
    monkeypatch.setattr(agent, "NODE_ID", node_id)

    with pytest.raises(ValueError, match="positive integer"):
        agent.validate_config()


@pytest.mark.parametrize("token", [None, "", "short"])
def test_validate_config_rejects_invalid_token(agent, monkeypatch, token):
    monkeypatch.setattr(agent, "NODE_TOKEN", token)

    with pytest.raises(ValueError, match="missing or invalid"):
        agent.validate_config()


def test_validate_config_requires_https_for_remote_server(agent, monkeypatch):
    monkeypatch.setattr(agent, "SERVER_URL", "http://example.com")

    with pytest.raises(ValueError, match="HTTPS is required"):
        agent.validate_config()


def test_fetch_pending_jobs_uses_bearer_auth(agent, monkeypatch):
    response = Mock()
    response.json.return_value = [{"job_id": 10}]

    get_mock = Mock(return_value=response)
    monkeypatch.setattr(agent.requests, "get", get_mock)

    result = agent.fetch_pending_jobs()

    assert result == [{"job_id": 10}]
    get_mock.assert_called_once_with(
        "http://127.0.0.1:8000/nodes/1/pending-jobs",
        headers={"Authorization": "Bearer " + "t" * 64},
        timeout=10,
    )
    response.raise_for_status.assert_called_once()


def test_send_heartbeat_uses_bearer_auth(agent, monkeypatch):
    response = Mock()
    response.json.return_value = {"status": "online"}

    post_mock = Mock(return_value=response)
    monkeypatch.setattr(agent.requests, "post", post_mock)

    result = agent.send_heartbeat()

    assert result == {"status": "online"}
    post_mock.assert_called_once_with(
        "http://127.0.0.1:8000/nodes/1/heartbeat",
        headers={"Authorization": "Bearer " + "t" * 64},
        timeout=10,
    )


def test_download_package_uses_auth_and_saves_file(agent, monkeypatch):
    content = b"EdgeRelay agent test package"
    expected_hash = hashlib.sha256(content).hexdigest()

    response = Mock()
    response.content = content

    get_mock = Mock(return_value=response)
    monkeypatch.setattr(agent.requests, "get", get_mock)

    job = {
        "job_id": 12,
        "filename": "demo.txt",
        "sha256": expected_hash,
    }

    package_path = agent.download_package(job)

    assert package_path.read_bytes() == content
    assert package_path.name == "12-demo.txt"
    get_mock.assert_called_once_with(
        "http://127.0.0.1:8000/delivery-jobs/12/download",
        headers={"Authorization": "Bearer " + "t" * 64},
        timeout=30,
    )


def test_report_failure_uses_auth(agent, monkeypatch):
    response = Mock()
    response.json.return_value = {"status": "failed"}

    patch_mock = Mock(return_value=response)
    monkeypatch.setattr(agent.requests, "patch", patch_mock)

    agent.report_failure(12, "Download failed")

    patch_mock.assert_called_once_with(
        "http://127.0.0.1:8000/delivery-jobs/12/fail",
        headers={"Authorization": "Bearer " + "t" * 64},
        data={"error_message": "Download failed"},
        timeout=10,
    )


def test_process_job_reports_successful_completion(agent, monkeypatch):
    content = b"Verified package"
    package_path = agent.PACKAGE_DIR / "verified.txt"
    package_path.write_bytes(content)

    expected_hash = hashlib.sha256(content).hexdigest()

    monkeypatch.setattr(
        agent, "download_package", lambda job: package_path
    )

    response = Mock()
    response.json.return_value = {"status": "completed"}

    patch_mock = Mock(return_value=response)
    monkeypatch.setattr(agent.requests, "patch", patch_mock)

    job = {"job_id": 20, "sha256": expected_hash}

    agent.process_job(job)

    patch_mock.assert_called_once_with(
        "http://127.0.0.1:8000/delivery-jobs/20/complete",
        headers={"Authorization": "Bearer " + "t" * 64},
        data={"verified_sha256": expected_hash},
        timeout=10,
    )


def test_process_job_reports_download_failure(agent, monkeypatch):
    report_mock = Mock()

    monkeypatch.setattr(
        agent,
        "download_package",
        Mock(side_effect=requests.ConnectionError("Server unavailable")),
    )
    monkeypatch.setattr(agent, "report_failure", report_mock)

    agent.process_job({"job_id": 21, "sha256": "unused"})

    report_mock.assert_called_once()
    assert report_mock.call_args.args[0] == 21
    assert "Package download failed" in report_mock.call_args.args[1]


def test_process_job_reports_checksum_mismatch(agent, monkeypatch):
    package_path = agent.PACKAGE_DIR / "wrong.txt"
    package_path.write_bytes(b"Incorrect package")

    report_mock = Mock()
    monkeypatch.setattr(
        agent, "download_package", lambda job: package_path
    )
    monkeypatch.setattr(agent, "report_failure", report_mock)

    agent.process_job({
        "job_id": 22,
        "sha256": "0" * 64,
    })

    assert not package_path.exists()
    report_mock.assert_called_once_with(
        22, "SHA-256 checksum mismatch"
    )


def test_completion_retry_reuses_cached_package(agent, monkeypatch):
    content = b"Retry completion package"
    expected_hash = hashlib.sha256(content).hexdigest()

    download_response = Mock()
    download_response.content = content

    get_mock = Mock(return_value=download_response)
    monkeypatch.setattr(agent.requests, "get", get_mock)

    success_response = Mock()
    success_response.json.return_value = {"status": "completed"}

    patch_mock = Mock(
        side_effect=[
            requests.ConnectionError("Temporary connection failure"),
            success_response,
        ]
    )
    monkeypatch.setattr(agent.requests, "patch", patch_mock)

    job = {
        "job_id": 30,
        "filename": "retry.txt",
        "sha256": expected_hash,
    }

    # First attempt: download succeeds, completion reporting fails.
    with pytest.raises(requests.ConnectionError):
        agent.process_job(job)

    cached_file = agent.PACKAGE_DIR / "30-retry.txt"
    assert cached_file.exists()
    assert cached_file.read_bytes() == content

    # Second attempt: cached package is reused; completion succeeds.
    agent.process_job(job)

    get_mock.assert_called_once()
    assert patch_mock.call_count == 2
    assert cached_file.exists()




@pytest.mark.parametrize(
    "server_url",
    [
        "https://user:password@example.com",
        "https://example.com?token=secret",
        "https://example.com/#fragment",
        "https://example.com:99999",
        "ftp://example.com",
        "not-a-valid-url",
        "https:///missing-host",
        "https://example.com:invalid",
        "https://example.com/path with spaces",
    ],
)
def test_validate_config_rejects_unsafe_server_urls(
    agent, monkeypatch, server_url
):
    monkeypatch.setattr(agent, "SERVER_URL", server_url)

    with pytest.raises(ValueError, match="EDGERELAY_SERVER_URL is invalid"):
        agent.validate_config()


def test_validate_config_accepts_remote_https_server(agent, monkeypatch):
    monkeypatch.setattr(agent, "SERVER_URL", "https://edgerelay.example.com:8443")

    headers = agent.validate_config()

    assert headers == {"Authorization": "Bearer " + "t" * 64}
