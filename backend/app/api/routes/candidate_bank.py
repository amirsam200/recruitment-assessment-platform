from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...db import get_db
from ...dependencies import get_current_hr
from ...enums import ExamStatus
from ...errors import api_error
from ...models import Candidate, CandidateProfile, HRUser
from ...schemas import CandidateOut, CandidateProfileCreate, CandidateProfileOut, CandidateProfileUpdate
from .exams import ensure_candidate_add_window_open, get_owned_exam

router = APIRouter(prefix="/hr", tags=["candidate-bank"])


async def _get_profile(
    db: AsyncSession, profile_id: UUID, organization_id: UUID, *, lock: bool = False
) -> CandidateProfile:
    stmt = select(CandidateProfile).where(
        CandidateProfile.id == profile_id,
        CandidateProfile.organization_id == organization_id,
    )
    if lock:
        stmt = stmt.with_for_update()
    profile = await db.scalar(stmt)
    if not profile:
        raise api_error("CANDIDATE_PROFILE_NOT_FOUND", "Candidate profile not found.", status.HTTP_404_NOT_FOUND)
    return profile


@router.get("/candidate-bank", response_model=list[CandidateProfileOut])
async def list_candidate_profiles(
    search: str | None = Query(default=None, max_length=200),
    include_inactive: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(CandidateProfile).where(
        CandidateProfile.organization_id == user.organization_id
    )
    if not include_inactive:
        stmt = stmt.where(CandidateProfile.is_active.is_(True))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(
            CandidateProfile.first_name.ilike(term),
            CandidateProfile.last_name.ilike(term),
            CandidateProfile.email.ilike(term),
            CandidateProfile.phone.ilike(term),
        ))
    result = await db.scalars(
        stmt.order_by(CandidateProfile.updated_at.desc(), CandidateProfile.id)
        .limit(limit).offset(offset)
    )
    return list(result.all())


@router.get(
    "/candidate-bank/possible-duplicates",
    response_model=list[CandidateProfileOut],
)
async def find_possible_duplicate_profiles(
    email: str | None = Query(default=None, max_length=320),
    phone: str | None = Query(default=None, min_length=5, max_length=30),
    exclude_profile_id: UUID | None = None,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    normalized_email = email.strip().lower() if email else None
    normalized_phone = phone.strip() if phone else None
    if not normalized_email and not normalized_phone:
        return []

    conditions = []
    if normalized_email:
        conditions.append(func.lower(CandidateProfile.email) == normalized_email)
    if normalized_phone:
        conditions.append(func.trim(CandidateProfile.phone) == normalized_phone)

    stmt = select(CandidateProfile).where(
        CandidateProfile.organization_id == user.organization_id,
        CandidateProfile.anonymized_at.is_(None),
        or_(*conditions),
    )
    if exclude_profile_id:
        stmt = stmt.where(CandidateProfile.id != exclude_profile_id)

    result = await db.scalars(
        stmt.order_by(CandidateProfile.updated_at.desc(), CandidateProfile.id).limit(10)
    )
    return list(result.all())


@router.post(
    "/candidate-bank",
    response_model=CandidateProfileOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_candidate_profile(
    payload: CandidateProfileCreate,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    profile = CandidateProfile(
        organization_id=user.organization_id,
        created_by=user.id,
        **payload.model_dump(),
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


@router.get("/candidate-bank/{profile_id}", response_model=CandidateProfileOut)
async def get_candidate_profile(
    profile_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    return await _get_profile(db, profile_id, user.organization_id)


@router.patch("/candidate-bank/{profile_id}", response_model=CandidateProfileOut)
async def update_candidate_profile(
    profile_id: UUID,
    payload: CandidateProfileUpdate,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    profile = await _get_profile(db, profile_id, user.organization_id, lock=True)
    if profile.anonymized_at is not None:
        raise api_error(
            "CANDIDATE_PROFILE_ANONYMIZED",
            "This profile has passed its retention period and cannot be restored.",
            status.HTTP_409_CONFLICT,
        )
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(profile, field, value)
    if not profile.email and not profile.phone:
        raise api_error(
            "CANDIDATE_CONTACT_REQUIRED",
            "At least one contact method (email or phone) must remain.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    await db.commit()
    await db.refresh(profile)
    return profile


@router.post(
    "/exams/{exam_id}/candidates/from-bank/{profile_id}",
    response_model=CandidateOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_profile_to_exam(
    exam_id: UUID,
    profile_id: UUID,
    user: HRUser = Depends(get_current_hr),
    db: AsyncSession = Depends(get_db),
):
    exam = await get_owned_exam(db, exam_id, user)
    if exam.status == ExamStatus.CANCELLED:
        raise api_error("EXAM_CANCELLED", "Cannot add candidates to a cancelled exam.")
    ensure_candidate_add_window_open(exam)
    profile = await _get_profile(db, profile_id, user.organization_id, lock=True)
    if not profile.is_active:
        raise api_error("CANDIDATE_PROFILE_INACTIVE", "Inactive candidate profiles cannot be added to an exam.", status.HTTP_409_CONFLICT)

    existing = await db.scalar(select(Candidate).where(
        Candidate.exam_id == exam.id,
        Candidate.profile_id == profile.id,
    ))
    if existing:
        raise api_error("CANDIDATE_ALREADY_IN_EXAM", "This candidate is already assigned to the exam.", status.HTTP_409_CONFLICT)

    membership = Candidate(
        exam_id=exam.id,
        profile_id=profile.id,
        first_name=profile.first_name,
        last_name=profile.last_name,
        email=profile.email,
        phone=profile.phone,
    )
    db.add(membership)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise api_error("CANDIDATE_ALREADY_IN_EXAM", "This candidate is already assigned to the exam.", status.HTTP_409_CONFLICT)
    await db.refresh(membership)
    return membership
