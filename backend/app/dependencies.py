from uuid import UUID

from fastapi import Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_db
from .errors import api_error
from .models import Attempt, HRUser
from .security import verify_signed_session


async def get_current_hr(
    request: Request, db: AsyncSession = Depends(get_db)
) -> HRUser:
    user_id = verify_signed_session(request.cookies.get("okala_hr_session"))
    if not user_id:
        raise api_error("AUTH_REQUIRED", "HR authentication is required.", status.HTTP_401_UNAUTHORIZED)
    user = await db.get(HRUser, user_id)
    if not user or not user.is_active:
        raise api_error("AUTH_REQUIRED", "HR authentication is required.", status.HTTP_401_UNAUTHORIZED)
    return user


async def get_candidate_attempt(
    attempt_id: UUID, request: Request, db: AsyncSession = Depends(get_db)
) -> Attempt:
    session_attempt_id = verify_signed_session(request.cookies.get("okala_candidate_session"))
    if not session_attempt_id or session_attempt_id != attempt_id:
        raise api_error("CANDIDATE_AUTH_REQUIRED", "Candidate session is missing or expired.", status.HTTP_401_UNAUTHORIZED)
    attempt = await db.get(Attempt, attempt_id)
    if not attempt:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)
    return attempt
