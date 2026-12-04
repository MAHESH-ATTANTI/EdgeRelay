import pytest


@pytest.fixture(autouse=True)
def configure_test_admin_token(monkeypatch):
    monkeypatch.setenv("EDGERELAY_ADMIN_TOKEN", "a" * 64)
