import pytest
from app import app

@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

def test_index(client):
    """Test the root endpoint returns expected JSON and correct version"""
    rv = client.get("/")
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert json_data["service"] == "checkout-api"
    assert json_data["version"] == "v2.4"
    assert json_data["message"] == "Release Readiness Demo"

def test_health_degraded_without_dependencies(client, monkeypatch):
    """Without DATABASE_URL/REDIS_URL, /health must report degraded (503), not a false-healthy 200."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    rv = client.get("/health")
    assert rv.status_code == 503
    json_data = rv.get_json()
    assert json_data["status"] == "degraded"
    assert json_data["checks"]["database"] == "warning_fallback_sqlite"
    assert json_data["checks"]["redis"] == "warning_fallback_local"

def test_health_healthy_with_dependencies(client, monkeypatch):
    """With DATABASE_URL/REDIS_URL set, /health must report healthy (200) and connected checks."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db:5432/checkout")
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/0")
    rv = client.get("/health")
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert json_data["status"] == "healthy"
    assert json_data["checks"]["database"] == "connected"
    assert json_data["checks"]["redis"] == "connected"
