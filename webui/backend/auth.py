"""Authentication helpers: verify Dify account passwords and manage sessions."""
import base64
import hashlib
import hmac
import logging
from datetime import datetime, timedelta, timezone

import asyncpg
from fastapi import HTTPException, Request, status

from config import (
    DIFY_DB_HOST,
    DIFY_DB_NAME,
    DIFY_DB_PASSWORD,
    DIFY_DB_PORT,
    DIFY_DB_USER,
)

logger = logging.getLogger("hermes.auth")


# Dify stores: base64(hexlify(pbkdf2_hmac('sha256', password, salt, 10000)))
_PBKDF2_ITERATIONS = 10000
_PBKDF2_HASH_NAME = "sha256"


def _dify_password_hash(password: str, salt_b64: str) -> str:
    """Reproduce Dify's password hash for comparison."""
    salt = base64.b64decode(salt_b64)
    dk = hashlib.pbkdf2_hmac(
        _PBKDF2_HASH_NAME, password.encode("utf-8"), salt, _PBKDF2_ITERATIONS
    )
    return base64.b64encode(dk.hex().encode("utf-8")).decode("utf-8")


def verify_password(password: str, hashed_b64: str, salt_b64: str) -> bool:
    """Constant-time password verification against a Dify password record."""
    try:
        expected = _dify_password_hash(password, salt_b64)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to compute password hash: %s", exc)
        return False
    return hmac.compare_digest(expected, hashed_b64)


async def authenticate_user(email: str, password: str) -> dict | None:
    """Look up an active Dify account and verify its password."""
    conn = None
    try:
        conn = await asyncpg.connect(
            user=DIFY_DB_USER,
            password=DIFY_DB_PASSWORD,
            host=DIFY_DB_HOST,
            port=DIFY_DB_PORT,
            database=DIFY_DB_NAME,
        )
        row = await conn.fetchrow(
            "SELECT id, name, email, password, password_salt, status, avatar "
            "FROM accounts WHERE email = $1",
            email,
        )
        if not row:
            return None
        if row["status"] != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="账户已被禁用"
            )
        if not row["password"] or not verify_password(
            password, row["password"], row["password_salt"]
        ):
            return None
        return {
            "id": str(row["id"]),
            "name": row["name"],
            "email": row["email"],
            "avatar": row["avatar"],
        }
    finally:
        if conn:
            await conn.close()


def create_session(request: Request, user: dict) -> None:
    """Persist user info in the signed session cookie."""
    request.session["user"] = user
    request.session["exp"] = (
        datetime.now(timezone.utc) + timedelta(days=7)
    ).isoformat()


def clear_session(request: Request) -> None:
    """Clear the session cookie."""
    request.session.clear()


def get_current_user(request: Request) -> dict:
    """Dependency: require a logged-in session."""
    user = request.session.get("user")
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录"
        )
    return user
