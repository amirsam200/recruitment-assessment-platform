from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

DEFAULT_ORGANIZATION_ID = UUID("00000000-0000-4000-8000-000000000001")

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .enums import (
    AttemptStatus,
    EventType,
    ExamStatus,
    HRDecisionValue,
    RecordingStatus,
    RecordingType,
)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_organizations_slug"),
        Index("ix_organizations_active", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SystemAdmin(TimestampMixin, Base):
    __tablename__ = "system_admins"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="OPS_ADMIN")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class HRUser(TimestampMixin, Base):
    __tablename__ = "hr_users"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True, default=DEFAULT_ORGANIZATION_ID
    )

    exams: Mapped[list["Exam"]] = relationship(back_populates="created_by_user")
    decisions: Mapped[list["HRDecision"]] = relationship(back_populates="decided_by_user")


class Exam(TimestampMixin, Base):
    __tablename__ = "exams"
    __table_args__ = (
        CheckConstraint("duration_minutes BETWEEN 20 AND 25", name="ck_exam_duration_20_25"),
        CheckConstraint("link_end_at > link_start_at", name="ck_exam_link_window"),
        Index("ix_exams_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[ExamStatus] = mapped_column(nullable=False, default=ExamStatus.CREATED)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    link_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    link_end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True, default=DEFAULT_ORGANIZATION_ID
    )

    created_by_user: Mapped["HRUser"] = relationship(back_populates="exams")
    questions: Mapped[list["Question"]] = relationship(
        back_populates="exam", cascade="all, delete-orphan", order_by="Question.created_at"
    )
    candidates: Mapped[list["Candidate"]] = relationship(
        back_populates="exam", cascade="all, delete-orphan"
    )
    attempts: Mapped[list["Attempt"]] = relationship(back_populates="exam")


class Question(TimestampMixin, Base):
    __tablename__ = "questions"
    __table_args__ = (Index("ix_questions_bank_item", "bank_item_id"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    exam_id: Mapped[UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    score: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    correct_option_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("options.id", use_alter=True, name="fk_question_correct_option", ondelete="SET NULL"),
        nullable=True,
    )
    bank_item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("question_bank_items.id", ondelete="SET NULL"), nullable=True
    )

    bank_item: Mapped["QuestionBankItem | None"] = relationship()
    exam: Mapped["Exam"] = relationship(back_populates="questions")
    options: Mapped[list["Option"]] = relationship(
        back_populates="question",
        foreign_keys="Option.question_id",
        cascade="all, delete-orphan",
        order_by="Option.display_order",
    )
    correct_option: Mapped["Option | None"] = relationship(
        foreign_keys=[correct_option_id], post_update=True
    )
    attempt_questions: Mapped[list["AttemptQuestion"]] = relationship(back_populates="question")


class Option(Base):
    __tablename__ = "options"
    __table_args__ = (
        UniqueConstraint("question_id", "display_order", name="uq_option_question_order"),
        Index("ix_options_question", "question_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    question_id: Mapped[UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)

    question: Mapped["Question"] = relationship(
        back_populates="options", foreign_keys=[question_id]
    )



class QuestionCategory(TimestampMixin, Base):
    __tablename__ = "question_categories"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_question_category_org_slug"),
        Index("ix_question_categories_org_active", "organization_id", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    parent_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("question_categories.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[UUID] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    parent: Mapped["QuestionCategory | None"] = relationship(
        remote_side="QuestionCategory.id", back_populates="children"
    )
    children: Mapped[list["QuestionCategory"]] = relationship(back_populates="parent")


class QuestionBankItem(TimestampMixin, Base):
    __tablename__ = "question_bank_items"
    __table_args__ = (
        CheckConstraint("score > 0", name="ck_question_bank_score_positive"),
        CheckConstraint("difficulty IN ('EASY', 'MEDIUM', 'HARD')", name="ck_question_bank_difficulty"),
        CheckConstraint("question_type = 'SINGLE_CHOICE'", name="ck_question_bank_type"),
        Index("ix_question_bank_org_active", "organization_id", "is_active"),
        Index("ix_question_bank_category", "category_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[UUID] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    category_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("question_categories.id", ondelete="SET NULL"), nullable=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    score: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM")
    question_type: Mapped[str] = mapped_column(String(30), nullable=False, default="SINGLE_CHOICE")
    skill: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    category: Mapped["QuestionCategory | None"] = relationship()
    options: Mapped[list["QuestionBankOption"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
        order_by="QuestionBankOption.display_order",
    )


class QuestionBankOption(Base):
    __tablename__ = "question_bank_options"
    __table_args__ = (
        UniqueConstraint("question_id", "display_order", name="uq_question_bank_option_order"),
        Index("ix_question_bank_options_question", "question_id"),
        Index(
            "uq_question_bank_option_single_correct",
            "question_id",
            unique=True,
            postgresql_where=text("is_correct IS TRUE"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    question_id: Mapped[UUID] = mapped_column(
        ForeignKey("question_bank_items.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    question: Mapped["QuestionBankItem"] = relationship(back_populates="options")


class CandidateProfile(TimestampMixin, Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        Index("ix_candidate_profiles_org_active", "organization_id", "is_active"),
        Index("ix_candidate_profiles_org_email", "organization_id", "email"),
        Index("ix_candidate_profiles_org_phone", "organization_id", "phone"),
        Index("ix_candidate_profiles_org_name", "organization_id", "last_name", "first_name"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    exam_candidates: Mapped[list["Candidate"]] = relationship(back_populates="profile")


class Candidate(TimestampMixin, Base):
    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("exam_id", "profile_id", name="uq_candidate_exam_profile"),
        Index("ix_candidates_exam", "exam_id"),
        Index("ix_candidates_profile", "profile_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    exam_id: Mapped[UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="RESTRICT", name="fk_candidates_profile"), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="exam_candidates")
    exam: Mapped["Exam"] = relationship(back_populates="candidates")
    link: Mapped["CandidateLink | None"] = relationship(back_populates="candidate", uselist=False)
    attempts: Mapped[list["Attempt"]] = relationship(back_populates="candidate")


class CandidateLink(Base):
    __tablename__ = "candidate_links"
    __table_args__ = (
        UniqueConstraint("exam_id", "candidate_id", name="uq_candidate_link_exam_candidate"),
        Index("ix_candidate_links_token_hash", "token_hash"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    exam_id: Mapped[UUID] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    token_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    candidate: Mapped["Candidate"] = relationship(back_populates="link")
    exam: Mapped["Exam"] = relationship()
    attempt: Mapped["Attempt | None"] = relationship(back_populates="link", uselist=False)


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        UniqueConstraint("exam_id", "candidate_id", name="uq_attempt_exam_candidate"),
        Index("ix_attempts_status", "status"),
        Index("ix_attempts_exam_status", "exam_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    exam_id: Mapped[UUID] = mapped_column(ForeignKey("exams.id"), nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), nullable=False)
    link_id: Mapped[UUID] = mapped_column(ForeignKey("candidate_links.id"), nullable=False, unique=True)
    status: Mapped[AttemptStatus] = mapped_column(nullable=False, default=AttemptStatus.NOT_STARTED)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active_session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    session_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    current_question_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    max_score: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    recording_status: Mapped[RecordingStatus | None] = mapped_column(nullable=True)

    consent_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    consent_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    preflight: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    exam: Mapped["Exam"] = relationship(back_populates="attempts")
    candidate: Mapped["Candidate"] = relationship(back_populates="attempts")
    link: Mapped["CandidateLink"] = relationship(back_populates="attempt")
    attempt_questions: Mapped[list["AttemptQuestion"]] = relationship(
        back_populates="attempt", cascade="all, delete-orphan", order_by="AttemptQuestion.position"
    )
    answers: Mapped[list["Answer"]] = relationship(back_populates="attempt", cascade="all, delete-orphan")
    events: Mapped[list["Event"]] = relationship(back_populates="attempt", cascade="all, delete-orphan")
    recordings: Mapped[list["Recording"]] = relationship(back_populates="attempt", cascade="all, delete-orphan")
    decision: Mapped["HRDecision | None"] = relationship(back_populates="attempt", uselist=False)


class AttemptQuestion(Base):
    __tablename__ = "attempt_questions"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_attempt_question"),
        UniqueConstraint("attempt_id", "position", name="uq_attempt_question_position"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[UUID] = mapped_column(ForeignKey("questions.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    attempt: Mapped["Attempt"] = relationship(back_populates="attempt_questions")
    question: Mapped["Question"] = relationship(back_populates="attempt_questions")


class Answer(Base):
    __tablename__ = "answers"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_answer_attempt_question"),
        Index("ix_answers_attempt", "attempt_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[UUID] = mapped_column(ForeignKey("questions.id"), nullable=False)
    option_id: Mapped[UUID] = mapped_column(ForeignKey("options.id"), nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    attempt: Mapped["Attempt"] = relationship(back_populates="answers")
    question: Mapped["Question"] = relationship()
    option: Mapped["Option"] = relationship()


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_attempt_time", "attempt_id", "started_at"),
        Index("ix_events_attempt_type", "attempt_id", "type"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[EventType] = mapped_column(nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, nullable=True)

    attempt: Mapped["Attempt"] = relationship(back_populates="events")


class Recording(Base):
    __tablename__ = "recordings"
    __table_args__ = (
        UniqueConstraint("attempt_id", "type", "segment_no", name="uq_recording_attempt_type_segment"),
        Index("ix_recordings_attempt", "attempt_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[RecordingType] = mapped_column(nullable=False)
    segment_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[RecordingStatus] = mapped_column(nullable=False, default=RecordingStatus.RECORDING)
    is_complete: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    attempt: Mapped["Attempt"] = relationship(back_populates="recordings")


class HRDecision(Base):
    __tablename__ = "hr_decisions"
    __table_args__ = (
        UniqueConstraint("attempt_id", name="uq_hr_decision_attempt"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False)
    decision: Mapped[HRDecisionValue] = mapped_column(nullable=False)
    decided_by: Mapped[UUID] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    attempt: Mapped["Attempt"] = relationship(back_populates="decision")
    decided_by_user: Mapped["HRUser"] = relationship(back_populates="decisions")


# --- Spec 11: question author agent (extra beyond the MVP, AI_QUESTION_AGENT_ENABLED) ---

class KnowledgeDocument(TimestampMixin, Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint("source_type IN ('TEXT', 'MARKDOWN')", name="ck_knowledge_document_source_type"),
        Index("ix_knowledge_documents_org_active", "organization_id", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[UUID] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="KnowledgeChunk.chunk_index"
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunk_document_index"),
        Index("ix_knowledge_chunks_org", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="chunks")


class QuestionSuggestion(Base):
    __tablename__ = "question_suggestions"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'ACCEPTED', 'REJECTED')", name="ck_question_suggestion_status"),
        CheckConstraint("difficulty IN ('EASY', 'MEDIUM', 'HARD')", name="ck_question_suggestion_difficulty"),
        CheckConstraint("correct_option_index BETWEEN 0 AND 3", name="ck_question_suggestion_correct_index"),
        Index("ix_question_suggestions_org_status", "organization_id", "status"),
        Index("ix_question_suggestions_batch", "batch_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("hr_users.id"), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    correct_option_index: Mapped[int] = mapped_column(Integer, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)
    skill: Mapped[str | None] = mapped_column(String(120), nullable=True)
    category_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("question_categories.id", ondelete="SET NULL"), nullable=True
    )
    rationale_fa: Mapped[str] = mapped_column(Text, nullable=False, default="")
    grounded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_chunk_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    critique_fa: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("question_bank_items.id", ondelete="SET NULL"), nullable=True
    )
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
