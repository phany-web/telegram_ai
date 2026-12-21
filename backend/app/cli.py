"""Small management commands.

python -m app.cli generate-key      # print a new ENCRYPTION_KEY (Fernet)
python -m app.cli generate-secret   # print a random secret (JWT / webhook token)
python -m app.cli check             # test database and Redis connections

AI provider and model commands: see app/cli_ai.py (python -m app.cli providers --help).
"""

from __future__ import annotations

import argparse
import asyncio
import secrets
import sys

from app.core.security import generate_encryption_key, hash_password


async def _create_admin(email: str | None, password: str | None, name: str) -> int:
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.database.session import SessionLocal, engine
    from app.models import AdminUser
    from app.models.enums import AdminRole, AdminStatus

    settings = get_settings()
    resolved_email = (email or settings.initial_admin_email or "").strip().lower()
    resolved_password = password or (
        settings.initial_admin_password.get_secret_value() if settings.initial_admin_password else ""
    )
    if not resolved_email or not resolved_password:
        print("Provide --email and --password (or set INITIAL_ADMIN_EMAIL / INITIAL_ADMIN_PASSWORD in .env)")
        return 1
    try:
        pw_hash = hash_password(resolved_password)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    async with SessionLocal() as db:
        existing = await db.scalar(select(AdminUser).where(AdminUser.email == resolved_email))
        if existing is not None:
            print(f"Admin {resolved_email} already exists (id={existing.id}, role={existing.role.value})")
            await engine.dispose()
            return 0
        admin = AdminUser(
            name=name.strip() or "Super Admin",
            email=resolved_email,
            password_hash=pw_hash,
            role=AdminRole.SUPER_ADMIN,
            status=AdminStatus.ACTIVE,
        )
        db.add(admin)
        await db.commit()
        print(f"Created super_admin {admin.email} (id={admin.id})")
    await engine.dispose()
    return 0


async def _check() -> int:
    from app.database.redis import check_redis, close_redis
    from app.database.session import check_database, engine

    ok = True
    for name, check in (("PostgreSQL", check_database), ("Redis", check_redis)):
        try:
            await check()
            print(f"[ok]    {name}")
        except Exception as exc:  # noqa: BLE001
            ok = False
            print(f"[error] {name}: {type(exc).__name__}")
    await close_redis()
    await engine.dispose()
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("generate-key", help="Generate a Fernet ENCRYPTION_KEY")
    sub.add_parser("generate-secret", help="Generate a random URL-safe secret")
    sub.add_parser("check", help="Check database and Redis connectivity")
    ca = sub.add_parser("create-admin", help="Create the initial super_admin account")
    ca.add_argument("--email", default=None)
    ca.add_argument("--password", default=None)
    ca.add_argument("--name", default="Super Admin")
    from app import cli_academic, cli_ai

    cli_ai.add_parsers(sub)
    cli_academic.add_parsers(sub)
    args = parser.parse_args(argv)
    if args.command in {"providers", "models", "ai"}:
        return asyncio.run(cli_ai.run(args))
    if args.command == "academic":
        return asyncio.run(cli_academic.run(args))

    if args.command == "generate-key":
        print(generate_encryption_key())
        return 0
    if args.command == "generate-secret":
        print(secrets.token_urlsafe(48))
        return 0
    if args.command == "check":
        return asyncio.run(_check())
    if args.command == "create-admin":
        return asyncio.run(_create_admin(args.email, args.password, args.name))
    return 1


if __name__ == "__main__":
    sys.exit(main())
