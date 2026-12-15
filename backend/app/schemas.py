from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, model_validator

from .enums import AttemptStatus, EventType, ExamStatus, HRDecisionValue, RecordingType


def _whole_number(value: Decimal) -> Decimal:
    if value != value.to_integral_value():
        raise ValueError("score must be a positive whole number")
    return value


# FR-02: a question score is a positive integer (stored as numeric).
QuestionScore = Annotated[Decimal, Field(gt=0), AfterValidator(_whole_number)]


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class LoginRequest(BaseModel):
    username: str
    password: str


class HRUserOut(APIModel):
    id: UUID
    name: str
    username: str


class OperationsLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class OperationsAdminOut(APIModel):
    id: UUID
    username: str
    name: str
    role: str


class OperationsLoginResponse(BaseModel):
    user: OperationsAdminOut


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9-]*$")

    @model_validator(mode="after")
    def normalize_name(self):
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise ValueError("Organization name must contain at least two non-space characters")
        return self


class OrganizationOut(APIModel):
    id: UUID
    name: str
    slug: str
    is_active: bool


class OperationsHRUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=2, max_length=200)

    @model_validator(mode="after")
    def normalize_name(self):
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise ValueError("HR user name must contain at least two non-space characters")
        return self


class OperationsHRUserOut(APIModel):
    id: UUID
    username: str
    name: str
    is_active: bool
    organization_id: UUID


class OperationsSupportUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=2, max_length=200)

    @model_validator(mode="after")
    def normalize_name(self):
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise ValueError("Support user name must contain at least two non-space characters")
        return self


class OperationsSupportUserOut(APIModel):
    id: UUID
    username: str
    name: str
    role: str
    is_active: bool


class SupportHealthOut(BaseModel):
    checked_at: datetime
    application: str
    database: str
    storage_backend: str
    storage_configuration: str
    storage_access: str
    # Spec 10: engine and model name only; never key, base URL or other secrets.
    ai_engine: Literal["rules", "provider"]
    ai_provider_configured: bool
    ai_model: str | None = None


class SupportActivityEventOut(BaseModel):
    occurred_at: datetime
    type: str
    attempt_ref: str  # first 8 chars of the attempt id


class SupportActivityOut(BaseModel):
    window_hours: int
    checked_at: datetime
    attempts_by_status: dict[str, int]
    recordings_by_status: dict[str, int]
    operational_event_counts: dict[str, int]
    recent: list[SupportActivityEventOut]


class SupportEventOut(BaseModel):
    error_id: str
    occurred_at: datetime
    method: str
    route: str
    exception_type: str


class LoginResponse(APIModel):
    user: HRUserOut


class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    duration_minutes: int = Field(default=25, ge=20, le=25)
    link_start_at: datetime
    link_end_at: datetime

    @model_validator(mode="after")
    def validate_window(self):
        if self.link_end_at <= self.link_start_at:
            raise ValueError("link_end_at must be after link_start_at")
        return self


class ExamUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    duration_minutes: int | None = Field(default=None, ge=20, le=25)
    link_start_at: datetime | None = None
    link_end_at: datetime | None = None


class ExamOut(APIModel):
    id: UUID
    title: str
    status: ExamStatus
    duration_minutes: int
    link_start_at: datetime
    link_end_at: datetime


class OptionCreate(BaseModel):
    text: str = Field(min_length=1)
    image_url: str | None = None
    display_order: int = Field(ge=1, le=6)


class OptionOut(APIModel):
    id: UUID
    text: str
    image_url: str | None
    display_order: int


class QuestionCreate(BaseModel):
    text: str = Field(min_length=1)
    image_url: str | None = None
    score: QuestionScore
    options: list[OptionCreate] = Field(min_length=2, max_length=6)
    correct_option_index: int = Field(ge=0, le=5)

    @model_validator(mode="after")
    def validate_correct_option(self):
        if self.correct_option_index >= len(self.options):
            raise ValueError("correct_option_index is outside the options list")
        orders = [o.display_order for o in self.options]
        if len(set(orders)) != len(orders):
            raise ValueError("option display_order values must be unique")
        return self



class QuestionUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=1)
    image_url: str | None = None
    score: QuestionScore | None = None
    options: list[OptionCreate] | None = Field(default=None, min_length=2, max_length=6)
    correct_option_index: int | None = Field(default=None, ge=0, le=5)

    @model_validator(mode="after")
    def validate_options_update(self):
        if self.options is not None:
            if self.correct_option_index is None:
                raise ValueError(
                    "correct_option_index is required when options are updated"
                )

            if self.correct_option_index >= len(self.options):
                raise ValueError(
                    "correct_option_index is outside the options list"
                )

            orders = [option.display_order for option in self.options]
            if len(set(orders)) != len(orders):
                raise ValueError("option display_order values must be unique")

        elif self.correct_option_index is not None:
            raise ValueError(
                "options are required when correct_option_index is provided"
            )

        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        return self



class QuestionHRView(APIModel):
    id: UUID
    text: str
    image_url: str | None
    score: Decimal
    correct_option_id: UUID | None
    options: list[OptionOut]
class ExamDetailOut(ExamOut):
    questions: list[QuestionHRView]
class QuestionCandidateView(APIModel):
    id: UUID
    text: str
    image_url: str | None
    options: list[OptionOut]


class QuestionBankOptionCreate(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    image_url: str | None = None
    display_order: int = Field(ge=1, le=6)

    @model_validator(mode="after")
    def normalize_option_text(self):
        self.text = self.text.strip()
        if not self.text:
            raise ValueError("Option text cannot be blank")
        return self


class QuestionBankOptionOut(APIModel):
    id: UUID
    text: str
    image_url: str | None
    display_order: int
    is_correct: bool


class QuestionBankItemCreate(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    image_url: str | None = None
    score: QuestionScore
    options: list[QuestionBankOptionCreate] = Field(min_length=2, max_length=6)
    correct_option_index: int = Field(ge=0, le=5)
    category_id: UUID | None = None
    difficulty: Literal["EASY", "MEDIUM", "HARD"] = "MEDIUM"
    question_type: Literal["SINGLE_CHOICE"] = "SINGLE_CHOICE"
    skill: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_question(self):
        self.text = self.text.strip()
        if not self.text:
            raise ValueError("Question text cannot be blank")
        if self.skill is not None:
            self.skill = self.skill.strip() or None
        if self.correct_option_index >= len(self.options):
            raise ValueError("correct_option_index is outside the options list")
        orders = [option.display_order for option in self.options]
        if len(set(orders)) != len(orders):
            raise ValueError("option display_order values must be unique")
        return self


class QuestionBankItemUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=20000)
    image_url: str | None = None
    score: QuestionScore | None = None
    options: list[QuestionBankOptionCreate] | None = Field(default=None, min_length=2, max_length=6)
    correct_option_index: int | None = Field(default=None, ge=0, le=5)
    category_id: UUID | None = None
    difficulty: Literal["EASY", "MEDIUM", "HARD"] | None = None
    question_type: Literal["SINGLE_CHOICE"] | None = None
    skill: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_update(self):
        if self.text is not None:
            self.text = self.text.strip()
            if not self.text:
                raise ValueError("Question text cannot be blank")
        if self.skill is not None:
            self.skill = self.skill.strip() or None
        if self.options is not None:
            if self.correct_option_index is None:
                raise ValueError("correct_option_index is required when options are updated")
            if self.correct_option_index >= len(self.options):
                raise ValueError("correct_option_index is outside the options list")
            orders = [option.display_order for option in self.options]
            if len(set(orders)) != len(orders):
                raise ValueError("option display_order values must be unique")
        elif self.correct_option_index is not None:
            raise ValueError("options are required when correct_option_index is provided")
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class QuestionBankItemOut(APIModel):
    id: UUID
    text: str
    image_url: str | None
    score: Decimal
    category_id: UUID | None
    difficulty: str
    question_type: str
    skill: str | None
    is_active: bool
    options: list[QuestionBankOptionOut]


class QuestionBankUsageOut(BaseModel):
    exam_id: UUID
    exam_title: str
    exam_status: ExamStatus
    first_added_at: datetime
    question_count: int = Field(ge=1)


class QuestionBankBulkSaveRequest(BaseModel):
    question_ids: list[UUID] = Field(min_length=1, max_length=100)
    category_id: UUID | None = None
    difficulty: Literal["EASY", "MEDIUM", "HARD"] = "MEDIUM"
    skill: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_unique_question_ids(self):
        if len(set(self.question_ids)) != len(self.question_ids):
            raise ValueError("question_ids must be unique")
        return self


class QuestionBankBulkSaveResponse(BaseModel):
    saved_count: int
    items: list[QuestionBankItemOut]


class QuestionCategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*$")
    parent_id: UUID | None = None

    @model_validator(mode="after")
    def validate_name(self):
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise ValueError("Category name must contain at least two non-space characters")
        return self


class QuestionCategoryOut(APIModel):
    id: UUID
    name: str
    slug: str
    parent_id: UUID | None
    is_active: bool


class CandidateCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=5, max_length=30)

    @model_validator(mode="after")
    def require_contact(self):
        if not self.email and not self.phone:
            raise ValueError("email or phone is required")
        return self


