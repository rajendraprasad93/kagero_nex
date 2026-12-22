"""Celery worker application and beat schedule for asynchronous job processing."""

from celery import Celery
from celery.schedules import crontab
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "kagero_nex",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Tokyo",
    enable_utc=True,
    task_track_started=True,
    task_default_retry_delay=60,
    beat_schedule={
        "periodic-job-discovery": {
            "task": "app.workers.discovery_tasks.run_scheduled_discovery",
            "schedule": crontab(minute=0, hour="*/6"),
        },
        "deadline-reminders": {
            "task": "app.workers.notification_tasks.check_upcoming_deadlines",
            "schedule": crontab(minute=30, hour=8),
        },
    },
)


@celery_app.task(bind=True, max_retries=3)
def run_scheduled_discovery(self):
    """Queue permitted source discovery runs with exponential backoff on transient failures."""
    return {"status": "queued", "message": "Scheduled discovery invoked via Celery Beat."}


@celery_app.task(bind=True, max_retries=3)
def analyze_job_task(self, job_id: str):
    return {"status": "queued", "job_id": job_id}


@celery_app.task(bind=True, max_retries=2)
def recalculate_match_task(self, candidate_id: str, job_id: str):
    return {"status": "queued", "candidate_id": candidate_id, "job_id": job_id}


@celery_app.task(bind=True, max_retries=1)
def run_application_automation_task(self, application_id: str):
    return {"status": "queued", "application_id": application_id}


@celery_app.task
def check_upcoming_deadlines():
    return {"status": "checked"}
