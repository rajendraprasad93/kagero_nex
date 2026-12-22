"""Common typed Pydantic v2 contracts for KAGERO NEX Agents 1–9 and workflows."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field

WorkflowStatus = Literal[
    "pending",
    "queued",
    "running",
    "completed",
    "failed",
    "waiting_for_candidate",
    "cancelled",
    "retrying",
]

AgentStatus = Literal[
    "pending",
    "running",
    "ok",
    "degraded",
    "waiting_for_candidate",
    "failed",
    "skipped",
]

APPLICATION_STATES = (
    "ready_to_apply",
    "preparing_application",
    "filling_application",
    "waiting_for_candidate",
    "ready_to_submit",
    "submission_attempted",
    "submission_unverified",
    "confirmation_verified",
    "manual_action_required",
    "application_failed",
    "job_closed",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class AgentToolSpec(BaseModel):
    name: str
    description: str
    category: Literal["discovery", "analysis", "profile", "eligibility", "matching", "preparation", "automation", "tracking"]
    read_only: bool = True
    requires_human_approval: bool = False


class AgentStepRecord(BaseModel):
    step_index: int
    agent_name: str
    purpose: str
    task_name: str
    trace_id: str
    workflow_id: str
    status: AgentStatus
    summary: str
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    tools_used: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    attempts: int = 1
    error: str = ""
    started_at: str = Field(default_factory=utc_now_iso)
    completed_at: str = Field(default_factory=utc_now_iso)
    input_preview: dict[str, Any] = Field(default_factory=dict)
    output_payload: dict[str, Any] = Field(default_factory=dict)


class WorkflowRecord(BaseModel):
    workflow_id: str
    trace_id: str
    workflow_type: Literal[
        "discovery_pipeline",
        "apply_pipeline",
        "career_assistant",
        "single_agent",
        "job_revalidation",
    ]
    status: WorkflowStatus = "running"
    current_agent: str = ""
    summary: str = ""
    initiator: str = "candidate"
    metrics: dict[str, Any] = Field(default_factory=dict)
    steps: list[AgentStepRecord] = Field(default_factory=list)
    requires_human_approval: bool = False
    error: str = ""
    started_at: str = Field(default_factory=utc_now_iso)
    completed_at: str | None = None
    updated_at: str = Field(default_factory=utc_now_iso)


class DiscoverySourceStats(BaseModel):
    source_id: str = ""
    company_name: str
    ats_type: str
    status: Literal["ok", "demo_ready", "manual_only", "error", "skipped"]
    retrieved: int = 0
    new_jobs: int = 0
    updated_jobs: int = 0
    duplicates_skipped: int = 0
    expired_marked: int = 0
    message: str = ""


class DiscoveryPipelineSummary(BaseModel):
    sources_checked: int = 0
    sources_failed: int = 0
    jobs_retrieved: int = 0
    new_jobs: int = 0
    updated_jobs: int = 0
    duplicates_skipped: int = 0
    expired_marked: int = 0
    analyzed_jobs: int = 0
    eligible_count: int = 0
    ineligible_count: int = 0
    needs_verification_count: int = 0
    strong_matches_count: int = 0
    source_results: list[DiscoverySourceStats] = Field(default_factory=list)


class AssistantToolCallResult(BaseModel):
    tool_name: str
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)
