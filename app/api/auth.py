from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.auth.models import LoginRequest, RegisterRequest, TokenResponse, UserRead
from app.auth.service import (
    authenticate_user,
    bearer_token_from_request,
    issue_token,
    register_user,
    require_user,
    revoke_token,
)


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead)
def register(payload: RegisterRequest) -> UserRead:
    return register_user(payload.username, payload.password)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest) -> TokenResponse:
    user = authenticate_user(payload.username, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    return TokenResponse(access_token=issue_token(user.id), user=user)


@router.post("/logout")
def logout(request: Request) -> dict:
    require_user(request)
    token = bearer_token_from_request(request)
    if token:
        revoke_token(token)
    return {"ok": True}


@router.get("/me", response_model=UserRead)
def me(request: Request) -> UserRead:
    return require_user(request)
