"""Collects every API router under the /api prefix."""

from fastapi import APIRouter

from app.api import admin_ai, admin_content, admin_ops, admin_overview, admin_users, auth, system

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(admin_overview.router)
api_router.include_router(admin_users.router)
api_router.include_router(admin_ai.router)
api_router.include_router(admin_content.router)
api_router.include_router(admin_ops.router)
