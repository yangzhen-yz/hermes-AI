"""Authentication endpoints backed by Dify's accounts table."""
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from auth import authenticate_user, clear_session, create_session, get_current_user

router = APIRouter()


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


@router.post("/auth/login")
async def login(request: Request, body: LoginRequest):
    """Authenticate against Dify and start a session."""
    user = await authenticate_user(body.email, body.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )
    create_session(request, user)
    return user


@router.post("/auth/logout")
async def logout(request: Request):
    """Clear the current session."""
    clear_session(request)
    return {"ok": True}


@router.get("/auth/me")
async def me(request: Request):
    """Return the currently logged-in user."""
    return get_current_user(request)
