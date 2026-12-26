"""Secure CLI bootstrap script to create the initial ADMIN user.

Usage (from ``backend/``):
    python -m app.services.bootstrap_admin

Reads credentials from environment variables (``ADMIN_BOOTSTRAP_EMAIL``,
``ADMIN_BOOTSTRAP_PASSWORD``, ``ADMIN_BOOTSTRAP_FULL_NAME``) or prompts
interactively. Never contains hardcoded default passwords.
"""

from __future__ import annotations

import getpass
import sys

from app.core.config import get_settings
from app.core.database import MongoDBManager
from app.core.exceptions import ConflictError
from app.models.enums import UserRole
from app.services.db_init import ensure_auth_indexes, initialize_database
from app.services.user_service import create_user_document


def bootstrap_admin() -> int:
    """Create the initial ADMIN account from env vars or interactive input."""
    settings = get_settings()
    if not settings.mongodb_configured:
        print("ERROR: MONGODB_URI is not configured in backend/.env.", file=sys.stderr)
        return 1

    email = settings.admin_bootstrap_email.strip()
    if not email:
        email = input("Admin email: ").strip()

    password = settings.admin_bootstrap_password.get_secret_value().strip()
    if not password:
        password = getpass.getpass("Admin password (min 8 chars): ").strip()

    full_name = settings.admin_bootstrap_full_name.strip() or "System Administrator"

    if not email or "@" not in email:
        print("ERROR: A valid admin email address is required.", file=sys.stderr)
        return 1
    if len(password) < 8:
        print("ERROR: Admin password must be at least 8 characters.", file=sys.stderr)
        return 1

    manager = MongoDBManager(settings)
    try:
        health = manager.verify_connection()
        if health.status != "connected":
            print(f"ERROR: Could not connect to MongoDB: {health.error}", file=sys.stderr)
            return 1

        db = manager.get_database()
        initialize_database(db)
        ensure_auth_indexes(db)
        doc = create_user_document(
            db,
            email=email,
            full_name=full_name,
            password=password,
            role=UserRole.ADMIN,
        )
        print(f"SUCCESS: Created ADMIN account id={doc['_id']} email={doc['email']}")
        return 0
    except ConflictError:
        print("INFO: An account with this email already exists. No changes made.")
        return 0
    finally:
        manager.close()


if __name__ == "__main__":
    raise SystemExit(bootstrap_admin())
