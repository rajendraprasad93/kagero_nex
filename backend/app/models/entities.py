"""Complete SQLAlchemy 2.x PostgreSQL relational schema for KAGERO NEX.

Includes all 23 required tables, foreign keys, unique constraints, indexes,
and multi-candidate readiness (every candidate-owned table references candidate_id).
"""

from datetime import datetime, date
from typing import Any
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(64), default="")
    country: Mapped[str] = mapped_column(String(100), default="")
    current_location: Mapped[str] = mapped_column(String(160), default="")
    headline: Mapped[str] = mapped_column(String(300), default="")
    portfolio_url: Mapped[str] = mapped_column(String(500), default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), default="")
    github_url: Mapped[str] = mapped_column(String(500), default="")
    nationality: Mapped[str] = mapped_column(String(100), default="")
    work_authorization: Mapped[str] = mapped_column(String(200), default="")
    visa_status: Mapped[str] = mapped_column(String(200), default="")
    requires_sponsorship: Mapped[bool] = mapped_column(Boolean, default=True)
    willing_to_relocate: Mapped[bool] = mapped_column(Boolean, default=True)
    preferred_jp_locations: Mapped[list[str]] = mapped_column(JSON, default=list)
    career_stage: Mapped[str] = mapped_column(String(64), default="new_graduate")
    verified_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    educations: Mapped[list["CandidateEducation"]] = relationship(back_populates="candidate", cascade="all, delete-orphan")
    experiences: Mapped[list["CandidateExperience"]] = relationship(back_populates="candidate", cascade="all, delete-orphan")
    skills: Mapped[list["CandidateSkill"]] = relationship(back_populates="candidate", cascade="all, delete-orphan")
    projects: Mapped[list["CandidateProject"]] = relationship(back_populates="candidate", cascade="all, delete-orphan")
    languages: Mapped[list["CandidateLanguage"]] = relationship(back_populates="candidate", cascade="all, delete-orphan")


class CandidateEducation(Base):
    __tablename__ = "candidate_educations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    institution: Mapped[str] = mapped_column(String(255), nullable=False)
    degree: Mapped[str] = mapped_column(String(160), nullable=False)
    major: Mapped[str] = mapped_column(String(160), default="")
    start_date: Mapped[str] = mapped_column(String(32), default="")
    graduation_date: Mapped[str] = mapped_column(String(32), default="")
    gpa_or_percentage: Mapped[str] = mapped_column(String(64), default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

    candidate: Mapped[CandidateProfile] = relationship(back_populates="educations")


class CandidateExperience(Base):
    __tablename__ = "candidate_experiences"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    position: Mapped[str] = mapped_column(String(200), nullable=False)
    start_date: Mapped[str] = mapped_column(String(32), default="")
    end_date: Mapped[str] = mapped_column(String(32), default="")
    responsibilities: Mapped[str] = mapped_column(Text, default="")
    achievements: Mapped[str] = mapped_column(Text, default="")
    technologies: Mapped[list[str]] = mapped_column(JSON, default=list)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

    candidate: Mapped[CandidateProfile] = relationship(back_populates="experiences")


class CandidateSkill(Base):
    __tablename__ = "candidate_skills"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    proficiency: Mapped[str] = mapped_column(String(64), default="intermediate")
    years: Mapped[float] = mapped_column(Float, default=0.0)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (UniqueConstraint("candidate_id", "name", name="uq_candidate_skill_name"),)
    candidate: Mapped[CandidateProfile] = relationship(back_populates="skills")


class CandidateProject(Base):
    __tablename__ = "candidate_projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    role: Mapped[str] = mapped_column(String(120), default="")
    technologies: Mapped[list[str]] = mapped_column(JSON, default=list)
    achievements: Mapped[str] = mapped_column(Text, default="")
    project_url: Mapped[str] = mapped_column(String(500), default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

    candidate: Mapped[CandidateProfile] = relationship(back_populates="projects")


class CandidateLanguage(Base):
    __tablename__ = "candidate_languages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(80), nullable=False)
    proficiency: Mapped[str] = mapped_column(String(80), default="")
    certification: Mapped[str] = mapped_column(String(120), default="")
    jlpt_level: Mapped[str] = mapped_column(String(16), default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

    candidate: Mapped[CandidateProfile] = relationship(back_populates="languages")


class CandidatePreference(Base):
    __tablename__ = "candidate_preferences"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), unique=True)
    desired_titles: Mapped[list[str]] = mapped_column(JSON, default=list)
    industries: Mapped[list[str]] = mapped_column(JSON, default=list)
    preferred_companies: Mapped[list[str]] = mapped_column(JSON, default=list)
    excluded_companies: Mapped[list[str]] = mapped_column(JSON, default=list)
    locations: Mapped[list[str]] = mapped_column(JSON, default=list)
    min_salary_jpy: Mapped[int] = mapped_column(Integer, default=4000000)
    employment_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    work_styles: Mapped[list[str]] = mapped_column(JSON, default=list)
    max_jlpt_required: Mapped[str] = mapped_column(String(16), default="N2")
    scoring_weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)


