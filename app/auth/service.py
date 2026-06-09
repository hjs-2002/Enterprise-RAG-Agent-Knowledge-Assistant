from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlite3 import IntegrityError
from uuid import uuid4

from fastapi import HTTPException, Request, status

from app.auth.models import UserRead
from app.auth.security import create_token, hash_password, hash_token, verify_password
from app.database import get_connection
from app.rag.schemas import utc_now


def _row_to_user(row) -> UserRead:
    return UserRead(id=row["id"], username=row["username"], created_at=row["created_at"])


def register_user(username: str, password: str) -> UserRead:
    with get_connection() as conn:
        user_id = str(uuid4())
        try:
            conn.execute(
                "INSERT INTO users (id, username, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (user_id, username, hash_password(password), utc_now()),
            )
        except IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already exists",
            ) from exc
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row)


def authenticate_user(username: str, password: str) -> UserRead | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        return _row_to_user(row)


def issue_token(user_id: str) -> str:
    token = create_token()
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO tokens (token_hash, user_id, expires_at, created_at, revoked)
            VALUES (?, ?, ?, ?, 0)
            """,
            (hash_token(token), user_id, expires.isoformat(), utc_now()),
        )
    return token


def revoke_token(token: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE tokens SET revoked = 1 WHERE token_hash = ?", (hash_token(token),))


def get_user_by_token(token: str) -> UserRead | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT users.*
            FROM tokens
            JOIN users ON users.id = tokens.user_id
            WHERE tokens.token_hash = ? AND tokens.revoked = 0 AND tokens.expires_at > ?
            """,
            (hash_token(token), datetime.now(timezone.utc).isoformat()),
        ).fetchone()
        if not row:
            return None
        return _row_to_user(row)


def bearer_token_from_request(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    return header.split(" ", 1)[1].strip()


def require_user(request: Request) -> UserRead:
    token = bearer_token_from_request(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return user


def optional_user(request: Request) -> UserRead | None:
    token = bearer_token_from_request(request)
    if not token:
        return None
    return get_user_by_token(token)
