"""MongoDB-backed persistent asyncio task queue & worker runtime.

Replaces Celery/Redis with atomic find_one_and_update task claiming,
lease expiration, heartbeats, exponential retry scheduling, dead-letter state,
concurrency limits, and graceful shutdown.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from pymongo import ReturnDocument
from app.core.config import get_settings
from app.core.mongodb import connect_mongodb, close_mongodb
from app.agents.orchestrator import KageroOrchestrator

logger = logging.getLogger("kagero.worker")


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def enqueue_task(
    db: Any,
    task_type: str,
    payload: dict[str, Any],
    priority: int = 5,
    max_retries: int = 3,
    dedupe_key: str | None = None,
) -> dict[str, Any]:
    """Persist a background task in MongoDB so it survives process restarts."""
    doc: dict[str, Any] = {
        "id": f"tsk-{uuid.uuid4().hex[:10]}",
        "task_type": task_type,
        "payload": payload,
        "status": "pending",  # pending | running | completed | failed | dead_letter
        "priority": priority,
        "attempts": 0,
        "max_retries": max_retries,
        "worker_id": "",
        "lease_expires_at": None,
        "heartbeat_at": None,
        "run_after": _now().isoformat(),
        "result": None,
        "last_error": "",
        "created_at": _now().isoformat(),
        "updated_at": _now().isoformat(),
    }
    if dedupe_key:
        doc["dedupe_key"] = dedupe_key
        existing = await db.background_tasks.find_one({"dedupe_key": dedupe_key, "status": {"$in": ["pending", "running"]}})
        if existing:
            return existing
    await db.background_tasks.insert_one(doc)
    return doc


async def claim_next_task(db: Any, worker_id: str, lease_seconds: int = 120) -> dict[str, Any] | None:
    """Atomically claim a pending task or recover an expired lease."""
    now = _now()
    lease_until = (now + timedelta(seconds=lease_seconds)).isoformat()
    return await db.background_tasks.find_one_and_update(
        {
            "$or": [
                {"status": "pending", "run_after": {"$lte": now.isoformat()}},
                {"status": "running", "lease_expires_at": {"$lt": now.isoformat()}},
            ]
        },
        {
            "$set": {
                "status": "running",
                "worker_id": worker_id,
                "lease_expires_at": lease_until,
                "heartbeat_at": now.isoformat(),
                "updated_at": now.isoformat(),
            },
            "$inc": {"attempts": 1},
        },
        sort=[("priority", -1), ("run_after", 1)],
        return_document=ReturnDocument.AFTER,
    )


async def _heartbeat_loop(db: Any, task_id: str, lease_seconds: int, interval_seconds: int, stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            break
        except asyncio.TimeoutError:
            now = _now()
            await db.background_tasks.update_one(
                {"id": task_id, "status": "running"},
                {"$set": {
                    "heartbeat_at": now.isoformat(),
                    "lease_expires_at": (now + timedelta(seconds=lease_seconds)).isoformat(),
                }},
            )


async def run_worker_forever() -> None:
    settings = get_settings()
    db = await connect_mongodb()
    orchestrator = KageroOrchestrator()
    worker_id = f"worker-{uuid.uuid4().hex[:6]}"
    shutdown = asyncio.Event()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            asyncio.get_running_loop().add_signal_handler(sig, shutdown.set)
        except NotImplementedError:
            pass

    semaphore = asyncio.Semaphore(settings.worker_concurrency)
    logger.info("KAGERO NEX asyncio worker %s started (concurrency=%d)", worker_id, settings.worker_concurrency)

    async def process_task(task: dict[str, Any]) -> None:
        async with semaphore:
            hb_stop = asyncio.Event()
            hb_task = asyncio.create_task(
                _heartbeat_loop(db, task["id"], settings.worker_lease_seconds, settings.worker_heartbeat_seconds, hb_stop)
            )
            try:
                rec = await orchestrator.run(task["task_type"], task.get("payload", {}), db=db)
                await db.background_tasks.update_one(
                    {"id": task["id"]},
                    {"$set": {
                        "status": "completed",
                        "result": {"status": rec.status, "summary": rec.summary, "workflow_id": rec.workflow_id},
                        "lease_expires_at": None,
                        "updated_at": _now().isoformat(),
                    }},
                )
            except Exception as exc:
                attempts = int(task.get("attempts", 1))
                max_retries = int(task.get("max_retries", 3))
                if attempts >= max_retries:
                    next_status = "dead_letter"
                    run_after = _now().isoformat()
                else:
                    next_status = "pending"
                    run_after = (_now() + timedelta(seconds=15 * (2 ** attempts))).isoformat()
                await db.background_tasks.update_one(
                    {"id": task["id"]},
                    {"$set": {
                        "status": next_status,
                        "last_error": str(exc)[:500],
                        "lease_expires_at": None,
                        "run_after": run_after,
                        "updated_at": _now().isoformat(),
                    }},
                )
            finally:
                hb_stop.set()
                await hb_task

    try:
        while not shutdown.is_set():
            task = await claim_next_task(db, worker_id, settings.worker_lease_seconds)
            if task:
                asyncio.create_task(process_task(task))
            else:
                await asyncio.sleep(settings.worker_poll_interval_sec)
    finally:
        await close_mongodb()
        logger.info("Worker %s shut down cleanly.", worker_id)


if __name__ == "__main__":
    asyncio.run(run_worker_forever())
