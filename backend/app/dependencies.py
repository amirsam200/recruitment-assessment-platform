from uuid import UUID

from fastapi import Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_db
from .errors import api_error
from .models import Attempt, HRUser, SystemAdmin
from .config import get_settings
from .security import create_signed_session, new_session_id, verify_candidate_session, verify_signed_session
from .services.candidate_session import ensure_session_matches
from .services.core import utcnow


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
    attempt_id: UUID, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> Attempt:
    settings = get_settings()
    session = verify_candidate_session(request.cookies.get(settings.CANDIDATE_SESSION_COOKIE))
    if not session or session[0] != attempt_id:
        raise api_error("CANDIDATE_AUTH_REQUIRED", "Candidate session is missing or expired.", status.HTTP_401_UNAUTHORIZED)
    attempt = await db.scalar(select(Attempt).where(Attempt.id == attempt_id).execution_options(populate_existing=True).with_for_update())
    if not attempt:
        raise api_error("ATTEMPT_NOT_FOUND", "Attempt not found.", status.HTTP_404_NOT_FOUND)
    # Lazily upgrade a valid pre-session-control cookie. The cookie is already
    # signed and bound to this attempt; serialize adoption under the attempt lock.
    if attempt.active_session_id is None and session[1] is None:
        attempt.active_session_id = new_session_id()
        ttl = settings.CANDIDATE_SESSION_TTL_SECONDS
        response.set_cookie(
            settings.CANDIDATE_SESSION_COOKIE,
            create_signed_session(attempt.id, ttl, sid=attempt.active_session_id),
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite="lax",
            max_age=ttl,
        )
    else:
        ensure_session_matches(attempt, session[1])
    attempt.session_seen_at = utcnow()
    await db.commit()
    return attempt



async def get_current_ops_user(
    request: Request, db: AsyncSession = Depends(get_db)
) -> SystemAdmin:
    user_id = verify_signed_session(request.cookies.get("okala_ops_session"))
    if not user_id:
        raise api_error("OPS_AUTH_REQUIRED", "Operations authentication is required.", status.HTTP_401_UNAUTHORIZED)
    user = await db.get(SystemAdmin, user_id)
    if not user or not user.is_active:
        raise api_error("OPS_AUTH_REQUIRED", "Operations authentication is required.", status.HTTP_401_UNAUTHORIZED)
    return user


async def get_current_ops_admin(
    user: SystemAdmin = Depends(get_current_ops_user),
) -> SystemAdmin:
    if user.role != "OPS_ADMIN":
        raise api_error("OPS_FORBIDDEN", "Operations administrator access is required.", status.HTTP_403_FORBIDDEN)
    return user


async def get_current_technical_support(
    user: SystemAdmin = Depends(get_current_ops_user),
) -> SystemAdmin:
    if user.role != "TECH_SUPPORT":
        raise api_error("SUPPORT_FORBIDDEN", "Technical support access is required.", status.HTTP_403_FORBIDDEN)
    return user
