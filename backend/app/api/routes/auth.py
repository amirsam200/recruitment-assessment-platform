from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ...db import get_db
from ...dependencies import get_current_hr
from ...errors import api_error
from ...models import HRUser
from ...schemas import HRUserOut, LoginRequest, LoginResponse
from ...security import create_signed_session, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(HRUser).where(HRUser.username == payload.username))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise api_error("INVALID_CREDENTIALS", "Username or password is incorrect.", status.HTTP_401_UNAUTHORIZED)

    token = create_signed_session(user.id, get_settings().SESSION_TTL_SECONDS)
    response.set_cookie(
        get_settings().HR_SESSION_COOKIE,
        token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=get_settings().SESSION_TTL_SECONDS,
    )
    return LoginResponse(user=HRUserOut.model_validate(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response):
    response.delete_cookie(get_settings().HR_SESSION_COOKIE)


@router.get("/me", response_model=HRUserOut)
async def me(user: HRUser = Depends(get_current_hr)):
    return user
