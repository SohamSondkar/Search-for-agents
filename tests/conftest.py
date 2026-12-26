"""Test configuration and fixtures."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    """Test client fixture."""
    return TestClient(app)


@pytest.fixture
def env_vars(monkeypatch):
    """Environment variables fixture."""
    monkeypatch.setenv("ENVIRONMENT", "test")
    yield