class CandidateAnswer(Base):
    __tablename__ = "candidate_answers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    question_key: Mapped[str] = mapped_column(String(160), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)


class CandidateDocument(Base):
    __tablename__ = "candidate_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)  # resume | cover_letter | certificate | portfolio
    language: Mapped[str] = mapped_column(String(16), default="en")
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="text/plain")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    storage_key: Mapped[str] = mapped_column(String(500), default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    parsed_status: Mapped[str] = mapped_column(String(48), default="pending")
    parsed_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    content_preview: Mapped[str] = mapped_column(Text, default="")
    target_job_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    website: Mapped[str] = mapped_column(String(500), default="")
    careers_url: Mapped[str] = mapped_column(String(500), default="")
    industry: Mapped[str] = mapped_column(String(120), default="")
    headquarters: Mapped[str] = mapped_column(String(160), default="Tokyo, Japan")
    logo_initials: Mapped[str] = mapped_column(String(8), default="")
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)


class JobSource(Base):
    __tablename__ = "job_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    website: Mapped[str] = mapped_column(String(500), default="")
    careers_url: Mapped[str] = mapped_column(String(500), nullable=False)
    ats_type: Mapped[str] = mapped_column(String(64), nullable=False)  # greenhouse | lever | workday | custom | japanese_recruitment
    source_category: Mapped[str] = mapped_column(String(80), default="ATS API")
    access_method: Mapped[str] = mapped_column(String(120), default="Official API")
    monitoring_interval_minutes: Mapped[int] = mapped_column(Integer, default=360)
    status: Mapped[str] = mapped_column(String(48), default="unconfigured")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_count: Mapped[int] = mapped_column(Integer, default=0)


