from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ...db import get_db
from ...dependencies import get_current_hr
from ...errors import api_error
from ...models import HRUser
from ...schemas import HRUserOut, LoginRequest, LoginResponse
from ...security import create_signed_session, verify_password
from ...security_controls import clear_login_failures, login_retry_after, record_failed_login

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    retry_after = login_retry_after(client_ip, payload.username)
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "LOGIN_RATE_LIMITED", "message": "Too many login attempts. Try again later."},
            headers={"Retry-After": str(retry_after)},
        )
    user = await db.scalar(select(HRUser).where(HRUser.username == payload.username))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        record_failed_login(client_ip, payload.username)
        raise api_error("INVALID_CREDENTIALS", "Username or password is incorrect.", status.HTTP_401_UNAUTHORIZED)

    clear_login_failures(client_ip, payload.username)
    token = create_signed_session(user.id, settings.SESSION_TTL_SECONDS)
    response.set_cookie(
        settings.HR_SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.SESSION_TTL_SECONDS,
    )
    return LoginResponse(user=HRUserOut.model_validate(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response):
    settings = get_settings()
    response.delete_cookie(
        settings.HR_SESSION_COOKIE,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
    )


@router.get("/me", response_model=HRUserOut)
async def me(user: HRUser = Depends(get_current_hr)):
    return user
