"""Complete documented FastAPI v1 REST API backed by MongoDB (async PyMongo) and KageroOrchestrator."""

import uuid
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter, HTTPException, Query
from app.core.mongodb import get_mongo_db
from app.core.security import validate_safe_external_url
from app.agents.orchestrator import KageroOrchestrator
from app.automation.adapters import select_adapter
from app.services.matching_service import calculate_match
from app.services.resume_service import extract_structured_facts_deterministic
from app.workers.task_queue import enqueue_task

router = APIRouter()
orchestrator = KageroOrchestrator()
CAND_ID = "default-candidate"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clean(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if not doc:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


async def _load_full_candidate(db) -> dict[str, Any]:
    prof = _clean(await db.candidate_profiles.find_one({"candidate_key": CAND_ID})) or {"id": CAND_ID}
    for key, coll in (
        ("educations", "candidate_educations"),
        ("experiences", "candidate_experiences"),
        ("skills", "candidate_skills"),
        ("projects", "candidate_projects"),
        ("languages", "candidate_languages"),
        ("answers", "candidate_answers"),
    ):
        prof[key] = [_clean(x) async for x in db[coll].find({"candidate_id": CAND_ID})]
    prof["preferences"] = _clean(await db.job_preferences.find_one({"candidate_id": CAND_ID})) or {}
    return prof


# --- Profile CRUD ---
@router.get("/profile", tags=["Profile"])
async def get_profile():
    db = await get_mongo_db()
    prof = await _load_full_candidate(db)
    checks = [prof.get("full_name"), prof.get("email"), prof.get("headline"), prof.get("educations"), prof.get("skills"), prof.get("languages")]
    return {"profile": prof, "completion_percent": int(round(sum(1 for c in checks if c) / len(checks) * 100))}


@router.put("/profile", tags=["Profile"])
async def update_profile(payload: dict[str, Any]):
    db = await get_mongo_db()
    data = payload.get("profile", payload)
    core = {k: v for k, v in data.items() if k not in {"_id", "educations", "experiences", "skills", "projects", "languages", "answers", "preferences"}}
    core["updated_at"] = _now()
    await db.candidate_profiles.update_one({"candidate_key": CAND_ID}, {"$set": core}, upsert=True)
    if "preferences" in data and isinstance(data["preferences"], dict):
        await db.job_preferences.update_one({"candidate_id": CAND_ID}, {"$set": {**data["preferences"], "candidate_id": CAND_ID, "updated_at": _now()}}, upsert=True)
    await enqueue_task(db, "matching", {"recalculate_all": True}, dedupe_key="recalc-all")
    return await get_profile()


def _register_child_crud(path_segment: str, collection_name: str, id_prefix: str):
    @router.post(f"/profile/{path_segment}", tags=["Profile"])
    async def create_child(payload: dict[str, Any]):
        db = await get_mongo_db()
        item = {**payload, "id": payload.get("id") or f"{id_prefix}-{uuid.uuid4().hex[:8]}", "candidate_id": CAND_ID, "updated_at": _now()}
        await db[collection_name].insert_one(item)
        return _clean(item)

    @router.put(f"/profile/{path_segment}/{{item_id}}", tags=["Profile"])
    async def update_child(item_id: str, payload: dict[str, Any]):
        db = await get_mongo_db()
        data = {k: v for k, v in payload.items() if k not in {"_id", "id", "candidate_id"}}
        data["updated_at"] = _now()
        res = await db[collection_name].update_one({"id": item_id, "candidate_id": CAND_ID}, {"$set": data})
        if res.matched_count == 0:
            raise HTTPException(status_code=404, detail=f"{path_segment} item not found.")
        return _clean(await db[collection_name].find_one({"id": item_id}))

    @router.delete(f"/profile/{path_segment}/{{item_id}}", tags=["Profile"])
    async def delete_child(item_id: str):
        db = await get_mongo_db()
        res = await db[collection_name].delete_one({"id": item_id, "candidate_id": CAND_ID})
        if res.deleted_count == 0:
            raise HTTPException(status_code=404, detail=f"{path_segment} item not found.")
        return {"deleted": True, "id": item_id}


for seg, coll, pref in (
    ("education", "candidate_educations", "edu"),
    ("experiences", "candidate_experiences", "exp"),
    ("skills", "candidate_skills", "sk"),
    ("projects", "candidate_projects", "pr"),
    ("languages", "candidate_languages", "lg"),
    ("answers", "candidate_answers", "ans"),
):
    _register_child_crud(seg, coll, pref)


# --- Documents ---
@router.get("/documents", tags=["Documents"])
async def list_documents():
    db = await get_mongo_db()
    return {"items": [_clean(d) async for d in db.documents.find().sort("created_at", -1)]}


@router.get("/documents/{doc_id}", tags=["Documents"])
async def get_document(doc_id: str):
    db = await get_mongo_db()
    doc = _clean(await db.documents.find_one({"id": doc_id}))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


@router.post("/documents", tags=["Documents"])
async def upload_document(payload: dict[str, Any]):
    db = await get_mongo_db()
    did = f"doc-{uuid.uuid4().hex[:8]}"
    text = payload.get("plain_text", "")
    parsed = extract_structured_facts_deterministic(text)
    doc = {
        "id": did, "candidate_id": CAND_ID, "title": payload.get("title") or payload.get("file_name", "document"),
        "category": payload.get("category", "resume"), "language": payload.get("language", "en"),
        "file_name": payload.get("file_name", "document.txt"), "mime_type": payload.get("mime_type", "text/plain"),
        "file_size_bytes": int(payload.get("file_size_bytes", len(text))), "version": 1,
        "parsed_status": "needs_verification", "parsed_payload": parsed, "content_preview": text[:6000],
        "created_at": _now(),
    }
    await db.documents.insert_one(doc)
    return _clean(doc)


@router.post("/documents/{doc_id}/parse", tags=["Documents"])
async def parse_document(doc_id: str):
    db = await get_mongo_db()
    doc = await db.documents.find_one({"id": doc_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    rec = await orchestrator.run("profile_parse", {"text": doc.get("content_preview", "")}, db=db)
    await db.documents.update_one({"id": doc_id}, {"$set": {"parsed_payload": rec.payload.get("proposed_facts", {}), "parsed_status": "needs_verification"}})
    return {"id": doc_id, "workflow_id": rec.workflow_id, "proposed_facts": rec.payload.get("proposed_facts", {})}


@router.post("/documents/{doc_id}/verify", tags=["Documents"])
async def verify_document(doc_id: str, payload: dict[str, Any] = {}):
    db = await get_mongo_db()
    doc = await db.documents.find_one({"id": doc_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    approved_skills = payload.get("approved_skills") or (doc.get("parsed_payload") or {}).get("detected_skills", [])
    added = 0
    for sk in approved_skills:
        exists = await db.candidate_skills.find_one({"candidate_id": CAND_ID, "name": sk})
        if not exists:
            await db.candidate_skills.insert_one({"id": f"sk-{uuid.uuid4().hex[:8]}", "candidate_id": CAND_ID, "category": "Extracted (Verified)", "name": sk, "proficiency": "intermediate", "years": 1.0, "verified": True})
            added += 1
    await db.documents.update_one({"id": doc_id}, {"$set": {"parsed_status": "verified"}})
    return {"verified": True, "added_skills": added}


@router.delete("/documents/{doc_id}", tags=["Documents"])
async def delete_document(doc_id: str):
    db = await get_mongo_db()
    await db.documents.delete_one({"id": doc_id})
    return {"deleted": True}


# --- Jobs & Matching ---
@router.get("/jobs", tags=["Jobs"])
async def list_jobs(q: str = "", page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100)):
    db = await get_mongo_db()
    query: dict[str, Any] = {}
    if q:
        query["$or"] = [{"title": {"$regex": q, "$options": "i"}}, {"company_name": {"$regex": q, "$options": "i"}}, {"location": {"$regex": q, "$options": "i"}}]
    total = await db.jobs.count_documents(query)
    items = [_clean(j) async for j in db.jobs.find(query).skip((page - 1) * page_size).limit(page_size)]
    saved_ids = {s["job_id"] async for s in db.saved_jobs.find({"candidate_id": CAND_ID})}
    for j in items:
        j["is_saved"] = j["id"] in saved_ids
        j["match"] = _clean(await db.job_matches.find_one({"candidate_id": CAND_ID, "job_id": j["id"]}))
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/jobs/recommended", tags=["Jobs"])
async def recommended_jobs():
    db = await get_mongo_db()
    matches = [_clean(m) async for m in db.job_matches.find({"candidate_id": CAND_ID, "eligibility_status": {"$ne": "does_not_meet"}}).sort("overall_score", -1).limit(20)]
    saved_ids = {s["job_id"] async for s in db.saved_jobs.find({"candidate_id": CAND_ID})}
    items = []
    for m in matches:
        job = _clean(await db.jobs.find_one({"id": m["job_id"]}))
        if job:
            job["match"] = m
            job["is_saved"] = job["id"] in saved_ids
            items.append(job)
    return {"items": items, "total": len(items)}


@router.get("/jobs/{job_id}", tags=["Jobs"])
async def get_job(job_id: str):
    db = await get_mongo_db()
    job = _clean(await db.jobs.find_one({"id": job_id}))
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    job["match"] = _clean(await db.job_matches.find_one({"candidate_id": CAND_ID, "job_id": job_id}))
    job["is_saved"] = bool(await db.saved_jobs.find_one({"candidate_id": CAND_ID, "job_id": job_id}))
    return {"job": job}


@router.post("/jobs/{job_id}/save", tags=["Jobs"])
async def save_job(job_id: str):
    db = await get_mongo_db()
    await db.saved_jobs.update_one({"candidate_id": CAND_ID, "job_id": job_id}, {"$set": {"candidate_id": CAND_ID, "job_id": job_id, "created_at": _now()}}, upsert=True)
    return {"job_id": job_id, "is_saved": True}


@router.delete("/jobs/{job_id}/save", tags=["Jobs"])
async def unsave_job(job_id: str):
    db = await get_mongo_db()
    await db.saved_jobs.delete_one({"candidate_id": CAND_ID, "job_id": job_id})
    return {"job_id": job_id, "is_saved": False}


@router.post("/jobs/{job_id}/analyze", tags=["Jobs"])
async def analyze_job(job_id: str):
    db = await get_mongo_db()
    job = await db.jobs.find_one({"id": job_id})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    rec = await orchestrator.run("job_analysis", {"title": job["title"], "company_name": job["company_name"], "description": job.get("description_ja") or job.get("description_en", "")}, db=db)
    return {"workflow_id": rec.workflow_id, "status": rec.status, "summary": rec.summary, "analysis": rec.payload.get("analysis")}


@router.post("/matching/calculate", tags=["Matching"])
async def calculate_matching(payload: dict[str, Any]):
    db = await get_mongo_db()
    job = _clean(await db.jobs.find_one({"id": payload.get("job_id")}))
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    cand = await _load_full_candidate(db)
    match = calculate_match(cand, job, (cand.get("preferences") or {}).get("scoring_weights"))
    match.update({"candidate_id": CAND_ID, "job_id": job["id"], "calculated_at": _now()})
    await db.job_matches.update_one({"candidate_id": CAND_ID, "job_id": job["id"]}, {"$set": match}, upsert=True)
    return match


@router.get("/matching/results", tags=["Matching"])
async def matching_results():
    db = await get_mongo_db()
    return {"items": [_clean(m) async for m in db.job_matches.find({"candidate_id": CAND_ID}).sort("overall_score", -1)]}


@router.post("/matching/recalculate", tags=["Matching"])
async def recalculate_all():
    db = await get_mongo_db()
    cand = await _load_full_candidate(db)
    weights = (cand.get("preferences") or {}).get("scoring_weights")
    count = 0
    async for j in db.jobs.find():
        m = calculate_match(cand, _clean(j) or {}, weights)
        m.update({"candidate_id": CAND_ID, "job_id": j["id"], "calculated_at": _now()})
        await db.job_matches.update_one({"candidate_id": CAND_ID, "job_id": j["id"]}, {"$set": m}, upsert=True)
        count += 1
    return {"recalculated": count}


# --- Discovery ---
@router.get("/discovery/sources", tags=["Discovery"])
async def list_sources():
    db = await get_mongo_db()
    sources = [_clean(s) async for s in db.job_sources.find()]
    logs = [_clean(l) async for l in db.source_sync_logs.find().sort("created_at", -1).limit(30)]
    return {"sources": sources, "logs": logs}


@router.post("/discovery/sources", tags=["Discovery"])
async def create_source(payload: dict[str, Any]):
    db = await get_mongo_db()
    safe_url = validate_safe_external_url(payload["careers_url"])
    sid = f"src-{uuid.uuid4().hex[:8]}"
    doc = {**payload, "id": sid, "careers_url": safe_url, "enabled": True, "status": "configured", "created_at": _now()}
    await db.job_sources.insert_one(doc)
    return _clean(doc)


@router.put("/discovery/sources/{source_id}", tags=["Discovery"])
async def update_source(source_id: str, payload: dict[str, Any]):
    db = await get_mongo_db()
    data = {k: v for k, v in payload.items() if k not in {"_id", "id"}}
    if "careers_url" in data:
        data["careers_url"] = validate_safe_external_url(data["careers_url"])
    await db.job_sources.update_one({"id": source_id}, {"$set": data})
    return _clean(await db.job_sources.find_one({"id": source_id}))


@router.post("/discovery/sources/{source_id}/test", tags=["Discovery"])
async def test_source(source_id: str):
    db = await get_mongo_db()
    src = await db.job_sources.find_one({"id": source_id})
    if not src:
        raise HTTPException(status_code=404, detail="Source not found.")
    try:
        rec = await orchestrator.run("discovery", {"ats_type": src["ats_type"], "careers_url": src["careers_url"], "company_name": src["company_name"]}, db=db)
        return {"status": rec.status, "message": rec.summary, "jobs_preview_count": len(rec.payload.get("jobs", []))}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@router.post("/discovery/run", tags=["Discovery"])
async def run_discovery():
    db = await get_mongo_db()
    task = await enqueue_task(db, "discovery", {"trigger": "manual"}, priority=7, dedupe_key="discovery-manual")
    return {"status": "queued", "task_id": task["id"]}


@router.get("/discovery/status", tags=["Discovery"])
async def discovery_status():
    db = await get_mongo_db()
    pending = await db.background_tasks.count_documents({"task_type": "discovery", "status": {"$in": ["pending", "running"]}})
    return {"pending_tasks": pending}


@router.get("/discovery/logs", tags=["Discovery"])
async def discovery_logs():
    db = await get_mongo_db()
    return {"logs": [_clean(l) async for l in db.source_sync_logs.find().sort("created_at", -1).limit(50)]}


# --- Applications ---
@router.get("/applications", tags=["Applications"])
async def list_applications():
    db = await get_mongo_db()
    return {"items": [_clean(a) async for a in db.applications.find({"candidate_id": CAND_ID}).sort("updated_at", -1)]}


@router.post("/applications/start", tags=["Applications"])
async def start_application(payload: dict[str, Any]):
    db = await get_mongo_db()
    job_id = payload.get("job_id")
    existing = await db.applications.find_one({"candidate_id": CAND_ID, "job_id": job_id})
    if existing:
        return {"application": _clean(existing), "duplicate_prevented": True}
    job = await db.jobs.find_one({"id": job_id})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    cand = await _load_full_candidate(db)
    docs = [_clean(d) async for d in db.documents.find({"category": "resume"}).limit(1)]
    adapter = select_adapter(job.get("ats_type", "custom"), job["original_url"])
    res = adapter.prepare(cand, _clean(job) or {}, docs)
    aid = f"app-{uuid.uuid4().hex[:8]}"
    app_doc = {
        "id": aid, "candidate_id": CAND_ID, "job_id": job_id, "company_name": job["company_name"],
        "job_title": job["title"], "original_url": job["original_url"], "status": res.status,
        "application_method": res.method, "adapter_name": res.adapter_name,
        "mode": payload.get("mode", "review_before_submission"), "confirmation_reference": "",
        "manual_instructions": res.manual_instructions, "missing_fields": res.missing_fields,
        "documents": docs, "answers": cand.get("answers", [])[:3], "notes": res.message,
        "created_at": _now(), "updated_at": _now(),
    }
    await db.applications.insert_one(app_doc)
    await db.application_events.insert_one({"id": f"ev-{uuid.uuid4().hex[:8]}", "application_id": aid, "event_type": "application_started", "severity": "info", "message": res.message, "created_at": _now()})
    return {"application": _clean(app_doc), "duplicate_prevented": False}


@router.get("/applications/{app_id}", tags=["Applications"])
async def get_application(app_id: str):
    db = await get_mongo_db()
    app_doc = _clean(await db.applications.find_one({"id": app_id}))
    if not app_doc:
        raise HTTPException(status_code=404, detail="Application not found.")
    return {"application": app_doc}


@router.patch("/applications/{app_id}", tags=["Applications"])
async def update_application(app_id: str, payload: dict[str, Any]):
    db = await get_mongo_db()
    data = {k: v for k, v in payload.items() if k in {"status", "notes", "confirmation_reference", "interview_date"}}
    if data.get("status") == "confirmation_verified" and not str(data.get("confirmation_reference", "")).strip():
        data["status"] = "submission_unverified"
    data["updated_at"] = _now()
    await db.applications.update_one({"id": app_id}, {"$set": data})
    return {"application": _clean(await db.applications.find_one({"id": app_id}))}


@router.get("/applications/{app_id}/events", tags=["Applications"])
async def application_events(app_id: str):
    db = await get_mongo_db()
    return {"events": [_clean(e) async for e in db.application_events.find({"application_id": app_id}).sort("created_at", -1)]}


@router.get("/applications/{app_id}/handoff", tags=["Applications"])
async def application_handoff(app_id: str):
    db = await get_mongo_db()
    app_doc = _clean(await db.applications.find_one({"id": app_id}))
    if not app_doc:
        raise HTTPException(status_code=404, detail="Application not found.")
    return {
        "employer_url": app_doc["original_url"],
        "documents": app_doc.get("documents", []),
        "answers": app_doc.get("answers", []),
        "missing_fields": app_doc.get("missing_fields", []),
        "steps": app_doc.get("manual_instructions", []),
    }


# --- Automation & Tasks ---
@router.get("/automation/status", tags=["Automation"])
async def automation_status():
    db = await get_mongo_db()
    tasks = [_clean(t) async for t in db.background_tasks.find().sort("created_at", -1).limit(30)]
    logs = [_clean(l) async for l in db.agent_execution_logs.find().sort("created_at", -1).limit(30)]
    return {"tasks": tasks, "agent_logs": logs}


@router.get("/automation/tasks", tags=["Automation"])
async def list_tasks():
    db = await get_mongo_db()
    return {"items": [_clean(t) async for t in db.background_tasks.find().sort("created_at", -1).limit(50)]}


@router.post("/automation/tasks/{task_id}/retry", tags=["Automation"])
async def retry_task(task_id: str):
    db = await get_mongo_db()
    await db.background_tasks.update_one({"id": task_id}, {"$set": {"status": "pending", "attempts": 0, "run_after": _now(), "updated_at": _now()}})
    return {"retried": True, "id": task_id}


# --- Agents & Orchestrator (Agent 9) ---
@router.get("/agents/centre", tags=["Agents"])
async def agents_centre():
    db = await get_mongo_db()
    workflows = [_clean(w) async for w in db.agent_workflows.find().sort("started_at", -1).limit(20)]
    logs = [_clean(l) async for l in db.agent_execution_logs.find().sort("created_at", -1).limit(30)]
    return {
        "agents": [
            {"name": ag.name, "purpose": ag.purpose, "tools": ag.tools}
            for ag in orchestrator.agents.values()
        ],
        "tools": orchestrator.registry.list_specs(),
        "workflows": workflows,
        "latest_workflow": workflows[0] if workflows else None,
        "recent_logs": logs,
    }


@router.get("/agents/tools", tags=["Agents"])
async def list_agent_tools():
    return {"tools": orchestrator.registry.list_specs()}


@router.get("/agents/workflows", tags=["Agents"])
async def list_workflows():
    db = await get_mongo_db()
    return {"items": [_clean(w) async for w in db.agent_workflows.find().sort("started_at", -1).limit(30)]}


@router.post("/agents/workflows/discovery", tags=["Agents"])
async def run_discovery_workflow():
    db = await get_mongo_db()
    sources = [_clean(s) async for s in db.job_sources.find({"status": {"$ne": "disabled"}})]
    profile = _clean(await db.candidate_profiles.find_one({"candidate_key": CAND_ID})) or {}
    prefs = _clean(await db.job_preferences.find_one({"candidate_id": CAND_ID})) or {}
    wf = await orchestrator.run_discovery_pipeline(sources, profile, db=db, weights=prefs.get("scoring_weights"))
    return {"workflow": wf.model_dump()}


# --- AI ---
@router.post("/ai/career-assistant", tags=["AI"])
async def ai_career_assistant(payload: dict[str, Any]):
    db = await get_mongo_db()
    rec = await orchestrator.run("career_assistant", {"question": payload.get("question", ""), "context": payload.get("context", {})}, db=db)
    return {
        "workflow_id": rec.workflow_id,
        "trace_id": rec.trace_id,
        "status": rec.status,
        "tools_used": rec.tools_used,
        "tool_results": rec.output_payload.get("tool_results", []),
        "answer": rec.output_payload.get("answer", rec.summary),
    }


# --- Notifications, Settings, Dashboard ---
@router.get("/notifications", tags=["Notifications"])
async def list_notifications():
    db = await get_mongo_db()
    return {"items": [_clean(n) async for n in db.notifications.find({"candidate_id": CAND_ID}).sort("created_at", -1).limit(50)]}


@router.patch("/notifications/{notif_id}/read", tags=["Notifications"])
async def mark_notif_read(notif_id: str):
    db = await get_mongo_db()
    await db.notifications.update_one({"id": notif_id}, {"$set": {"is_read": True}})
    return {"ok": True}


@router.post("/notifications/read-all", tags=["Notifications"])
async def mark_all_read():
    db = await get_mongo_db()
    await db.notifications.update_many({"candidate_id": CAND_ID}, {"$set": {"is_read": True}})
    return {"ok": True}


@router.get("/settings", tags=["Settings"])
async def get_settings_endpoint():
    db = await get_mongo_db()
    return {"settings": _clean(await db.user_settings.find_one({"candidate_id": CAND_ID})) or {}}


@router.put("/settings", tags=["Settings"])
async def update_settings_endpoint(payload: dict[str, Any]):
    db = await get_mongo_db()
    data = {**(payload.get("settings", payload)), "candidate_id": CAND_ID, "updated_at": _now()}
    await db.user_settings.update_one({"candidate_id": CAND_ID}, {"$set": data}, upsert=True)
    return {"settings": _clean(await db.user_settings.find_one({"candidate_id": CAND_ID}))}


@router.get("/dashboard", tags=["Dashboard"])
async def get_dashboard():
    db = await get_mongo_db()
    total_jobs = await db.jobs.count_documents({})
    saved_jobs = await db.saved_jobs.count_documents({"candidate_id": CAND_ID})
    matching_jobs = await db.job_matches.count_documents({"candidate_id": CAND_ID, "eligibility_status": {"$ne": "does_not_meet"}})
    apps = await db.applications.count_documents({"candidate_id": CAND_ID})
    return {"stats": {"total_jobs": total_jobs, "saved_jobs": saved_jobs, "matching_jobs": matching_jobs, "applications": apps}}
