"""Integration tests for Admin REST API: JWT auth, RBAC, CRUD, audit logging, and secret safety."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select

from app.api.deps import get_db
from app.core.security import hash_password
from app.main import create_app
from app.models import AdminUser, AuditLog, User
from app.models.enums import AdminRole, AdminStatus, ProviderType, UserStatus
from app.repositories.conversations import ConversationRepository
from app.repositories.users import TelegramProfile, UserRepository

pytestmark = pytest.mark.integration


@pytest.fixture
async def api_client(db):
    app = create_app()

    async def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def _make_admin(db, email: str, role: AdminRole, status: AdminStatus = AdminStatus.ACTIVE) -> AdminUser:
    admin = AdminUser(
        name=role.value.title(),
        email=email.lower(),
        password_hash=hash_password("SuperSecurePass123!"),
        role=role,
        status=status,
    )
    db.add(admin)
    await db.flush()
    return admin


async def _login(
    client: httpx.AsyncClient, email: str, password: str = "SuperSecurePass123!"
) -> dict[str, str]:
    resp = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# --- Auth ---------------------------------------------------------------------


async def test_auth_login_and_me(api_client, db):
    await _make_admin(db, "super@example.com", AdminRole.SUPER_ADMIN)
    await _make_admin(db, "disabled@example.com", AdminRole.ADMIN, status=AdminStatus.DISABLED)

    # Unauthenticated request rejected.
    assert (await api_client.get("/api/auth/me")).status_code == 401
    assert (await api_client.get("/api/admin/overview")).status_code == 401

    # Wrong password rejected.
    bad = await api_client.post("/api/auth/login", json={"email": "super@example.com", "password": "wrong"})
    assert bad.status_code == 401

    # Disabled admin rejected.
    dis = await api_client.post(
        "/api/auth/login", json={"email": "disabled@example.com", "password": "SuperSecurePass123!"}
    )
    assert dis.status_code == 403

    # Valid login + /me.
    headers = await _login(api_client, "SUPER@example.com")
    me = await api_client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "super@example.com"
    assert "password_hash" not in me.json()


# --- RBAC & Secret Safety -----------------------------------------------------


async def test_rbac_enforcement_across_roles(api_client, db):
    await _make_admin(db, "support@example.com", AdminRole.SUPPORT)
    await _make_admin(db, "admin@example.com", AdminRole.ADMIN)
    super_admin = await _make_admin(db, "boss@example.com", AdminRole.SUPER_ADMIN)

    sup_h = await _login(api_client, "support@example.com")
    adm_h = await _login(api_client, "admin@example.com")
    supa_h = await _login(api_client, "boss@example.com")

    # Support can read overview/analytics/users, but cannot create providers, settings, or admins.
    assert (await api_client.get("/api/admin/overview", headers=sup_h)).status_code == 200
    assert (await api_client.get("/api/admin/analytics", headers=sup_h)).status_code == 200
    assert (
        await api_client.post(
            "/api/admin/providers",
            headers=sup_h,
            json={"name": "P1", "provider_type": "gemini", "api_key": "sk-secret-key-123456"},
        )
    ).status_code == 403
    assert (
        await api_client.put("/api/admin/settings/rate_limit", headers=sup_h, json={"setting_value": 10})
    ).status_code == 403
    assert (await api_client.get("/api/admin/admins", headers=sup_h)).status_code == 403

    # Admin can create providers/models/settings/announcements, but cannot access /admins.
    secret_key = "sk-live-very-secret-9876"
    prov_resp = await api_client.post(
        "/api/admin/providers",
        headers=adm_h,
        json={"name": "OpenAI Prod", "provider_type": ProviderType.OPENAI.value, "api_key": secret_key},
    )
    assert prov_resp.status_code == 201
    prov_data = prov_resp.json()
    assert secret_key not in prov_resp.text
    assert prov_data["api_key_hint"].endswith("9876")
    assert (await api_client.get("/api/admin/admins", headers=adm_h)).status_code == 403

    # Super admin can list/create admins, but cannot disable themselves.
    assert (await api_client.get("/api/admin/admins", headers=supa_h)).status_code == 200
    self_disable = await api_client.patch(
        f"/api/admin/admins/{super_admin.id}",
        headers=supa_h,
        json={"status": AdminStatus.DISABLED.value},
    )
    assert self_disable.status_code == 400


# --- Users, Content, Announcements, Settings, Audit Logs ----------------------


async def test_admin_crud_and_audit_trail(api_client, db):
    await _make_admin(db, "admin2@example.com", AdminRole.ADMIN)
    headers = await _login(api_client, "admin2@example.com")

    # Create a Telegram user + conversation to inspect & manage.
    tg_user, _ = await UserRepository(db).upsert_from_telegram(
        TelegramProfile(
            telegram_id=99001, username="sokha", first_name="Sokha", last_name=None, language="km"
        )
    )
    conv = await ConversationRepository(db).create(tg_user.id, title="Test topic")
    await db.flush()

    # Search and ban user.
    users_resp = await api_client.get("/api/admin/users?q=sokha", headers=headers)
    assert users_resp.status_code == 200 and users_resp.json()["total"] == 1

    ban_resp = await api_client.patch(
        f"/api/admin/users/{tg_user.id}/status",
        headers=headers,
        json={"status": UserStatus.BANNED.value, "ban_reason": "Spam"},
    )
    assert ban_resp.status_code == 200
    assert (await db.get(User, tg_user.id)).status == UserStatus.BANNED

    # Conversations list + delete.
    convs = await api_client.get("/api/admin/conversations", headers=headers)
    assert convs.status_code == 200 and convs.json()["total"] == 1
    assert (
        await api_client.delete(f"/api/admin/conversations/{conv.id}", headers=headers)
    ).status_code == 204

    # Announcements create + cancel + delete.
    ann = await api_client.post(
        "/api/admin/announcements",
        headers=headers,
        json={"title": "Maintenance", "content": "Bot restarts at 2am"},
    )
    assert ann.status_code == 201
    ann_id = ann.json()["id"]
    assert (
        await api_client.post(f"/api/admin/announcements/{ann_id}/cancel", headers=headers)
    ).status_code == 200
    assert (await api_client.delete(f"/api/admin/announcements/{ann_id}", headers=headers)).status_code == 204

    # System settings upsert + list.
    set_resp = await api_client.put(
        "/api/admin/settings/user_rpm",
        headers=headers,
        json={"setting_value": 20, "description": "Requests per minute per user"},
    )
    assert set_resp.status_code == 200 and set_resp.json()["setting_value"] == 20
    assert len((await api_client.get("/api/admin/settings", headers=headers)).json()) == 1

    # Images & documents list endpoints.
    assert (await api_client.get("/api/admin/images", headers=headers)).status_code == 200
    assert (await api_client.get("/api/admin/documents", headers=headers)).status_code == 200

    # Audit logs recorded every mutation.
    audit_resp = await api_client.get("/api/admin/audit-logs", headers=headers)
    assert audit_resp.status_code == 200
    actions = {item["action"] for item in audit_resp.json()["items"]}
    assert {
        "admin.login",
        "user.banned",
        "conversation.delete",
        "announcement.create",
        "setting.upsert",
    } <= actions
    assert await db.scalar(select(AuditLog).limit(1)) is not None
