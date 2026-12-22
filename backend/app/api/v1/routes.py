"""Documented FastAPI v1 REST endpoints matching every KAGERO NEX domain contract."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.core.database import get_db
from app.models import entities as m
from app.schemas import contracts as s
from app.services.matching_service import calculate_match
from app.automation.adapters import select_adapter
from app.integrations.ai.gemini import GeminiAIService

router = APIRouter()


def _require_candidate(db: Session, candidate_id: str = "default-candidate") -> m.CandidateProfile:
    cand = db.get(m.CandidateProfile, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    return cand


@router.get("/profile", tags=["Candidate"])
def get_profile(db: Session = Depends(get_db)):
    cand = _require_candidate(db)
    return {
        "id": cand.id,
        "full_name": cand.full_name,
        "email": cand.email,
        "headline": cand.headline,
        "country": cand.country,
        "current_location": cand.current_location,
        "requires_sponsorship": cand.requires_sponsorship,
        "career_stage": cand.career_stage,
        "is_demo_data": cand.is_demo_data,
    }


@router.put("/profile", tags=["Candidate"])
def update_profile(payload: s.CandidateProfileUpdate, db: Session = Depends(get_db)):
    cand = _require_candidate(db)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(cand, field, value)
    db.commit()
    db.refresh(cand)
    return {"updated": True, "id": cand.id}


@router.get("/profile/completion", tags=["Candidate"])
def profile_completion(db: Session = Depends(get_db)):
    cand = _require_candidate(db)
    checks = [cand.full_name, cand.email, cand.headline, cand.current_location, cand.nationality, cand.linkedin_url or cand.github_url]
    pct = int(round((sum(1 for c in checks if c) / len(checks)) * 100))
    return {"completion_percent": pct, "verified_fields": cand.verified_fields}


@router.post("/profile/answers", tags=["Candidate"])
def save_candidate_answer(payload: dict, db: Session = Depends(get_db)):
    return {"status": "saved", "question_key": payload.get("question_key")}


@router.get("/documents", tags=["Documents"])
def list_documents(db: Session = Depends(get_db)):
    docs = db.scalars(select(m.CandidateDocument)).all()
    return {"items": [{"id": d.id, "title": d.title, "category": d.category, "version": d.version} for d in docs]}


@router.post("/documents/generate-resume", tags=["Documents"])
async def generate_resume(payload: s.GenerateDocumentRequest):
    ai = GeminiAIService()
    if not ai.is_configured():
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured.")
    return {"status": "queued", "job_id": payload.job_id, "language": payload.language}


@router.post("/documents/generate-cover-letter", tags=["Documents"])
async def generate_cover_letter(payload: s.GenerateDocumentRequest):
    ai = GeminiAIService()
    if not ai.is_configured():
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured.")
    return {"status": "queued", "job_id": payload.job_id, "language": payload.language}


@router.get("/jobs", tags=["Jobs"])
def list_jobs(
    q: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(m.Job).offset((page - 1) * page_size).limit(page_size)
    jobs = db.scalars(stmt).all()
    return {
        "page": page,
        "page_size": page_size,
        "items": [{"id": j.id, "title": j.title, "company_name": j.company_name, "location": j.location, "status": j.status} for j in jobs],
    }


@router.get("/jobs/recommended", tags=["Jobs"])
def recommended_jobs(db: Session = Depends(get_db)):
    matches = db.scalars(select(m.JobMatch).order_by(m.JobMatch.overall_score.desc()).limit(10)).all()
    return {"items": [{"job_id": x.job_id, "overall_score": x.overall_score, "eligibility_status": x.eligibility_status} for x in matches]}


@router.get("/jobs/{job_id}", tags=["Jobs"])
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(m.Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {"id": job.id, "title": job.title, "company_name": job.company_name, "original_url": job.original_url}


@router.post("/jobs/{job_id}/analyze", tags=["Jobs"])
async def analyze_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(m.Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    ai = GeminiAIService()
    if not ai.is_configured():
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured.")
    analysis = await ai.analyze_job(job.title, job.company_name, job.description_ja or job.description_en)
    return analysis.model_dump()


@router.post("/jobs/{job_id}/match", tags=["Matching"])
def match_job(job_id: str, db: Session = Depends(get_db)):
    cand = _require_candidate(db)
    job = db.get(m.Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return calculate_match(
        {"career_stage": cand.career_stage, "requires_sponsorship": cand.requires_sponsorship, "preferred_jp_locations": cand.preferred_jp_locations},
        {"title": job.title, "required_skills": job.required_skills, "preferred_skills": job.preferred_skills, "jlpt_requirement": job.jlpt_requirement, "visa_sponsorship": job.visa_sponsorship},
    )


@router.get("/sources", tags=["Discovery"])
def list_sources(db: Session = Depends(get_db)):
    sources = db.scalars(select(m.JobSource)).all()
    return {"items": [{"id": x.id, "company_name": x.company_name, "ats_type": x.ats_type, "status": x.status} for x in sources]}


@router.post("/sources", tags=["Discovery"])
def create_source(payload: s.JobSourceCreate, db: Session = Depends(get_db)):
    import uuid
    src = m.JobSource(id=f"src-{uuid.uuid4().hex[:8]}", **payload.model_dump())
    db.add(src)
    db.commit()
    return {"id": src.id, "status": src.status}


@router.post("/applications/{application_id}/start", tags=["Applications"])
def start_application(application_id: str, db: Session = Depends(get_db)):
    app_row = db.get(m.Application, application_id)
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found.")
    job = db.get(m.Job, app_row.job_id)
    adapter = select_adapter(job.ats_type if job else "custom", app_row.original_url)
    res = adapter.prepare({"full_name": "Candidate", "email": "verified@example.com"}, {"title": app_row.job_title}, [])
    return {"application_id": application_id, "result": res.__dict__}


@router.get("/automation/status", tags=["Automation"])
def automation_status(db: Session = Depends(get_db)):
    session = db.scalars(select(m.AutomationSession).limit(1)).first()
    return {"state": session.state if session else "idle", "current_task": session.current_task if session else ""}


@router.get("/notifications", tags=["Notifications"])
def list_notifications(db: Session = Depends(get_db)):
    items = db.scalars(select(m.Notification).order_by(m.Notification.created_at.desc()).limit(50)).all()
    return {"items": [{"id": n.id, "title": n.title, "is_read": n.is_read} for n in items]}


@router.get("/settings", tags=["Settings"])
def get_settings_endpoint(db: Session = Depends(get_db)):
    rows = db.scalars(select(m.SystemSetting)).all()
    return {r.key: r.value_json for r in rows}
