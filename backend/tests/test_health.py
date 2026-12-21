import httpx
import pytest

from app.api import system
from app.main import app


async def _ok() -> bool:
    return True


async def _fail() -> bool:
    raise ConnectionError("postgresql://user:secret@db/x refused")


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_health_ok_when_all_components_up(client, monkeypatch):
    monkeypatch.setattr(system, "check_database", _ok)
    monkeypatch.setattr(system, "check_redis", _ok)
    response = await client.get("/api/system/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert set(body["components"]) == {"api", "database", "redis"}


async def test_health_degraded_returns_503_without_leaking_details(client, monkeypatch):
    monkeypatch.setattr(system, "check_database", _fail)
    monkeypatch.setattr(system, "check_redis", _ok)
    response = await client.get("/api/system/health")
    assert response.status_code == 503
    assert response.json()["components"]["database"]["status"] == "error"
    assert "secret" not in response.text


@pytest.mark.integration
async def test_health_against_real_services(client, migrated_engine):
    # migrated_engine ensures PostgreSQL is reachable (skips otherwise).
    response = await client.get("/api/system/health")
    assert response.status_code == 200, response.text
    assert response.json()["components"]["redis"]["status"] == "ok"