class SourceSyncLog(Base):
    __tablename__ = "source_sync_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("job_sources.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(48), nullable=False)
    jobs_found: Mapped[int] = mapped_column(Integer, default=0)
    jobs_new: Mapped[int] = mapped_column(Integer, default=0)
    jobs_updated: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("job_sources.id", ondelete="SET NULL"), nullable=True)
    external_id: Mapped[str] = mapped_column(String(180), default="")
    fingerprint: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(180), nullable=False)
    country: Mapped[str] = mapped_column(String(80), default="Japan")
    work_style: Mapped[str] = mapped_column(String(48), default="hybrid")
    employment_type: Mapped[str] = mapped_column(String(64), default="Full-time")
    experience_level: Mapped[str] = mapped_column(String(64), default="New Graduate")
    salary_min_jpy: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_max_jpy: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_display: Mapped[str] = mapped_column(String(120), default="Not disclosed")
    language_primary: Mapped[str] = mapped_column(String(32), default="Japanese / English")
    jlpt_requirement: Mapped[str] = mapped_column(String(32), default="Unknown")
    english_requirement: Mapped[str] = mapped_column(String(64), default="Business")
    new_grad_eligible: Mapped[bool] = mapped_column(Boolean, default=False)
    international_friendly: Mapped[bool] = mapped_column(Boolean, default=False)
    visa_sponsorship: Mapped[str] = mapped_column(String(48), default="unknown")  # yes | no | unknown
    description_en: Mapped[str] = mapped_column(Text, default="")
    description_ja: Mapped[str] = mapped_column(Text, default="")
    responsibilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    required_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    preferred_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    education_requirement: Mapped[str] = mapped_column(String(200), default="")
    experience_requirement: Mapped[str] = mapped_column(String(200), default="")
    application_stages: Mapped[list[str]] = mapped_column(JSON, default=list)
    ats_type: Mapped[str] = mapped_column(String(64), default="custom")
    automation_compatibility: Mapped[str] = mapped_column(String(48), default="manual")  # api_supported | browser_assisted | manual
    source_name: Mapped[str] = mapped_column(String(160), default="")
    original_url: Mapped[str] = mapped_column(String(600), nullable=False)
    posting_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(48), default="open", index=True)
    ai_analyzed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (Index("ix_jobs_status_posting", "status", "posting_date"),)


class JobRequirement(Base):
    __tablename__ = "job_requirements"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    requirement_type: Mapped[str] = mapped_column(String(64), nullable=False)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)  # mandatory | preferred | uncertain
    extracted_requirement: Mapped[str] = mapped_column(Text, nullable=False)
    original_text: Mapped[str] = mapped_column(Text, default="")
    supporting_evidence: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)


class JobMatch(Base):
    __tablename__ = "job_matches"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    overall_score: Mapped[int] = mapped_column(Integer, default=0)
    eligibility_status: Mapped[str] = mapped_column(String(48), default="unknown")  # meets | does_not_meet | needs_verification | unknown
    category_scores: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    eligibility_checks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    strengths: Mapped[list[str]] = mapped_column(JSON, default=list)
    skill_gaps: Mapped[list[str]] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text, default="")
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("candidate_id", "job_id", name="uq_match_candidate_job"),)


class SavedJob(Base):
    __tablename__ = "saved_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("candidate_id", "job_id", name="uq_saved_candidate_job"),)


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    job_title: Mapped[str] = mapped_column(String(240), nullable=False)
    original_url: Mapped[str] = mapped_column(String(600), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    application_method: Mapped[str] = mapped_column(String(64), default="manual_handoff")
    adapter_name: Mapped[str] = mapped_column(String(100), default="ManualHandoffAdapter")
    mode: Mapped[str] = mapped_column(String(48), default="review_before_submission")
    confirmation_reference: Mapped[str] = mapped_column(String(160), default="")
    manual_instructions: Mapped[list[str]] = mapped_column(JSON, default=list)
    missing_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    interview_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (UniqueConstraint("candidate_id", "job_id", name="uq_application_candidate_job"),)


class ApplicationDocument(Base):
    __tablename__ = "application_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("candidate_documents.id", ondelete="SET NULL"), nullable=True)
    document_role: Mapped[str] = mapped_column(String(64), nullable=False)  # resume | cover_letter | certificate
    title_snapshot: Mapped[str] = mapped_column(String(240), nullable=False)
    version_snapshot: Mapped[int] = mapped_column(Integer, default=1)
    attached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApplicationAnswer(Base):
    __tablename__ = "application_answers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(48), default="candidate_verified")
    requires_input: Mapped[bool] = mapped_column(Boolean, default=False)


class AutomationSession(Base):
    __tablename__ = "automation_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True)
    state: Mapped[str] = mapped_column(String(48), default="idle")  # idle | running | paused | stopped
    current_task: Mapped[str] = mapped_column(String(240), default="")
    adapter_name: Mapped[str] = mapped_column(String(100), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ApplicationEvent(Base):
    __tablename__ = "application_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), default="info")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    link_target: Mapped[str] = mapped_column(String(200), default="")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
