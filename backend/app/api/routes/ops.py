from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ...db import get_db
from ...dependencies import get_current_ops_admin
from ...errors import api_error
from ...models import HRUser, Organization, SystemAdmin
from ...schemas import (
    OperationsAdminOut,
    OperationsHRUserCreate,
    OperationsHRUserOut,
    OperationsLoginRequest,
    OperationsLoginResponse,
    OrganizationCreate,
    OrganizationOut,
)
from ...security import create_signed_session, hash_password, verify_password
from ...security_controls import clear_login_failures, login_retry_after, record_failed_login

router = APIRouter(prefix="/ops", tags=["operations"])


@router.post("/auth/login", response_model=OperationsLoginResponse)
async def operations_login(
    payload: OperationsLoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    login_key = f"ops:{payload.username}"
    retry_after = login_retry_after(client_ip, login_key)
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "LOGIN_RATE_LIMITED", "message": "Too many login attempts. Try again later."},
            headers={"Retry-After": str(retry_after)},
        )

    user = await db.scalar(select(SystemAdmin).where(SystemAdmin.username == payload.username))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        record_failed_login(client_ip, login_key)
        raise api_error("INVALID_CREDENTIALS", "Username or password is incorrect.", status.HTTP_401_UNAUTHORIZED)

    clear_login_failures(client_ip, login_key)
    token = create_signed_session(user.id, settings.SESSION_TTL_SECONDS)
    response.set_cookie(
        "okala_ops_session",
        token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.SESSION_TTL_SECONDS,
        path="/",
    )
    return OperationsLoginResponse(user=OperationsAdminOut.model_validate(user))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def operations_logout(response: Response):
    settings = get_settings()
    response.delete_cookie(
        "okala_ops_session",
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


@router.get("/auth/me", response_model=OperationsAdminOut)
async def operations_me(user: SystemAdmin = Depends(get_current_ops_admin)):
    return user


@router.get("/organizations", response_model=list[OrganizationOut])
async def list_organizations(
    user: SystemAdmin = Depends(get_current_ops_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.scalars(select(Organization).order_by(Organization.name))
    return list(result.all())


@router.post("/organizations", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate,
    user: SystemAdmin = Depends(get_current_ops_admin),
    db: AsyncSession = Depends(get_db),
):
    organization = Organization(name=payload.name.strip(), slug=payload.slug, is_active=True)
    db.add(organization)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise api_error("ORGANIZATION_SLUG_EXISTS", "This organization slug is already in use.", status.HTTP_409_CONFLICT)
    await db.refresh(organization)
    return organization


@router.get("/organizations/{organization_id}/hr-users", response_model=list[OperationsHRUserOut])
async def list_organization_hr_users(
    organization_id: UUID,
    user: SystemAdmin = Depends(get_current_ops_admin),
    db: AsyncSession = Depends(get_db),
):
    organization = await db.get(Organization, organization_id)
    if not organization:
        raise api_error("ORGANIZATION_NOT_FOUND", "Organization not found.", status.HTTP_404_NOT_FOUND)
    result = await db.scalars(
        select(HRUser)
        .where(HRUser.organization_id == organization.id)
        .order_by(HRUser.created_at)
    )
    return list(result.all())


@router.post(
    "/organizations/{organization_id}/hr-users",
    response_model=OperationsHRUserOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization_hr_user(
    organization_id: UUID,
    payload: OperationsHRUserCreate,
    user: SystemAdmin = Depends(get_current_ops_admin),
    db: AsyncSession = Depends(get_db),
):
    organization = await db.get(Organization, organization_id)
    if not organization or not organization.is_active:
        raise api_error("ORGANIZATION_NOT_FOUND", "Active organization not found.", status.HTTP_404_NOT_FOUND)

    hr_user = HRUser(
        username=payload.username,
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        is_active=True,
        organization_id=organization.id,
    )
    db.add(hr_user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise api_error("HR_USERNAME_EXISTS", "This username is already in use.", status.HTTP_409_CONFLICT)
    await db.refresh(hr_user)
    return hr_user


@router.patch("/hr-users/{hr_user_id}/active", response_model=OperationsHRUserOut)
async def set_hr_user_active(
    hr_user_id: UUID,
    active: bool,
    user: SystemAdmin = Depends(get_current_ops_admin),
    db: AsyncSession = Depends(get_db),
):
    hr_user = await db.get(HRUser, hr_user_id)
    if not hr_user:
        raise api_error("HR_USER_NOT_FOUND", "HR user not found.", status.HTTP_404_NOT_FOUND)
    hr_user.is_active = active
    await db.commit()
    await db.refresh(hr_user)
    return hr_user
