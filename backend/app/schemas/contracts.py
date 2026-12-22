"""Pydantic v2 request, response, and AI structured-output schemas."""

from typing import Literal
from pydantic import BaseModel, Field


EligibilityState = Literal["meets", "does_not_meet", "needs_verification", "unknown"]
RequirementClass = Literal["mandatory", "preferred", "uncertain"]


class ExtractedRequirementSchema(BaseModel):
    requirement_type: str = Field(..., description="skill | education | experience | language | visa | other")
    classification: RequirementClass
    extracted_requirement: str
    original_text: str = ""
    supporting_evidence: str = ""
    confidence: float = Field(ge=0.0, le=1.0, default=0.75)


class AIJobAnalysisSchema(BaseModel):
    detected_language: str
    english_summary: str
    responsibilities: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    education_requirement: str = "Not specified"
    experience_requirement: str = "Not specified"
    jlpt_requirement: str = "Unknown"
    english_requirement: str = "Unknown"
    new_grad_eligible: bool = False
    international_friendly: bool = False
    visa_sponsorship: Literal["yes", "no", "unknown"] = "unknown"
    salary_display: str = "Not disclosed"
    application_stages: list[str] = Field(default_factory=list)
    requirements: list[ExtractedRequirementSchema] = Field(default_factory=list)


class CandidateProfileUpdate(BaseModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    country: str | None = None
    current_location: str | None = None
    headline: str | None = None
    portfolio_url: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    nationality: str | None = None
    work_authorization: str | None = None
    visa_status: str | None = None
    requires_sponsorship: bool | None = None
    willing_to_relocate: bool | None = None
    preferred_jp_locations: list[str] | None = None
    career_stage: str | None = None
    verified_fields: list[str] | None = None


class JobSourceCreate(BaseModel):
    company_name: str = Field(min_length=1, max_length=200)
    website: str = ""
    careers_url: str = Field(min_length=5, max_length=500)
    ats_type: Literal["greenhouse", "lever", "workday", "custom", "japanese_recruitment"]
    source_category: str = "ATS API"
    access_method: str = "Official API"
    monitoring_interval_minutes: int = Field(default=360, ge=15, le=10080)


class ApplicationStartRequest(BaseModel):
    job_id: str
    mode: Literal["review_before_submission", "pre_authorized_submission"] | None = None
    resume_document_id: str | None = None
    cover_letter_document_id: str | None = None


class ApplicationNoteUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None
    confirmation_reference: str | None = None
    interview_date: str | None = None


class AutomationControlRequest(BaseModel):
    reason: str = ""
    application_id: str | None = None


class GenerateDocumentRequest(BaseModel):
    job_id: str
    language: Literal["en", "ja"] = "en"
    document_type: Literal["resume", "cover_letter", "answers"] = "resume"


class SettingsUpdateRequest(BaseModel):
    application_mode: Literal["review_before_submission", "pre_authorized_submission"] | None = None
    max_applications_per_day: int | None = Field(default=None, ge=1, le=50)
    min_fit_score: int | None = Field(default=None, ge=0, le=100)
    preferred_language: Literal["en", "ja"] | None = None
    auto_analyze_discovered: bool | None = None
    notify_new_matches: bool | None = None
    notify_deadlines: bool | None = None
    scoring_weights: dict[str, float] | None = None