class CandidateOut(APIModel):
    id: UUID
    profile_id: UUID | None = None
    first_name: str
    last_name: str
    email: EmailStr | None
    phone: str | None


class CandidateProfileCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=5, max_length=30)

    @model_validator(mode="after")
    def validate_profile(self):
        self.first_name = self.first_name.strip()
        self.last_name = self.last_name.strip()
        if not self.first_name or not self.last_name:
            raise ValueError("First and last name are required")
        if not self.email and not self.phone:
            raise ValueError("email or phone is required")
        return self


class CandidateProfileUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=5, max_length=30)
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_profile_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        for field in ("first_name", "last_name"):
            if field in self.model_fields_set:
                value = getattr(self, field)
                if value is None or not value.strip():
                    raise ValueError(f"{field} cannot be blank")
                setattr(self, field, value.strip())
        if "is_active" in self.model_fields_set and self.is_active is None:
            raise ValueError("is_active cannot be null")
        return self


class CandidateProfileOut(APIModel):
    id: UUID
    first_name: str
    last_name: str
    email: EmailStr | None
    phone: str | None
    is_active: bool
    anonymized_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CandidateLinkOut(BaseModel):
    candidate_id: UUID
    exam_id: UUID
    url: str


class CandidateLinkPublicOut(BaseModel):
    valid: bool
    exam_title: str | None = None
    candidate_name: str | None = None
    requires_identity: bool = True


class IdentityVerifyRequest(BaseModel):
    email: EmailStr | None = None
    phone: str | None = None


class IdentityVerifyResponse(BaseModel):
    verified: bool


class ConsentRequest(BaseModel):
    accepted: bool
    consent_version: str = Field(min_length=1, max_length=100)


class ConsentResponse(BaseModel):
    accepted: bool
    consent_version: str
    accepted_at: datetime | None


class PreflightRequest(BaseModel):
    browser_supported: bool
    camera_granted: bool
    screen_granted: bool


class StartAttemptRequest(BaseModel):
    preflight: PreflightRequest


class CandidateAttemptOut(APIModel):
    id: UUID
    exam_id: UUID
    candidate_id: UUID
    status: AttemptStatus
    started_at: datetime | None
    deadline_at: datetime | None
    paused_at: datetime | None = None
    finished_at: datetime | None
    current_question_index: int
    consent_version: str | None = None


class AttemptOut(APIModel):
    id: UUID
    exam_id: UUID
    candidate_id: UUID
    status: AttemptStatus
    started_at: datetime | None
    deadline_at: datetime | None
    paused_at: datetime | None = None
    finished_at: datetime | None
    current_question_index: int
    score: Decimal | None
    max_score: Decimal | None
    recording_status: str | None


