"""Official asynchronous PyMongo MongoDB client, collections, and index bootstrap."""

from typing import Any
from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from app.core.config import get_settings

# All 23 required logical collections + 6 technical collections
REQUIRED_COLLECTIONS = (
    "candidate_profiles",
    "candidate_educations",
    "candidate_experiences",
    "candidate_skills",
    "candidate_projects",
    "candidate_languages",
    "job_preferences",
    "candidate_answers",
    "documents",
    "companies",
    "job_sources",
    "source_sync_logs",
    "jobs",
    "job_requirements",
    "job_matches",
    "saved_jobs",
    "applications",
    "application_documents",
    "application_answers",
    "automation_sessions",
    "application_events",
    "notifications",
    "user_settings",
)

TECHNICAL_COLLECTIONS = (
    "background_tasks",
    "agent_workflows",
    "agent_execution_logs",
    "ai_usage_records",
    "audit_events",
    "browser_sessions",
    "system_health",
)

_client: AsyncMongoClient | None = None
_db: AsyncDatabase | None = None


async def connect_mongodb() -> AsyncDatabase:
    global _client, _db
    if _db is not None:
        return _db
    settings = get_settings()
    _client = AsyncMongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
    _db = _client[settings.mongodb_db_name]
    await ensure_indexes(_db)
    return _db


async def get_mongo_db() -> AsyncDatabase:
    if _db is None:
        return await connect_mongodb()
    return _db


async def close_mongodb() -> None:
    global _client, _db
    if _client is not None:
        await _client.close()
    _client = None
    _db = None


async def ping_mongodb() -> dict[str, Any]:
    try:
        db = await get_mongo_db()
        res = await db.command("ping")
        return {"connected": bool(res.get("ok")), "database": db.name}
    except Exception as exc:
        return {"connected": False, "error": str(exc)}


async def ensure_indexes(db: AsyncDatabase) -> None:
    """Create unique, compound, and operational indexes across all required collections."""
    # Jobs
    await db.jobs.create_index([("fingerprint", ASCENDING)], unique=True, name="uq_job_fingerprint")
    await db.jobs.create_index([("status", ASCENDING), ("posting_date", DESCENDING)], name="ix_job_status_posting")
    await db.jobs.create_index([("company_name", ASCENDING), ("title", ASCENDING)], name="ix_job_company_title")
    await db.jobs.create_index([("location", ASCENDING)], name="ix_job_location")
    await db.jobs.create_index([("source_id", ASCENDING)], name="ix_job_source")
    await db.jobs.create_index([("deadline_date", ASCENDING)], name="ix_job_deadline")
    await db.jobs.create_index([("is_demo_data", ASCENDING), ("status", ASCENDING)], name="ix_job_demo_status")

    # Candidate relations
    await db.candidate_profiles.create_index([("candidate_key", ASCENDING)], unique=True, name="uq_candidate_key")
    await db.candidate_educations.create_index([("candidate_id", ASCENDING)], name="ix_edu_candidate")
    await db.candidate_experiences.create_index([("candidate_id", ASCENDING)], name="ix_exp_candidate")
    await db.candidate_skills.create_index([("candidate_id", ASCENDING), ("name", ASCENDING)], unique=True, name="uq_skill_candidate_name")
    await db.candidate_projects.create_index([("candidate_id", ASCENDING)], name="ix_proj_candidate")
    await db.candidate_languages.create_index([("candidate_id", ASCENDING), ("language", ASCENDING)], name="ix_lang_candidate")
    await db.candidate_answers.create_index([("candidate_id", ASCENDING), ("question_key", ASCENDING)], name="ix_ans_candidate_key")
    await db.job_preferences.create_index([("candidate_id", ASCENDING)], unique=True, name="uq_prefs_candidate")

    # Companies & Sources
    await db.companies.create_index([("name", ASCENDING)], unique=True, name="uq_company_name")
    await db.job_sources.create_index([("careers_url", ASCENDING)], unique=True, name="uq_source_url")
    await db.source_sync_logs.create_index([("source_id", ASCENDING), ("created_at", DESCENDING)], name="ix_sync_log_source_ts")

    # Matching & Saved
    await db.job_requirements.create_index([("job_id", ASCENDING)], name="ix_req_job")
    await db.job_matches.create_index([("candidate_id", ASCENDING), ("job_id", ASCENDING)], unique=True, name="uq_match_candidate_job")
    await db.job_matches.create_index([("candidate_id", ASCENDING), ("overall_score", DESCENDING)], name="ix_match_candidate_score")
    await db.saved_jobs.create_index([("candidate_id", ASCENDING), ("job_id", ASCENDING)], unique=True, name="uq_saved_candidate_job")

    # Applications (duplicate prevention)
    await db.applications.create_index([("candidate_id", ASCENDING), ("job_id", ASCENDING)], unique=True, name="uq_app_candidate_job")
    await db.applications.create_index([("candidate_id", ASCENDING), ("status", ASCENDING), ("deadline_date", ASCENDING)], name="ix_app_status_deadline")
    await db.application_documents.create_index([("application_id", ASCENDING)], name="ix_app_doc_app")
    await db.application_answers.create_index([("application_id", ASCENDING)], name="ix_app_ans_app")
    await db.application_events.create_index([("application_id", ASCENDING), ("created_at", DESCENDING)], name="ix_app_event_ts")

    # Notifications & Settings
    await db.notifications.create_index([("candidate_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)], name="ix_notif_read_ts")
    await db.user_settings.create_index([("candidate_id", ASCENDING)], unique=True, name="uq_settings_candidate")

    # Technical: Persistent Task Queue, Orchestrator Workflows & Observability
    await db.background_tasks.create_index([("status", ASCENDING), ("priority", DESCENDING), ("run_after", ASCENDING)], name="ix_task_claim")
    await db.background_tasks.create_index([("lease_expires_at", ASCENDING)], name="ix_task_lease")
    await db.background_tasks.create_index([("dedupe_key", ASCENDING)], unique=True, sparse=True, name="uq_task_dedupe")
    await db.agent_workflows.create_index([("workflow_id", ASCENDING)], unique=True, name="uq_workflow_id")
    await db.agent_workflows.create_index([("status", ASCENDING), ("started_at", DESCENDING)], name="ix_workflow_status_ts")
    await db.agent_workflows.create_index([("trace_id", ASCENDING)], name="ix_workflow_trace")
    await db.agent_execution_logs.create_index([("workflow_id", ASCENDING), ("created_at", ASCENDING)], name="ix_agent_workflow_ts")
    await db.ai_usage_records.create_index([("created_at", DESCENDING)], name="ix_ai_usage_ts")
    await db.audit_events.create_index([("created_at", DESCENDING)], name="ix_audit_ts")
    await db.browser_sessions.create_index([("application_id", ASCENDING)], name="ix_browser_app")