class AttemptListItemOut(BaseModel):
    attempt: AttemptOut
    candidate: CandidateOut
    decision: HRDecisionValue | None = None


class AnswerUpsert(BaseModel):
    option_id: UUID


class AnswerOut(APIModel):
    question_id: UUID
    option_id: UUID
    answered_at: datetime


class AttemptQuestionOut(BaseModel):
    position: int
    question: QuestionCandidateView
    selected_option_id: UUID | None = None


class AttemptStateOut(BaseModel):
    attempt: CandidateAttemptOut
    current_question: AttemptQuestionOut | None
    answers: list[AnswerOut]
    total_questions: int = Field(ge=0)


class SubmitAttemptResponse(BaseModel):
    status: AttemptStatus
    finished_at: datetime


class EventCreate(BaseModel):
    type: EventType
    started_at: datetime | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    metadata: dict | None = None


class EventOut(APIModel):
    id: UUID
    type: EventType
    started_at: datetime
    duration_ms: int | None
    metadata: dict | None


class RecordingStartRequest(BaseModel):
    type: RecordingType


class RecordingStartResponse(BaseModel):
    recording_id: UUID
    type: RecordingType
    upload_url: str


class RecordingCompleteRequest(BaseModel):
    ended_at: datetime | None = None


class RecordingOut(APIModel):
    id: UUID
    type: RecordingType
    segment_no: int
    status: str
    is_complete: bool
    started_at: datetime | None
    ended_at: datetime | None


class HRDecisionRequest(BaseModel):
    decision: HRDecisionValue


class HRDecisionOut(APIModel):
    decision: HRDecisionValue
    decided_by: UUID
    decided_at: datetime


class AttemptDetailOut(BaseModel):
    attempt: AttemptOut
    candidate: CandidateOut
    events: list[EventOut]
    recordings: list[RecordingOut]
    decision: HRDecisionOut | None
    answers: list[AnswerOut]


class AIQueryRequest(BaseModel):
    question: str = Field(min_length=1)
    exam_id: UUID


class AgentInvestigationRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    exam_id: UUID


class AISummaryOut(BaseModel):
    available: bool
    summary: str | None = None
    reason: str | None = None


class AIQueryOut(BaseModel):
    supported: bool
    intent: str | None = None
    result: dict | None = None
    answer: str | None = None
    answer_source: str | None = None
    reason: str | None = None


# --- Spec 11: question author agent (extra beyond the MVP) ---

class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=200 * 1024)

    @model_validator(mode="after")
    def validate_text(self):
        self.title = self.title.strip()
        if not self.title or not self.text.strip():
            raise ValueError("title and text cannot be blank")
        return self


class KnowledgeDocumentOut(APIModel):
    id: UUID
    title: str
    source_type: str
    char_count: int
    chunk_count: int
    is_active: bool
    is_sample: bool
    created_at: datetime


class QuestionSuggestRequest(BaseModel):
    brief: str = Field(min_length=5, max_length=500)
    skill: str | None = Field(default=None, max_length=120)
    category_id: UUID | None = None
    difficulty: Literal["EASY", "MEDIUM", "HARD"] = "MEDIUM"
    count: int = Field(default=3, ge=1, le=5)

    @model_validator(mode="after")
    def normalize(self):
        self.brief = self.brief.strip()
        if len(self.brief) < 5:
            raise ValueError("brief must contain at least five non-space characters")
        if self.skill is not None:
            self.skill = self.skill.strip() or None
        return self


class QuestionSuggestionAccept(BaseModel):
    """Optional HR edits; score is required. Validated again with QuestionBankItemCreate."""
    text: str | None = Field(default=None, max_length=20000)
    options: list[str] | None = Field(default=None, min_length=2, max_length=6)
    correct_option_index: int | None = Field(default=None, ge=0, le=5)
    score: QuestionScore
    category_id: UUID | None = None
    difficulty: Literal["EASY", "MEDIUM", "HARD"] | None = None
    skill: str | None = Field(default=None, max_length=120)
