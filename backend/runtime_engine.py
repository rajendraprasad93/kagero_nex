#!/usr/bin/env python3
"""Zero-dependency Python 3.11+ Runtime Engine for KAGERO NEX.

Powers live persistence (SQLite), deterministic eligibility rules, weighted fit
scoring, job normalization/deduplication, resume text/DOCX parsing, source sync,
and one-click application automation orchestration directly in Python.
Communicates via JSON over stdin/stdout (no shell evaluation, parameterized SQL).
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import uuid
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "kagero_nex_demo.db"

DEFAULT_WEIGHTS: dict[str, float] = {
    "technical_skills": 0.30,
    "experience": 0.15,
    "project_relevance": 0.15,
    "education": 0.10,
    "language_proficiency": 0.15,
    "career_alignment": 0.10,
    "location_preferences": 0.05,
}

JLPT_RANK = {"none": 0, "not required": 0, "n5": 1, "n4": 2, "n3": 3, "n2": 4, "n1": 5, "native": 6}
ENGLISH_RANK = {"none": 0, "basic": 1, "conversational": 2, "business": 3, "fluent": 4, "native": 5}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today_plus(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS candidate_profile (
            id TEXT PRIMARY KEY,
            data_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            language TEXT NOT NULL,
            file_name TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            file_size_bytes INTEGER NOT NULL,
            version INTEGER NOT NULL,
            parsed_status TEXT NOT NULL,
            parsed_payload_json TEXT NOT NULL,
            content_preview TEXT NOT NULL,
            target_job_id TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS job_sources (
            id TEXT PRIMARY KEY,
            company_name TEXT NOT NULL,
            website TEXT NOT NULL,
            careers_url TEXT NOT NULL,
            ats_type TEXT NOT NULL,
            source_category TEXT NOT NULL,
            access_method TEXT NOT NULL,
            monitoring_interval_minutes INTEGER NOT NULL,
            status TEXT NOT NULL,
            last_checked_at TEXT,
            last_success_at TEXT,
            error_count INTEGER NOT NULL DEFAULT 0,
            last_error TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS source_sync_logs (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            source_name TEXT NOT NULL,
            status TEXT NOT NULL,
            jobs_found INTEGER NOT NULL,
            jobs_new INTEGER NOT NULL,
            jobs_updated INTEGER NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            fingerprint TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            company_name TEXT NOT NULL,
            company_initials TEXT NOT NULL,
            location TEXT NOT NULL,
            country TEXT NOT NULL,
            work_style TEXT NOT NULL,
            employment_type TEXT NOT NULL,
            experience_level TEXT NOT NULL,
            salary_min_jpy INTEGER,
            salary_max_jpy INTEGER,
            salary_display TEXT NOT NULL,
            language_primary TEXT NOT NULL,
            jlpt_requirement TEXT NOT NULL,
            english_requirement TEXT NOT NULL,
            new_grad_eligible INTEGER NOT NULL,
            international_friendly INTEGER NOT NULL,
            visa_sponsorship TEXT NOT NULL,
            description_en TEXT NOT NULL,
            description_ja TEXT NOT NULL,
            responsibilities_json TEXT NOT NULL,
            required_skills_json TEXT NOT NULL,
            preferred_skills_json TEXT NOT NULL,
            education_requirement TEXT NOT NULL,
            experience_requirement TEXT NOT NULL,
            application_stages_json TEXT NOT NULL,
            requirements_json TEXT NOT NULL,
            ats_type TEXT NOT NULL,
            automation_compatibility TEXT NOT NULL,
            source_name TEXT NOT NULL,
            original_url TEXT NOT NULL,
            posting_date TEXT NOT NULL,
            deadline_date TEXT,
            last_verified_at TEXT NOT NULL,
            status TEXT NOT NULL,
            ai_analyzed INTEGER NOT NULL DEFAULT 0,
            is_demo_data INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS job_matches (
            job_id TEXT PRIMARY KEY,
            overall_score INTEGER NOT NULL,
            eligibility_status TEXT NOT NULL,
            category_scores_json TEXT NOT NULL,
            eligibility_checks_json TEXT NOT NULL,
            strengths_json TEXT NOT NULL,
            skill_gaps_json TEXT NOT NULL,
            explanation TEXT NOT NULL,
            calculated_at TEXT NOT NULL,
            FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS saved_jobs (
            job_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY,
            job_id TEXT UNIQUE NOT NULL,
            company_name TEXT NOT NULL,
            job_title TEXT NOT NULL,
            original_url TEXT NOT NULL,
            status TEXT NOT NULL,
            application_method TEXT NOT NULL,
            adapter_name TEXT NOT NULL,
            mode TEXT NOT NULL,
            confirmation_reference TEXT NOT NULL,
            manual_instructions_json TEXT NOT NULL,
            missing_fields_json TEXT NOT NULL,
            documents_json TEXT NOT NULL,
            answers_json TEXT NOT NULL,
            notes TEXT NOT NULL,
            applied_at TEXT,
            interview_date TEXT,
            deadline_date TEXT,
            is_demo_data INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS application_events (
            id TEXT PRIMARY KEY,
            application_id TEXT,
            event_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS automation_state (
            id TEXT PRIMARY KEY,
            state TEXT NOT NULL,
            current_task TEXT NOT NULL,
            adapter_name TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            link_target TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS system_settings (
            id TEXT PRIMARY KEY,
            data_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )


def compute_fingerprint(company: str, title: str, location: str, url: str) -> str:
    norm = "|".join([
        re.sub(r"\s+", " ", company.strip().lower()),
        re.sub(r"\s+", " ", title.strip().lower()),
        re.sub(r"\s+", " ", location.strip().lower()),
        urlparse(url.strip()).path.rstrip("/").lower(),
    ])
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]


def _jlpt_rank(val: str) -> int | None:
    low = (val or "").strip().lower()
    for token, rank in JLPT_RANK.items():
        if token in low:
            return rank
    return None


def _english_rank(val: str) -> int | None:
    low = (val or "").strip().lower()
    for token, rank in ENGLISH_RANK.items():
        if token in low:
            return rank
    return None


def evaluate_eligibility(profile: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, str]] = []

    edu_req = (job.get("education_requirement") or "").lower()
    educations = profile.get("educations") or []
    if not edu_req or "not specified" in edu_req or "any" in edu_req:
        checks.append({"criterion": "Education", "status": "meets", "detail": "No strict degree restriction specified."})
    elif educations:
        blob = " ".join(f"{e.get('degree','')} {e.get('major','')}".lower() for e in educations)
        stem_hit = any(k in blob for k in ["b.s", "b.e", "b.tech", "bachelor", "computer", "engineering", "ai", "data", "master", "electronics"])
        if any(k in edu_req for k in ["master", "ph.d", "修士", "博士"]):
            grad_hit = any(k in blob for k in ["master", "m.s", "m.tech", "ph.d"])
            checks.append({
                "criterion": "Education",
                "status": "meets" if grad_hit else "needs_verification",
                "detail": "Graduate degree verified." if grad_hit else f"Vacancy prefers {job['education_requirement']}; bachelor degree listed.",
            })
        else:
            checks.append({
                "criterion": "Education",
                "status": "meets" if stem_hit else "needs_verification",
                "detail": "Verified STEM / bachelor degree satisfies requirement." if stem_hit else f"Verify degree against {job['education_requirement']}.",
            })
    else:
        checks.append({"criterion": "Education", "status": "unknown", "detail": "Add education details in My Profile."})

    jp_req = job.get("jlpt_requirement") or "Unknown"
    req_r = _jlpt_rank(jp_req)
    jp_lang = next((l for l in (profile.get("languages") or []) if "japanese" in l.get("language", "").lower()), None)
    cand_r = _jlpt_rank((jp_lang.get("jlpt_level", "") if jp_lang else "") or (jp_lang.get("proficiency", "") if jp_lang else "")) or 0
    if req_r == 0 or jp_req.lower() in {"none", "not required"}:
        checks.append({"criterion": "Japanese Proficiency", "status": "meets", "detail": f"Job requirement: {jp_req}."})
    elif req_r is None or jp_req.lower() == "unknown":
        checks.append({"criterion": "Japanese Proficiency", "status": "needs_verification", "detail": "Japanese requirement is ambiguous in original posting."})
    elif cand_r >= req_r:
        checks.append({"criterion": "Japanese Proficiency", "status": "meets", "detail": f"Verified {jp_lang.get('jlpt_level','')} meets {jp_req}."})
    else:
        checks.append({"criterion": "Japanese Proficiency", "status": "does_not_meet", "detail": f"Requires {jp_req}; profile lists {(jp_lang.get('jlpt_level') if jp_lang else 'None') or 'None'}."})

    en_req = job.get("english_requirement") or "Unknown"
    en_rr = _english_rank(en_req)
    en_lang = next((l for l in (profile.get("languages") or []) if "english" in l.get("language", "").lower()), None)
    en_cr = _english_rank(en_lang.get("proficiency", "") if en_lang else "") or 0
    if not en_rr:
        checks.append({"criterion": "English Proficiency", "status": "meets", "detail": f"Requirement: {en_req}."})
    elif en_cr >= en_rr:
        checks.append({"criterion": "English Proficiency", "status": "meets", "detail": f"Verified {en_lang.get('proficiency','')} meets {en_req}."})
    else:
        checks.append({"criterion": "English Proficiency", "status": "needs_verification", "detail": f"Confirm English meets {en_req}."})

    needs_sponsor = bool(profile.get("requires_sponsorship", True))
    visa = (job.get("visa_sponsorship") or "unknown").lower()
    if not needs_sponsor:
        checks.append({"criterion": "Work Authorization", "status": "meets", "detail": "No sponsorship required per profile."})
    elif visa == "yes":
        checks.append({"criterion": "Work Authorization", "status": "meets", "detail": "Explicit visa sponsorship confirmed in job text."})
    elif visa == "no":
        checks.append({"criterion": "Work Authorization", "status": "does_not_meet", "detail": "Employer states sponsorship is unavailable."})
    else:
        checks.append({"criterion": "Work Authorization", "status": "needs_verification", "detail": "Sponsorship policy not explicitly stated."})

    cand_skills = {s.get("name", "").strip().lower() for s in (profile.get("skills") or [])}
    req_skills = [s.strip() for s in (job.get("required_skills") or []) if s.strip()]
    matched = [s for s in req_skills if s.lower() in cand_skills]
    if not req_skills:
        checks.append({"criterion": "Mandatory Skills", "status": "needs_verification", "detail": "Review original job requirements."})
    elif len(matched) / len(req_skills) >= 0.5:
        checks.append({"criterion": "Mandatory Skills", "status": "meets", "detail": f"Matches {len(matched)}/{len(req_skills)} required skills."})
    elif matched:
        checks.append({"criterion": "Mandatory Skills", "status": "needs_verification", "detail": f"Matches {len(matched)}/{len(req_skills)} required skills; review gaps."})
    else:
        checks.append({"criterion": "Mandatory Skills", "status": "does_not_meet", "detail": f"0/{len(req_skills)} required skills verified."})

    statuses = [c["status"] for c in checks]
    if "does_not_meet" in statuses:
        overall = "does_not_meet"
    elif "unknown" in statuses:
        overall = "unknown"
    elif "needs_verification" in statuses:
        overall = "needs_verification"
    else:
        overall = "meets"

    return {"eligibility_status": overall, "checks": checks}


def compute_match(profile: dict[str, Any], job: dict[str, Any], weights: dict[str, float]) -> dict[str, Any]:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    total_w = sum(max(0.0, float(v)) for v in w.values()) or 1.0
    nw = {k: max(0.0, float(v)) / total_w for k, v in w.items()}

    elig = evaluate_eligibility(profile, job)
    cand_skills = {s.get("name", "").strip().lower() for s in (profile.get("skills") or [])}
    req_skills = job.get("required_skills") or []
    pref_skills = job.get("preferred_skills") or []

    matched_req = [s for s in req_skills if s.lower() in cand_skills]
    missing_req = [s for s in req_skills if s.lower() not in cand_skills]
    matched_pref = [s for s in pref_skills if s.lower() in cand_skills]

    if req_skills:
        if pref_skills:
            tech_score = int(min(100, (len(matched_req) / len(req_skills)) * 82 + (len(matched_pref) / len(pref_skills)) * 18))
        else:
            tech_score = int(min(100, (len(matched_req) / len(req_skills)) * 100))
    else:
        tech_score = 65
    exp_list = profile.get("experiences") or []
    if job.get("new_grad_eligible") and profile.get("career_stage") == "new_graduate":
        exp_score = 94
    elif exp_list:
        exp_score = min(92, 62 + len(exp_list) * 12)
    else:
        exp_score = 50

    proj_blob = " ".join(f"{p.get('title','')} {p.get('description','')} {' '.join(p.get('technologies') or [])}".lower() for p in (profile.get("projects") or []))
    proj_hits = sum(1 for s in req_skills if s.lower() in proj_blob)
    proj_score = int(min(97, 48 + (proj_hits / max(1, len(req_skills))) * 49)) if (profile.get("projects") or []) else 45

    edu_c = next((c for c in elig["checks"] if c["criterion"] == "Education"), None)
    edu_score = 95 if edu_c and edu_c["status"] == "meets" else (72 if edu_c and edu_c["status"] == "needs_verification" else 42)

    jp_c = next((c for c in elig["checks"] if c["criterion"] == "Japanese Proficiency"), None)
    en_c = next((c for c in elig["checks"] if c["criterion"] == "English Proficiency"), None)
    lang_scores = [95 if c["status"] == "meets" else (68 if c["status"] == "needs_verification" else 28) for c in (jp_c, en_c) if c]
    lang_score = int(sum(lang_scores) / max(1, len(lang_scores)))

    desired = [t.lower() for t in (profile.get("preferences", {}).get("desired_titles") or [])]
    title_low = job.get("title", "").lower()
    career_score = 92 if any(t in title_low or any(tok in title_low for tok in t.split() if len(tok) > 2) for t in desired) else 62

    pref_locs = [l.lower() for l in (profile.get("preferred_jp_locations") or [])]
    loc_low = job.get("location", "").lower()
    loc_score = 96 if any(l in loc_low for l in pref_locs) or "remote" in job.get("work_style", "").lower() else 64

    cat = {
        "technical_skills": tech_score,
        "experience": exp_score,
        "project_relevance": proj_score,
        "education": edu_score,
        "language_proficiency": lang_score,
        "career_alignment": career_score,
        "location_preferences": loc_score,
    }
    overall = int(round(sum(cat[k] * nw[k] for k in cat)))

    strengths = []
    if matched_req:
        strengths.append(f"Matches required skills: {', '.join(matched_req[:5])}")
    if matched_pref:
        strengths.append(f"Covers preferred skills: {', '.join(matched_pref[:3])}")
    if job.get("new_grad_eligible") and profile.get("career_stage") == "new_graduate":
        strengths.append("Open to new graduates (新卒採用) aligned with your stage.")
    if job.get("visa_sponsorship") == "yes":
        strengths.append("Employer explicitly notes visa sponsorship availability.")

    gaps = [f"Skill gap: {s}" for s in missing_req[:4]]
    if jp_c and jp_c["status"] == "does_not_meet":
        gaps.insert(0, jp_c["detail"])
    visa_c = next((c for c in elig["checks"] if c["criterion"] == "Work Authorization"), None)
    if visa_c and visa_c["status"] == "needs_verification":
        gaps.append("Verify visa sponsorship policy with employer before submitting.")

    explanation = f"Weighted fit score {overall}/100 ({elig['eligibility_status'].replace('_', ' ')}). Technical skills ({tech_score}) and language fit ({lang_score}) drive this recommendation."
    if elig["eligibility_status"] == "does_not_meet":
        explanation += " A mandatory eligibility criterion did not pass and overrides the overall score."

    return {
        "overall_score": max(0, min(100, overall)),
        "eligibility_status": elig["eligibility_status"],
        "category_scores": cat,
        "eligibility_checks": elig["checks"],
        "strengths": strengths,
        "skill_gaps": gaps,
        "explanation": explanation,
    }


def extract_text_from_upload(file_name: str, content_b64: str) -> str:
    raw = base64.b64decode(content_b64) if content_b64 else b""
    low = file_name.lower()
    if low.endswith(".txt") or low.endswith(".md"):
        return raw.decode("utf-8", errors="replace")
    if low.endswith(".docx"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                root = ET.fromstring(zf.read("word/document.xml"))
            return " ".join(el.text for el in root.iter() if el.tag.endswith("}t") and el.text)
        except Exception as exc:
            return f"[DOCX parse fallback: {exc}] " + raw.decode("utf-8", errors="ignore")[:2000]
    if low.endswith(".pdf"):
        # Stdlib readable stream extraction fallback when PyMuPDF is unavailable
        decoded = raw.decode("latin-1", errors="ignore")
        chunks = re.findall(r"\(([^()]{3,120})\)", decoded)
        text = " ".join(c for c in chunks if re.search(r"[A-Za-z0-9]", c))
        return text[:6000] if text else "PDF uploaded successfully. Install PyMuPDF in production backend for full layout-aware extraction."
    return raw.decode("utf-8", errors="replace")[:4000]


def parse_resume_facts(text: str) -> dict[str, Any]:
    email_m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    phone_m = re.search(r"\+?\d[\d\s\-()]{7,18}\d", text)
    jlpt_m = re.search(r"\bJLPT\s*N[1-5]\b|\bN[1-5]\b", text, re.IGNORECASE)
    github_m = re.search(r"https?://github\.com/[\w.-]+", text, re.IGNORECASE)
    linkedin_m = re.search(r"https?://(?:www\.)?linkedin\.com/in/[\w.-]+", text, re.IGNORECASE)
    edu_m = re.findall(r"(B\.?Tech|B\.?S\.?|M\.?S\.?|Bachelor|Master)[^\n.]{0,60}", text, re.IGNORECASE)
    vocab = [
        "Python", "TypeScript", "JavaScript", "C++", "Rust", "Go", "Java", "SQL",
        "FastAPI", "React", "PyTorch", "TensorFlow", "Scikit-learn", "Docker",
        "Kubernetes", "AWS", "GCP", "Azure", "PostgreSQL", "Redis", "Celery",
        "Linux", "ROS2", "MQTT", "Embedded C", "ESP32", "Playwright", "NLP", "Computer Vision",
    ]
    low = text.lower()
    skills = [s for s in vocab if re.search(rf"(?<!\w){re.escape(s.lower())}(?!\w)", low)]
    return {
        "email": email_m.group(0) if email_m else "",
        "phone": phone_m.group(0).strip() if phone_m else "",
        "jlpt_level": jlpt_m.group(0).upper().replace("JLPT", "").strip() if jlpt_m else "",
        "github_url": github_m.group(0) if github_m else "",
        "linkedin_url": linkedin_m.group(0) if linkedin_m else "",
        "education_mentions": edu_m[:3],
        "detected_skills": skills,
        "verification_required": True,
        "char_count": len(text),
    }


def select_adapter(ats_type: str, original_url: str) -> dict[str, Any]:
    url_low = original_url.lower()
    if ats_type == "greenhouse" or "greenhouse.io" in url_low:
        return {"name": "GreenhouseAdapter", "method": "browser_assisted", "supported": True}
    if ats_type == "lever" or "lever.co" in url_low:
        return {"name": "LeverAdapter", "method": "browser_assisted", "supported": True}
    if ats_type == "workday" or "myworkdayjobs.com" in url_low:
        return {"name": "WorkdayAdapter", "method": "manual_handoff", "supported": False}
    if ats_type == "japanese_recruitment" or any(d in url_low for d in ("wantedly", "green-japan", "rikunabi", "mynavi", "herp.careers")):
        return {"name": "JapaneseRecruitmentAdapter", "method": "manual_handoff", "supported": False}
    return {"name": "ManualHandoffAdapter", "method": "manual_handoff", "supported": False}


def seed_demo_data(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) FROM candidate_profile").fetchone()[0] > 0:
        return

    ts = now_iso()
    demo_profile = {
        "id": "default-candidate",
        "full_name": "Arjun Nair",
        "email": "arjun.nair@demo.kageronex.local",
        "phone": "+81 90-0000-0142",
        "country": "India",
        "current_location": "Bengaluru (Relocating to Tokyo)",
        "headline": "AI & Embedded Systems Graduate · Python, PyTorch, FastAPI, ESP32 · JLPT N2",
        "portfolio_url": "https://arjunnair-demo.dev",
        "linkedin_url": "https://linkedin.com/in/arjunnair-demo",
        "github_url": "https://github.com/arjunnair-demo",
        "nationality": "Indian",
        "work_authorization": "Requires Engineer/Specialist in Humanities/International Services visa",
        "visa_status": "Student / Overseas Graduate",
        "requires_sponsorship": True,
        "willing_to_relocate": True,
        "preferred_jp_locations": ["Tokyo", "Yokohama", "Osaka", "Fukuoka", "Remote"],
        "career_stage": "new_graduate",
        "is_demo_data": True,
        "verified_fields": ["full_name", "email", "educations", "skills", "languages", "projects"],
        "educations": [
            {
                "id": "edu-1",
                "institution": "National Institute of Technology",
                "degree": "B.Tech",
                "major": "Artificial Intelligence & Data Science",
                "start_date": "2022-08",
                "graduation_date": "2026-05",
                "gpa_or_percentage": "8.7 / 10.0",
                "verified": True,
            }
        ],
        "experiences": [
            {
                "id": "exp-1",
                "company": "Kuroshio Robotics Lab (Demo)",
                "position": "Machine Learning Intern",
                "start_date": "2025-05",
                "end_date": "2025-10",
                "responsibilities": "Built PyTorch vision pipelines and FastAPI inference endpoints deployed via Docker.",
                "achievements": "Reduced inference latency by 34% on edge Linux devices.",
                "technologies": ["Python", "PyTorch", "FastAPI", "Docker", "Linux"],
                "verified": True,
            }
        ],
        "skills": [
            {"id": "sk-1", "category": "Programming Languages", "name": "Python", "proficiency": "advanced", "years": 3.0, "verified": True},
            {"id": "sk-2", "category": "Programming Languages", "name": "C++", "proficiency": "intermediate", "years": 1.5, "verified": True},
            {"id": "sk-3", "category": "Programming Languages", "name": "SQL", "proficiency": "intermediate", "years": 2.0, "verified": True},
            {"id": "sk-4", "category": "Frameworks", "name": "FastAPI", "proficiency": "advanced", "years": 2.0, "verified": True},
            {"id": "sk-5", "category": "AI / ML", "name": "PyTorch", "proficiency": "advanced", "years": 2.0, "verified": True},
            {"id": "sk-6", "category": "AI / ML", "name": "Scikit-learn", "proficiency": "intermediate", "years": 2.0, "verified": True},
            {"id": "sk-7", "category": "Databases", "name": "PostgreSQL", "proficiency": "intermediate", "years": 1.5, "verified": True},
            {"id": "sk-8", "category": "DevOps", "name": "Docker", "proficiency": "intermediate", "years": 1.5, "verified": True},
            {"id": "sk-9", "category": "IoT & Embedded", "name": "ESP32", "proficiency": "intermediate", "years": 1.5, "verified": True},
            {"id": "sk-10", "category": "IoT & Embedded", "name": "MQTT", "proficiency": "intermediate", "years": 1.0, "verified": True},
            {"id": "sk-11", "category": "Cloud", "name": "AWS", "proficiency": "foundational", "years": 1.0, "verified": True},
            {"id": "sk-12", "category": "DevOps", "name": "Linux", "proficiency": "intermediate", "years": 2.5, "verified": True},
        ],
        "projects": [
            {
                "id": "pr-1",
                "title": "JP-JobNLP Bilingual Requirement Extractor",
                "description": "Structured pipeline translating Japanese JD phrases (JLPT N2以上, 新卒採用) into verifiable criteria using Python and FastAPI.",
                "role": "Solo Developer",
                "technologies": ["Python", "FastAPI", "PyTorch", "PostgreSQL", "Docker"],
                "achievements": "Achieved 91% F1 score on 400 annotated Japanese tech postings.",
                "project_url": "https://github.com/arjunnair-demo/jp-jobnlp",
                "verified": True,
            },
            {
                "id": "pr-2",
                "title": "Edge Telemetry Monitor for Smart Factory",
                "description": "ESP32 microcontroller firmware publishing vibration anomalies over MQTT to a FastAPI ingestion worker.",
                "role": "Embedded & Backend Lead",
                "technologies": ["ESP32", "C++", "MQTT", "Python", "Linux"],
                "achievements": "Detected synthetic bearing faults with 94% precision in lab tests.",
                "project_url": "https://github.com/arjunnair-demo/edge-telemetry",
                "verified": True,
            },
        ],
        "languages": [
            {"id": "lg-1", "language": "Japanese", "proficiency": "Business conversational", "certification": "JLPT N2", "jlpt_level": "N2", "verified": True},
            {"id": "lg-2", "language": "English", "proficiency": "Fluent", "certification": "IELTS 8.0", "jlpt_level": "", "verified": True},
        ],
        "answers": [
            {
                "id": "ans-1",
                "question_key": "why_japan",
                "question_text": "Why do you want to build your engineering career in Japan?",
                "answer_text": "I am drawn to Japan's rigor in AI-enabled manufacturing, robotics, and reliable software engineering. With JLPT N2 proficiency and hands-on Python/embedded projects, I want to contribute directly to bilingual engineering teams in Tokyo.",
                "language": "en",
                "verified": True,
                "is_sensitive": False,
            },
            {
                "id": "ans-2",
                "question_key": "why_japan_ja",
                "question_text": "日本でキャリアを築きたい理由を教えてください。",
                "answer_text": "日本の高品質なモノづくりとAI・組込み技術の発展に強く惹かれています。JLPT N2の日本語力とPython・FastAPI・IoT開発の経験を活かし、国内外をつなぐエンジニアとして貢献したいと考えています。",
                "language": "ja",
                "verified": True,
                "is_sensitive": False,
            },
            {
                "id": "ans-3",
                "question_key": "relocation_timeline",
                "question_text": "When are you available to relocate to Japan?",
                "answer_text": "Available starting July 2026 following graduation and visa issuance.",
                "language": "en",
                "verified": True,
                "is_sensitive": False,
            },
        ],
        "preferences": {
            "desired_titles": ["AI Engineer", "Machine Learning Engineer", "Software Engineer", "Data Scientist", "IoT Engineer", "Embedded Systems Engineer"],
            "industries": ["Artificial Intelligence", "Robotics", "Mobility", "Enterprise SaaS", "Smart Manufacturing"],
            "preferred_companies": ["Sakura AI Labs (Demo)", "Hinata Robotics (Demo)", "Aoyama Cloud (Demo)"],
            "excluded_companies": [],
            "locations": ["Tokyo", "Yokohama", "Osaka", "Fukuoka"],
            "min_salary_jpy": 4500000,
            "employment_types": ["Full-time"],
            "work_styles": ["hybrid", "remote"],
            "max_jlpt_required": "N2",
            "scoring_weights": DEFAULT_WEIGHTS,
        },
    }
    conn.execute("INSERT INTO candidate_profile (id, data_json, updated_at) VALUES (?, ?, ?)", ("default-candidate", json.dumps(demo_profile, ensure_ascii=False), ts))

    demo_settings = {
        "application_mode": "review_before_submission",
        "max_applications_per_day": 5,
        "min_fit_score": 65,
        "preferred_language": "en",
        "auto_analyze_discovered": True,
        "notify_new_matches": True,
        "notify_deadlines": True,
        "demo_mode_banner": True,
        "scoring_weights": DEFAULT_WEIGHTS,
        "integrations": {
            "postgres": "unconfigured_in_preview",
            "redis_celery": "unconfigured_in_preview",
            "playwright": "unconfigured_in_preview",
            "azure_blob": "local_fallback_active",
        },
    }
    conn.execute("INSERT INTO system_settings (id, data_json, updated_at) VALUES (?, ?, ?)", ("global", json.dumps(demo_settings), ts))
    conn.execute("INSERT INTO automation_state (id, state, current_task, adapter_name, updated_at) VALUES (?, ?, ?, ?, ?)", ("main", "idle", "Waiting for next One-Click Apply or discovery schedule.", "ManualHandoffAdapter", ts))

    demo_docs = [
        ("doc-1", "Arjun Nair — Master Resume (EN, v2)", "resume", "en", "arjun_nair_resume_en_v2.pdf", "application/pdf", 184320, 2, "verified",
         {"detected_skills": ["Python", "FastAPI", "PyTorch", "PostgreSQL", "Docker", "ESP32", "MQTT"], "jlpt_level": "N2", "verification_required": False},
         "B.Tech AI & Data Science · Machine Learning Intern at Kuroshio Robotics Lab · Built JP-JobNLP (91% F1) and ESP32 Edge Telemetry Monitor · JLPT N2 certified.", None, ts),
        ("doc-2", "Arjun Nair — 履歴書・職務経歴書ドラフト (JA, v1)", "resume", "ja", "arjun_nair_rirekisho_ja_v1.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", 96256, 1, "verified",
         {"detected_skills": ["Python", "FastAPI", "PyTorch", "Docker", "Linux"], "jlpt_level": "N2", "verification_required": False},
         "学歴：国立工科大学 AI・データサイエンス専攻（2026年5月卒業予定）。資格：JLPT N2。実務経験：Kuroshio Robotics Lab 機械学習インターン。", None, ts),
        ("doc-3", "JLPT N2 Certificate (Demo Copy)", "certificate", "ja", "jlpt_n2_certificate_demo.pdf", "application/pdf", 241120, 1, "verified",
         {"jlpt_level": "N2", "verification_required": False}, "Japanese-Language Proficiency Test Level N2 verified certificate placeholder for demonstration mode.", None, ts),
    ]
    for d in demo_docs:
        conn.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7], d[8], json.dumps(d[9], ensure_ascii=False), d[10], d[11], d[12]))

    demo_sources = [
        ("src-1", "Sakura AI Labs (Demo)", "https://example.com/sakura-ai", "https://boards.greenhouse.io/sakura-ai-demo", "greenhouse", "ATS API", "Greenhouse Job Board API", 360, "demo_ready", ts, ts, 0, ""),
        ("src-2", "Hinata Robotics (Demo)", "https://example.com/hinata", "https://jobs.lever.co/hinata-robotics-demo", "lever", "ATS API", "Lever Postings API", 360, "demo_ready", ts, ts, 0, ""),
        ("src-3", "Aoyama Cloud Systems (Demo)", "https://example.com/aoyama", "https://careers.example.com/aoyama-cloud", "custom", "Career Page", "Structured JobPosting JSON-LD", 720, "unconfigured", ts, None, 0, "Live HTTP crawling disabled in demo sandbox."),
        ("src-4", "Kansai Mobility Corp (Demo)", "https://example.com/kansai", "https://kansai.myworkdayjobs.com/en-US/careers", "workday", "Enterprise ATS", "Manual Handoff (MFA portal)", 720, "manual_only", ts, ts, 0, ""),
        ("src-5", "Minato Tech Recruiting (Demo)", "https://example.com/minato", "https://herp.careers/v1/minato-demo", "japanese_recruitment", "Recruitment Portal", "Manual Handoff (JP portal)", 1440, "manual_only", ts, ts, 0, ""),
    ]
    for s in demo_sources:
        conn.execute("INSERT INTO job_sources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", s)

    demo_jobs = [
        {
            "id": "job-1",
            "title": "AI Engineer — Bilingual NLP & LLM Systems (New Grad)",
            "company_name": "Sakura AI Labs (Demo)",
            "company_initials": "SA",
            "location": "Shibuya, Tokyo",
            "country": "Japan",
            "work_style": "hybrid",
            "employment_type": "Full-time",
            "experience_level": "New Graduate",
            "salary_min_jpy": 5400000,
            "salary_max_jpy": 6800000,
            "salary_display": "¥5.4M – ¥6.8M / yr",
            "language_primary": "Japanese / English",
            "jlpt_requirement": "N2",
            "english_requirement": "Business",
            "new_grad_eligible": True,
            "international_friendly": True,
            "visa_sponsorship": "yes",
            "description_en": "Join our applied AI team in Shibuya developing bilingual document intelligence APIs. We welcome international 2026 graduates (新卒採用) with strong Python and PyTorch fundamentals. Full visa sponsorship and relocation support provided.",
            "description_ja": "渋谷の応用AIチームにて、日英バイリンガル文書解析APIの開発を担当いただきます。2026年新卒採用・海外大学卒歓迎。必須要件：Python経験、PyTorchまたは機械学習フレームワーク経験、JLPT N2以上、理工系学部卒。ビザ取得支援および引越しサポートあり。",
            "responsibilities": [
                "Design FastAPI inference services for Japanese/English NLP pipelines.",
                "Evaluate structured JSON extraction accuracy across enterprise documents.",
                "Collaborate with product researchers to deploy containerized models on AWS.",
            ],
            "required_skills": ["Python", "PyTorch", "FastAPI", "Docker", "PostgreSQL"],
            "preferred_skills": ["AWS", "Linux", "SQL"],
            "education_requirement": "Bachelor's degree in STEM / 理工系学部卒",
            "experience_requirement": "New Graduate welcome (internship or research projects valued)",
            "application_stages": ["Resume Screening", "Take-home ML Task", "Technical Interview", "Final Culture Fit"],
            "requirements": [
                {"requirement_type": "language", "classification": "mandatory", "extracted_requirement": "JLPT N2 or higher", "original_text": "JLPT N2以上", "supporting_evidence": "Listed under 必須要件", "confidence": 0.98},
                {"requirement_type": "skill", "classification": "mandatory", "extracted_requirement": "Hands-on Python development", "original_text": "Python経験", "supporting_evidence": "Listed under 必須要件", "confidence": 0.97},
                {"requirement_type": "education", "classification": "mandatory", "extracted_requirement": "STEM Bachelor's degree", "original_text": "理工系学部卒", "supporting_evidence": "Listed under 必須要件", "confidence": 0.95},
                {"requirement_type": "visa", "classification": "preferred", "extracted_requirement": "Visa sponsorship & relocation provided", "original_text": "ビザ取得支援および引越しサポートあり", "supporting_evidence": "Explicit benefits paragraph", "confidence": 0.96},
            ],
            "ats_type": "greenhouse",
            "automation_compatibility": "browser_assisted",
            "source_name": "Greenhouse Job Board API (Demo)",
            "original_url": "https://boards.greenhouse.io/sakura-ai-demo/jobs/1001",
            "posting_date": today_plus(-2),
            "deadline_date": today_plus(18),
            "status": "open",
            "ai_analyzed": 1,
        },
        {
            "id": "job-2",
            "title": "Machine Learning Engineer — Edge Perception",
            "company_name": "Hinata Robotics (Demo)",
            "company_initials": "HR",
            "location": "Minato, Tokyo",
            "country": "Japan",
            "work_style": "hybrid",
            "employment_type": "Full-time",
            "experience_level": "New Graduate",
            "salary_min_jpy": 5200000,
            "salary_max_jpy": 6500000,
            "salary_display": "¥5.2M – ¥6.5M / yr",
            "language_primary": "English / Japanese",
            "jlpt_requirement": "N3",
            "english_requirement": "Business",
            "new_grad_eligible": True,
            "international_friendly": True,
            "visa_sponsorship": "yes",
            "description_en": "Build real-time perception models for autonomous warehouse robots. English is the engineering working language; conversational Japanese (N3+) helps with factory floor testing. Sponsorship available for qualified overseas engineers.",
            "description_ja": "自律搬送ロボット向けエッジ認識モデルの開発。開発言語は英語中心ですが、現場テストのためJLPT N3程度の日本語があると尚可。Python経験・Linux・C++の基礎知識をお持ちの新卒・第二新卒の方歓迎。",
            "responsibilities": [
                "Optimize PyTorch object detection models for Linux edge compute.",
                "Maintain reproducible evaluation pipelines using Docker and Python.",
                "Partner with embedded engineers on sensor calibration and MQTT telemetry.",
            ],
            "required_skills": ["Python", "PyTorch", "C++", "Linux"],
            "preferred_skills": ["Docker", "MQTT", "ROS2"],
            "education_requirement": "Bachelor's in Computer Science, AI, or Engineering",
            "experience_requirement": "0–2 years (新卒採用・未経験歓迎枠あり)",
            "application_stages": ["Application Review", "Coding Screen", "Systems Interview", "Offer"],
            "requirements": [
                {"requirement_type": "skill", "classification": "mandatory", "extracted_requirement": "Python & C++ familiarity", "original_text": "Python経験・Linux・C++の基礎知識", "supporting_evidence": "Required qualifications", "confidence": 0.94},
                {"requirement_type": "language", "classification": "preferred", "extracted_requirement": "JLPT N3 conversational Japanese", "original_text": "JLPT N3程度の日本語があると尚可", "supporting_evidence": "Phrased as 尚可 (nice to have)", "confidence": 0.92},
                {"requirement_type": "visa", "classification": "preferred", "extracted_requirement": "Visa sponsorship available", "original_text": "Sponsorship available for qualified overseas engineers", "supporting_evidence": "English summary", "confidence": 0.95},
            ],
            "ats_type": "lever",
            "automation_compatibility": "browser_assisted",
            "source_name": "Lever Postings API (Demo)",
            "original_url": "https://jobs.lever.co/hinata-robotics-demo/2002",
            "posting_date": today_plus(-1),
            "deadline_date": today_plus(24),
            "status": "open",
            "ai_analyzed": 1,
        },
        {
            "id": "job-3",
            "title": "IoT & Embedded Systems Engineer (ESP32 / Telemetry)",
            "company_name": "Kansai Mobility Corp (Demo)",
            "company_initials": "KM",
            "location": "Osaka",
            "country": "Japan",
            "work_style": "onsite",
            "employment_type": "Full-time",
            "experience_level": "New Graduate",
            "salary_min_jpy": 4600000,
            "salary_max_jpy": 5800000,
            "salary_display": "¥4.6M – ¥5.8M / yr",
            "language_primary": "Japanese",
            "jlpt_requirement": "N2",
            "english_requirement": "Conversational",
            "new_grad_eligible": True,
            "international_friendly": True,
            "visa_sponsorship": "yes",
            "description_en": "Develop connected-vehicle sensor nodes and MQTT ingestion backends. Strong fit for graduates combining C++ firmware, ESP32, and Python diagnostics. Applications use Workday (account login required).",
            "description_ja": "コネクテッドモビリティ向けセンサー端末およびMQTTデータ収集基盤の開発。理工系学部卒・新卒採用対象。JLPT N2以上、C++またはESP32を用いた開発経験、Python経験。",
            "responsibilities": [
                "Write reliable firmware on ESP32 / Linux gateway targets.",
                "Transmit encrypted telemetry via MQTT to cloud ingestion services.",
                "Automate hardware-in-the-loop regression tests in Python.",
            ],
            "required_skills": ["C++", "ESP32", "MQTT", "Python", "Linux"],
            "preferred_skills": ["Docker", "SQL", "AWS"],
            "education_requirement": "STEM Bachelor's / 理工系学部卒",
            "experience_requirement": "New Graduate (未経験歓迎 — training provided)",
            "application_stages": ["Workday Submission", "Aptitude Test (SPI)", "Technical Panel", "Executive Interview"],
            "requirements": [
                {"requirement_type": "language", "classification": "mandatory", "extracted_requirement": "JLPT N2 or higher", "original_text": "JLPT N2以上", "supporting_evidence": "Required section", "confidence": 0.97},
                {"requirement_type": "education", "classification": "mandatory", "extracted_requirement": "STEM graduate", "original_text": "理工系学部卒", "supporting_evidence": "New grad track", "confidence": 0.96},
            ],
            "ats_type": "workday",
            "automation_compatibility": "manual",
            "source_name": "Workday Portal (Demo)",
            "original_url": "https://kansai.myworkdayjobs.com/en-US/careers/job/3003",
            "posting_date": today_plus(-4),
            "deadline_date": today_plus(12),
            "status": "open",
            "ai_analyzed": 1,
        },
        {
            "id": "job-4",
            "title": "Software Engineer — Python Backend & Data APIs",
            "company_name": "Aoyama Cloud Systems (Demo)",
            "company_initials": "AC",
            "location": "Remote (Japan)",
            "country": "Japan",
            "work_style": "remote",
            "employment_type": "Full-time",
            "experience_level": "Junior / Early Career",
            "salary_min_jpy": 5000000,
            "salary_max_jpy": 6400000,
            "salary_display": "¥5.0M – ¥6.4M / yr",
            "language_primary": "English / Japanese",
            "jlpt_requirement": "None",
            "english_requirement": "Business",
            "new_grad_eligible": True,
            "international_friendly": True,
            "visa_sponsorship": "yes",
            "description_en": "Build scalable FastAPI microservices backed by PostgreSQL and Docker. Full remote within Japan with visa sponsorship for overseas hires.",
            "description_ja": "FastAPIおよびPostgreSQLを用いたクラウドAPI基盤の開発。フルリモート勤務可。英語での技術コミュニケーションが可能であれば日本語不問。",
            "responsibilities": [
                "Ship documented FastAPI endpoints with Pydantic v2 validation.",
                "Optimize PostgreSQL queries and schema migrations.",
                "Collaborate across distributed product squads in Tokyo and Fukuoka.",
            ],
            "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "SQL"],
            "preferred_skills": ["AWS", "Redis", "TypeScript"],
            "education_requirement": "Bachelor's degree or equivalent portfolio",
            "experience_requirement": "0–2 years (新卒・既卒歓迎)",
            "application_stages": ["Resume Check", "Pair Programming", "System Design", "Final Chat"],
            "requirements": [
                {"requirement_type": "language", "classification": "mandatory", "extracted_requirement": "No Japanese required", "original_text": "日本語不問", "supporting_evidence": "Language clause", "confidence": 0.96},
                {"requirement_type": "skill", "classification": "mandatory", "extracted_requirement": "Python API + PostgreSQL", "original_text": "FastAPIおよびPostgreSQLを用いた開発", "supporting_evidence": "Main stack", "confidence": 0.95},
            ],
            "ats_type": "greenhouse",
            "automation_compatibility": "browser_assisted",
            "source_name": "Greenhouse Job Board API (Demo)",
            "original_url": "https://boards.greenhouse.io/aoyama-cloud-demo/jobs/4004",
            "posting_date": today_plus(-3),
            "deadline_date": today_plus(29),
            "status": "open",
            "ai_analyzed": 1,
        },
        {
            "id": "job-5",
            "title": "Data Scientist — Predictive Demand Forecasting",
            "company_name": "Yokohama Retail Analytics (Demo)",
            "company_initials": "YR",
            "location": "Yokohama",
            "country": "Japan",
            "work_style": "hybrid",
            "employment_type": "Full-time",
            "experience_level": "New Graduate",
            "salary_min_jpy": 4800000,
            "salary_max_jpy": 6000000,
            "salary_display": "¥4.8M – ¥6.0M / yr",
            "language_primary": "Japanese",
            "jlpt_requirement": "N2",
            "english_requirement": "Conversational",
            "new_grad_eligible": True,
            "international_friendly": True,
            "visa_sponsorship": "unknown",
            "description_en": "Develop statistical and ML forecasting pipelines for nationwide inventory planning. Sponsorship details are not explicitly stated and should be verified.",
            "description_ja": "全国店舗の需要予測モデル開発。必須：Python経験、SQL、Scikit-learnまたはPyTorchを用いた分析経験、JLPT N2以上。未経験歓迎の研修プログラムあり。海外在住者のビザ支援条件は面接時確認。",
            "responsibilities": [
                "Train and monitor Scikit-learn and PyTorch forecasting baselines.",
                "Query warehouse tables using SQL and PostgreSQL.",
                "Present weekly accuracy reports to Japanese business stakeholders.",
            ],
            "required_skills": ["Python", "SQL", "Scikit-learn", "PostgreSQL"],
            "preferred_skills": ["PyTorch", "Docker", "AWS"],
            "education_requirement": "Bachelor's in Data Science, Math, or STEM / 理工系学部卒",
            "experience_requirement": "New Graduate / 未経験歓迎",
            "application_stages": ["Entry Sheet", "Web Test", "Case Interview", "Final Interview"],
            "requirements": [
                {"requirement_type": "language", "classification": "mandatory", "extracted_requirement": "JLPT N2 required", "original_text": "JLPT N2以上", "supporting_evidence": "Requirements list", "confidence": 0.96},
                {"requirement_type": "visa", "classification": "uncertain", "extracted_requirement": "Visa sponsorship unconfirmed", "original_text": "ビザ支援条件は面接時確認", "supporting_evidence": "Ambiguous statement — flagged for verification", "confidence": 0.85},
            ],
            "ats_type": "japanese_recruitment",
            "automation_compatibility": "manual",
            "source_name": "HERP Careers Portal (Demo)",
            "original_url": "https://herp.careers/v1/minato-demo/jobs/5005",
            "posting_date": today_plus(-5),
            "deadline_date": today_plus(10),
            "status": "open",
            "ai_analyzed": 1,
        },
        {
            "id": "job-6",
            "title": "Senior LLM Research Scientist (N1 Business Japanese)",
            "company_name": "Chiyoda Finance AI (Demo)",
            "company_initials": "CF",
            "location": "Marunouchi, Tokyo",
            "country": "Japan",
            "work_style": "onsite",
            "employment_type": "Full-time",
            "experience_level": "Senior",
            "salary_min_jpy": 9500000,
            "salary_max_jpy": 13000000,
            "salary_display": "¥9.5M – ¥13.0M / yr",
            "language_primary": "Japanese",
            "jlpt_requirement": "N1",
            "english_requirement": "Business",
            "new_grad_eligible": False,
            "international_friendly": False,
            "visa_sponsorship": "no",
            "description_en": "Lead regulatory-compliant Japanese LLM fine-tuning for institutional banking. Requires JLPT N1, Master's/Ph.D., and existing Japanese work authorization.",
            "description_ja": "金融機関向け日本語LLMの研究開発リード。JLPT N1（ネイティブ相当）必須、修士・博士修了、日本国内での就労資格保有者のみ（ビザスポンサー不可）。",
            "responsibilities": [
                "Lead RLHF alignment experiments on Japanese financial corpora.",
                "Present compliance audits to executive risk committees in Japanese.",
            ],
            "required_skills": ["Python", "PyTorch", "Kubernetes", "Rust"],
            "preferred_skills": ["AWS", "PostgreSQL"],
            "education_requirement": "Master's or Ph.D. in CS/AI (修士・博士)",
            "experience_requirement": "5+ years industry research",
            "application_stages": ["Resume Screen", "Research Talk", "Risk Panel", "Offer"],
            "requirements": [
                {"requirement_type": "language", "classification": "mandatory", "extracted_requirement": "JLPT N1 mandatory", "original_text": "JLPT N1（ネイティブ相当）必須", "supporting_evidence": "Strict requirement", "confidence": 0.99},
                {"requirement_type": "visa", "classification": "mandatory", "extracted_requirement": "No visa sponsorship", "original_text": "ビザスポンサー不可", "supporting_evidence": "Explicit restriction", "confidence": 0.99},
            ],
            "ats_type": "custom",
            "automation_compatibility": "manual",
            "source_name": "Structured Career Page (Demo)",
            "original_url": "https://careers.example.com/chiyoda-ai/6006",
            "posting_date": today_plus(-6),
            "deadline_date": today_plus(7),
            "status": "open",
            "ai_analyzed": 1,
        },
        {
            "id": "job-7",
            "title": "Embedded Firmware Engineer — Autonomous Drones",
            "company_name": "Hakata AeroTech (Demo)",
            "company_initials": "HA",
            "location": "Fukuoka",
            "country": "Japan",
            "work_style": "hybrid",
            "employment_type": "Full-time",
            "experience_level": "New Graduate",
            "salary_min_jpy": 4500000,
            "salary_max_jpy": 5600000,
            "salary_display": "¥4.5M – ¥5.6M / yr",
            "language_primary": "Japanese / English",
            "jlpt_requirement": "N2",
            "english_requirement": "Conversational",
            "new_grad_eligible": True,
            "international_friendly": True,
            "visa_sponsorship": "yes",
            "description_en": "Develop flight-control telemetry firmware for inspection drones in Fukuoka. Strong mentorship for STEM new graduates.",
            "description_ja": "福岡本社での点検ドローン向け組込みファームウェア開発。新卒採用・理工系学部卒歓迎。JLPT N2以上、C++・Linux・MQTTの基礎経験。",
            "responsibilities": [
                "Maintain C++ telemetry loops and MAVLink/MQTT bridges.",
                "Build Python test harnesses for field validation.",
            ],
            "required_skills": ["C++", "Linux", "Python", "MQTT"],
            "preferred_skills": ["ESP32", "Docker"],
            "education_requirement": "STEM Bachelor's / 理工系学部卒",
            "experience_requirement": "New Graduate",
            "application_stages": ["Portfolio Review", "Technical Interview", "Final Interview"],
            "requirements": [
                {"requirement_type": "language", "classification": "mandatory", "extracted_requirement": "JLPT N2 or higher", "original_text": "JLPT N2以上", "supporting_evidence": "Required section", "confidence": 0.96},
            ],
            "ats_type": "lever",
            "automation_compatibility": "browser_assisted",
            "source_name": "Lever Postings API (Demo)",
            "original_url": "https://jobs.lever.co/hakata-aerotech-demo/7007",
            "posting_date": today_plus(-2),
            "deadline_date": today_plus(21),
            "status": "open",
            "ai_analyzed": 1,
        },
        {
            "id": "job-8",
            "title": "Junior Full-Stack Engineer (FastAPI / React)",
            "company_name": "Shinagawa FinOps (Demo)",
            "company_initials": "SF",
            "location": "Shinagawa, Tokyo",
            "country": "Japan",
            "work_style": "hybrid",
            "employment_type": "Full-time",
            "experience_level": "New Graduate",
            "salary_min_jpy": 4900000,
            "salary_max_jpy": 6100000,
            "salary_display": "¥4.9M – ¥6.1M / yr",
            "language_primary": "Japanese / English",
            "jlpt_requirement": "N2",
            "english_requirement": "Business",
            "new_grad_eligible": True,
            "international_friendly": True,
            "visa_sponsorship": "yes",
            "description_en": "Build cloud-spend dashboards with FastAPI, PostgreSQL, and React for Japanese enterprise teams. Welcomes international new graduates.",
            "description_ja": "クラウドコスト可視化SaaSのフルスタック開発。Python / FastAPI / PostgreSQL。JLPT N2以上、未経験歓迎のオンボーディングあり。",
            "responsibilities": [
                "Develop REST APIs using FastAPI and SQLAlchemy.",
                "Collaborate with frontend engineers on interactive React views.",
            ],
            "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
            "preferred_skills": ["TypeScript", "React", "AWS"],
            "education_requirement": "Bachelor's degree",
            "experience_requirement": "0–2 years / 未経験歓迎",
            "application_stages": ["Resume Review", "Live Coding", "Final Interview"],
            "requirements": [
                {"requirement_type": "skill", "classification": "mandatory", "extracted_requirement": "Python & FastAPI experience", "original_text": "Python / FastAPI / PostgreSQL", "supporting_evidence": "Tech stack", "confidence": 0.96},
            ],
            "ats_type": "greenhouse",
            "automation_compatibility": "browser_assisted",
            "source_name": "Greenhouse Job Board API (Demo)",
            "original_url": "https://boards.greenhouse.io/shinagawa-finops-demo/jobs/8008",
            "posting_date": today_plus(-1),
            "deadline_date": today_plus(15),
            "status": "open",
            "ai_analyzed": 1,
        },
    ]

    for j in demo_jobs:
        fp = compute_fingerprint(j["company_name"], j["title"], j["location"], j["original_url"])
        conn.execute(
            """INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                j["id"], fp, j["title"], j["company_name"], j["company_initials"],
                j["location"], j["country"], j["work_style"], j["employment_type"],
                j["experience_level"], j["salary_min_jpy"], j["salary_max_jpy"],
                j["salary_display"], j["language_primary"], j["jlpt_requirement"],
                j["english_requirement"], int(j["new_grad_eligible"]),
                int(j["international_friendly"]), j["visa_sponsorship"],
                j["description_en"], j["description_ja"],
                json.dumps(j["responsibilities"], ensure_ascii=False),
                json.dumps(j["required_skills"], ensure_ascii=False),
                json.dumps(j["preferred_skills"], ensure_ascii=False),
                j["education_requirement"], j["experience_requirement"],
                json.dumps(j["application_stages"], ensure_ascii=False),
                json.dumps(j["requirements"], ensure_ascii=False),
                j["ats_type"], j["automation_compatibility"], j["source_name"],
                j["original_url"], j["posting_date"], j["deadline_date"],
                ts, j["status"], j["ai_analyzed"], 1,
            ),
        )
        m = compute_match(demo_profile, j, DEFAULT_WEIGHTS)
        conn.execute(
            "INSERT INTO job_matches VALUES (?,?,?,?,?,?,?,?,?)",
            (
                j["id"], m["overall_score"], m["eligibility_status"],
                json.dumps(m["category_scores"]), json.dumps(m["eligibility_checks"]),
                json.dumps(m["strengths"], ensure_ascii=False),
                json.dumps(m["skill_gaps"], ensure_ascii=False),
                m["explanation"], ts,
            ),
        )

    conn.execute("INSERT INTO saved_jobs VALUES (?, ?)", ("job-1", ts))
    conn.execute("INSERT INTO saved_jobs VALUES (?, ?)", ("job-4", ts))
    conn.execute("INSERT INTO saved_jobs VALUES (?, ?)", ("job-7", ts))

    demo_apps = [
        ("app-1", "job-2", "Hinata Robotics (Demo)", "Machine Learning Engineer — Edge Perception",
         "https://jobs.lever.co/hinata-robotics-demo/2002", "interview", "browser_assisted", "LeverAdapter",
         "review_before_submission", "DEMO-LVR-2026-8841",
         [], [], [{"title": "Arjun Nair — Master Resume (EN, v2)", "role": "resume", "version": 2}],
         [{"question": "Why Japan?", "answer": demo_profile["answers"][0]["answer_text"]}],
         "Technical interview scheduled with Tokyo perception team (demonstration record).",
         today_plus(-5), today_plus(4) + "T10:00:00+09:00", today_plus(24), 1, ts, ts),
        ("app-2", "job-3", "Kansai Mobility Corp (Demo)", "IoT & Embedded Systems Engineer (ESP32 / Telemetry)",
         "https://kansai.myworkdayjobs.com/en-US/careers/job/3003", "manual_action_required", "manual_handoff", "WorkdayAdapter",
         "review_before_submission", "",
         [
             "Open the original Workday vacancy page.",
             "Sign in with your Workday candidate account (MFA cannot be automated).",
             "Upload the prepared tailored resume and cover letter.",
             "Paste verified answers and save the confirmation ID in KAGERO NEX.",
         ],
         ["Workday account sign-in", "SPI aptitude test scheduling"],
         [{"title": "Arjun Nair — Master Resume (EN, v2)", "role": "resume", "version": 2}],
         [{"question": "志望動機", "answer": demo_profile["answers"][1]["answer_text"]}],
         "Switched automatically to Manual Application Assistance because Workday enforces login/MFA.",
         None, None, today_plus(12), 1, ts, ts),
        ("app-3", "job-8", "Shinagawa FinOps (Demo)", "Junior Full-Stack Engineer (FastAPI / React)",
         "https://boards.greenhouse.io/shinagawa-finops-demo/jobs/8008", "confirmation_verified", "browser_assisted", "GreenhouseAdapter",
         "pre_authorized_submission", "DEMO-GH-2026-3910",
         [], [], [{"title": "Arjun Nair — Master Resume (EN, v2)", "role": "resume", "version": 2}],
         [{"question": "Relocation timeline?", "answer": demo_profile["answers"][2]["answer_text"]}],
         "Demonstration submission confirmation reference recorded.",
         today_plus(-2), None, today_plus(15), 1, ts, ts),
    ]
    for a in demo_apps:
        conn.execute(
            "INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9],
                json.dumps(a[10], ensure_ascii=False), json.dumps(a[11], ensure_ascii=False),
                json.dumps(a[12], ensure_ascii=False), json.dumps(a[13], ensure_ascii=False),
                a[14], a[15], a[16], a[17], a[18], a[19], a[20],
            ),
        )

    events = [
        ("ev-1", None, "job_discovered", "info", "[DEMO] Indexed 8 sample Japan tech vacancies across 5 sources.", ts),
        ("ev-2", None, "job_analyzed", "info", "[DEMO] Structured Japanese/English requirements extracted with evidence links.", ts),
        ("ev-3", "app-2", "manual_handoff", "warning", "[DEMO] Workday login/MFA detected for Kansai Mobility Corp; switched to Manual Application Assistance.", ts),
        ("ev-4", "app-3", "confirmation_verified", "success", "[DEMO] Confirmation signal DEMO-GH-2026-3910 recorded for Shinagawa FinOps.", ts),
        ("ev-5", "app-1", "interview_scheduled", "success", "[DEMO] Technical interview scheduled for Hinata Robotics in 4 days.", ts),
    ]
    for ev in events:
        conn.execute("INSERT INTO application_events VALUES (?,?,?,?,?,?)", ev)

    notifs = [
        ("nt-1", "strong_match", "Strong match: Sakura AI Labs (Demo)", "AI Engineer — Bilingual NLP matches your JLPT N2, Python, PyTorch, and FastAPI skills.", "recommended", 0, ts),
        ("nt-2", "manual_action", "Manual action required: Kansai Mobility Corp", "Workday requires account login/MFA. Open Manual Application Assistance to complete.", "applications", 0, ts),
        ("nt-3", "interview", "Upcoming interview: Hinata Robotics", "Technical perception screen scheduled in 4 days.", "applications", 0, ts),
        ("nt-4", "deadline", "Deadline approaching: Yokohama Retail Analytics", "Data Scientist vacancy closes in 10 days. Verify visa sponsorship policy.", "discover", 1, ts),
    ]
    for n in notifs:
        conn.execute("INSERT INTO notifications VALUES (?,?,?,?,?,?,?)", n)

    logs = [
        ("lg-1", "src-1", "Sakura AI Labs (Demo)", "demo_ok", 3, 1, 0, "[DEMO] Greenhouse board adapter simulated cleanly.", ts),
        ("lg-2", "src-2", "Hinata Robotics (Demo)", "demo_ok", 2, 1, 0, "[DEMO] Lever postings adapter simulated cleanly.", ts),
        ("lg-3", "src-3", "Aoyama Cloud Systems (Demo)", "unconfigured", 0, 0, 0, "External crawling disabled in preview sandbox.", ts),
    ]
    for l in logs:
        conn.execute("INSERT INTO source_sync_logs VALUES (?,?,?,?,?,?,?,?,?)", l)

    conn.commit()


def load_profile(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT data_json FROM candidate_profile WHERE id = 'default-candidate'").fetchone()
    return json.loads(row["data_json"]) if row else {}


def load_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT data_json FROM system_settings WHERE id = 'global'").fetchone()
    return json.loads(row["data_json"]) if row else {"scoring_weights": DEFAULT_WEIGHTS}


def hydrate_job(row: sqlite3.Row, match_row: sqlite3.Row | None, saved_set: set[str], app_map: dict[str, str]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "fingerprint": row["fingerprint"],
        "title": row["title"],
        "company_name": row["company_name"],
        "company_initials": row["company_initials"],
        "location": row["location"],
        "country": row["country"],
        "work_style": row["work_style"],
        "employment_type": row["employment_type"],
        "experience_level": row["experience_level"],
        "salary_min_jpy": row["salary_min_jpy"],
        "salary_max_jpy": row["salary_max_jpy"],
        "salary_display": row["salary_display"],
        "language_primary": row["language_primary"],
        "jlpt_requirement": row["jlpt_requirement"],
        "english_requirement": row["english_requirement"],
        "new_grad_eligible": bool(row["new_grad_eligible"]),
        "international_friendly": bool(row["international_friendly"]),
        "visa_sponsorship": row["visa_sponsorship"],
        "description_en": row["description_en"],
        "description_ja": row["description_ja"],
        "responsibilities": json.loads(row["responsibilities_json"]),
        "required_skills": json.loads(row["required_skills_json"]),
        "preferred_skills": json.loads(row["preferred_skills_json"]),
        "education_requirement": row["education_requirement"],
        "experience_requirement": row["experience_requirement"],
        "application_stages": json.loads(row["application_stages_json"]),
        "requirements": json.loads(row["requirements_json"]),
        "ats_type": row["ats_type"],
        "automation_compatibility": row["automation_compatibility"],
        "source_name": row["source_name"],
        "original_url": row["original_url"],
        "posting_date": row["posting_date"],
        "deadline_date": row["deadline_date"],
        "last_verified_at": row["last_verified_at"],
        "status": row["status"],
        "ai_analyzed": bool(row["ai_analyzed"]),
        "is_demo_data": bool(row["is_demo_data"]),
        "is_saved": row["id"] in saved_set,
        "application_id": app_map.get(row["id"]),
        "match": {
            "overall_score": match_row["overall_score"],
            "eligibility_status": match_row["eligibility_status"],
            "category_scores": json.loads(match_row["category_scores_json"]),
            "eligibility_checks": json.loads(match_row["eligibility_checks_json"]),
            "strengths": json.loads(match_row["strengths_json"]),
            "skill_gaps": json.loads(match_row["skill_gaps_json"]),
            "explanation": match_row["explanation"],
            "calculated_at": match_row["calculated_at"],
        } if match_row else None,
    }


def recalculate_all_matches(conn: sqlite3.Connection) -> None:
    profile = load_profile(conn)
    settings = load_settings(conn)
    weights = settings.get("scoring_weights", DEFAULT_WEIGHTS)
    ts = now_iso()
    rows = conn.execute("SELECT * FROM jobs").fetchall()
    for r in rows:
        job_dict = {
            "title": r["title"],
            "location": r["location"],
            "work_style": r["work_style"],
            "required_skills": json.loads(r["required_skills_json"]),
            "preferred_skills": json.loads(r["preferred_skills_json"]),
            "education_requirement": r["education_requirement"],
            "jlpt_requirement": r["jlpt_requirement"],
            "english_requirement": r["english_requirement"],
            "new_grad_eligible": bool(r["new_grad_eligible"]),
            "visa_sponsorship": r["visa_sponsorship"],
        }
        m = compute_match(profile, job_dict, weights)
        conn.execute(
            """INSERT OR REPLACE INTO job_matches
               (job_id, overall_score, eligibility_status, category_scores_json, eligibility_checks_json, strengths_json, skill_gaps_json, explanation, calculated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                r["id"], m["overall_score"], m["eligibility_status"],
                json.dumps(m["category_scores"]), json.dumps(m["eligibility_checks"]),
                json.dumps(m["strengths"], ensure_ascii=False), json.dumps(m["skill_gaps"], ensure_ascii=False),
                m["explanation"], ts,
            ),
        )
    conn.commit()


def compute_profile_completion(profile: dict[str, Any]) -> int:
    checks = [
        bool(profile.get("full_name")),
        bool(profile.get("email")),
        bool(profile.get("headline")),
        bool(profile.get("current_location")),
        bool(profile.get("nationality")),
        bool(profile.get("educations")),
        bool(profile.get("skills")),
        bool(profile.get("experiences")),
        bool(profile.get("projects")),
        bool(profile.get("languages")),
    ]
    return int(round(sum(1 for x in checks if x) / len(checks) * 100))


def list_all_jobs(conn: sqlite3.Connection, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    saved = {r["job_id"] for r in conn.execute("SELECT job_id FROM saved_jobs").fetchall()}
    app_map = {r["job_id"]: r["id"] for r in conn.execute("SELECT id, job_id FROM applications").fetchall()}
    match_map = {r["job_id"]: r for r in conn.execute("SELECT * FROM job_matches").fetchall()}
    rows = conn.execute("SELECT * FROM jobs").fetchall()
    jobs = [hydrate_job(r, match_map.get(r["id"]), saved, app_map) for r in rows]

    p = params or {}
    q = (p.get("q") or "").strip().lower()
    if q:
        jobs = [j for j in jobs if q in j["title"].lower() or q in j["company_name"].lower() or q in j["location"].lower() or any(q in s.lower() for s in j["required_skills"])]
    if p.get("location") and p["location"] != "all":
        loc = p["location"].lower()
        jobs = [j for j in jobs if loc in j["location"].lower()]
    if p.get("work_style") and p["work_style"] != "all":
        jobs = [j for j in jobs if j["work_style"].lower() == p["work_style"].lower()]
    if p.get("jlpt") and p["jlpt"] != "all":
        jobs = [j for j in jobs if j["jlpt_requirement"].lower() == p["jlpt"].lower()]
    if p.get("visa") and p["visa"] != "all":
        jobs = [j for j in jobs if j["visa_sponsorship"].lower() == p["visa"].lower()]
    if p.get("automation") and p["automation"] != "all":
        jobs = [j for j in jobs if j["automation_compatibility"].lower() == p["automation"].lower()]
    if p.get("new_grad") == "true":
        jobs = [j for j in jobs if j["new_grad_eligible"]]
    if p.get("saved_only") == "true":
        jobs = [j for j in jobs if j["is_saved"]]
    if p.get("experience_level") and p["experience_level"] != "all":
        jobs = [j for j in jobs if p["experience_level"].lower() in j["experience_level"].lower()]

    sort = p.get("sort") or "relevance"
    if sort == "latest":
        jobs.sort(key=lambda x: x["posting_date"] or "", reverse=True)
    elif sort == "deadline":
        jobs.sort(key=lambda x: x["deadline_date"] or "9999-12-31")
    elif sort == "fit":
        jobs.sort(key=lambda x: (x["match"]["overall_score"] if x["match"] else 0), reverse=True)
    else:
        elig_order = {"meets": 0, "needs_verification": 1, "unknown": 2, "does_not_meet": 3}
        jobs.sort(key=lambda x: (
            elig_order.get(x["match"]["eligibility_status"], 2) if x["match"] else 2,
            -(x["match"]["overall_score"] if x["match"] else 0),
        ))
    return jobs


def hydrate_app(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "job_id": row["job_id"],
        "company_name": row["company_name"],
        "job_title": row["job_title"],
        "original_url": row["original_url"],
        "status": row["status"],
        "application_method": row["application_method"],
        "adapter_name": row["adapter_name"],
        "mode": row["mode"],
        "confirmation_reference": row["confirmation_reference"],
        "manual_instructions": json.loads(row["manual_instructions_json"]),
        "missing_fields": json.loads(row["missing_fields_json"]),
        "documents": json.loads(row["documents_json"]),
        "answers": json.loads(row["answers_json"]),
        "notes": row["notes"],
        "applied_at": row["applied_at"],
        "interview_date": row["interview_date"],
        "deadline_date": row["deadline_date"],
        "is_demo_data": bool(row["is_demo_data"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def add_event(conn: sqlite3.Connection, app_id: str | None, event_type: str, severity: str, message: str) -> None:
    conn.execute(
        "INSERT INTO application_events VALUES (?,?,?,?,?,?)",
        (f"ev-{uuid.uuid4().hex[:8]}", app_id, event_type, severity, message, now_iso()),
    )


def add_notification(conn: sqlite3.Connection, category: str, title: str, message: str, link_target: str) -> None:
    conn.execute(
        "INSERT INTO notifications VALUES (?,?,?,?,?,?,?)",
        (f"nt-{uuid.uuid4().hex[:8]}", category, title, message, link_target, 0, now_iso()),
    )


def handle_action(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    conn = get_conn()
    try:
        init_schema(conn)
        seed_demo_data(conn)

        import sys as _sys
        from pathlib import Path as _Path
        _base = str(_Path(__file__).resolve().parent)
        if _base not in _sys.path:
            _sys.path.insert(0, _base)
        import runtime_extensions as _ext
        _ext_res = _ext.handle_extended_action(conn, action, payload, _sys.modules[__name__])
        if _ext_res is not None:
            return _ext_res

        if action == "dashboard":
            jobs = list_all_jobs(conn)
            apps = [hydrate_app(r) for r in conn.execute("SELECT * FROM applications ORDER BY updated_at DESC").fetchall()]
            events = [dict(r) for r in conn.execute("SELECT * FROM application_events ORDER BY created_at DESC LIMIT 12").fetchall()]
            sources = [dict(r) for r in conn.execute("SELECT * FROM job_sources").fetchall()]
            auto = dict(conn.execute("SELECT * FROM automation_state WHERE id = 'main'").fetchone())
            settings = load_settings(conn)
            profile = load_profile(conn)
            strong = [j for j in jobs if j["match"] and j["match"]["overall_score"] >= 75 and j["match"]["eligibility_status"] != "does_not_meet"]
            matching = [j for j in jobs if j["match"] and j["match"]["eligibility_status"] != "does_not_meet"]
            return {
                "demo_mode": True,
                "stats": {
                    "total_jobs": len(jobs),
                    "matching_jobs": len(matching),
                    "strong_matches": len(strong),
                    "saved_jobs": sum(1 for j in jobs if j["is_saved"]),
                    "submitted": sum(1 for a in apps if a["status"] in {"applied", "confirmation_verified", "under_review", "assessment_test", "interview", "offer"}),
                    "awaiting_action": sum(1 for a in apps if a["status"] in {"manual_action_required", "waiting_for_candidate", "ready_to_submit"}),
                    "interviews": sum(1 for a in apps if a["status"] == "interview"),
                    "offers": sum(1 for a in apps if a["status"] == "offer"),
                    "manual_applications": sum(1 for a in apps if a["application_method"] == "manual_handoff"),
                    "confirmed_submissions": sum(1 for a in apps if a["status"] == "confirmation_verified"),
                    "failed_applications": sum(1 for a in apps if a["status"] == "application_failed"),
                    "profile_completion": compute_profile_completion(profile),
                },
                "discovery": {
                    "today": 2,
                    "this_week": len(jobs),
                    "last_run": sources[0]["last_checked_at"] if sources else None,
                    "sources_total": len(sources),
                    "sources_healthy": sum(1 for s in sources if s["status"] in {"demo_ready", "manual_only"}),
                },
                "recommended_jobs": [j for j in jobs if j["match"] and j["match"]["eligibility_status"] != "does_not_meet"][:4],
                "upcoming_deadlines": sorted([j for j in jobs if j["deadline_date"]], key=lambda x: x["deadline_date"])[:4],
                "interviews": [a for a in apps if a["interview_date"]],
                "recent_activity": events,
                "automation_health": {
                    "state": auto["state"],
                    "current_task": auto["current_task"],
                    "discovery_service": "Demo Mode Ready",
                    "analysis_service": "Gemini Server Route",
                    "automation_service": "Playwright Unconfigured (Manual Assist Active)",
                    "database_service": "SQLite Local Preview (PostgreSQL Blueprint Ready)",
                    "last_sync": auto["updated_at"],
                },
                "settings_summary": {
                    "application_mode": settings.get("application_mode"),
                    "max_applications_per_day": settings.get("max_applications_per_day"),
                },
                "chart_data": [
                    {"name": "Discovered", "count": len(jobs)},
                    {"name": "Eligible", "count": len(matching)},
                    {"name": "Strong Fit", "count": len(strong)},
                    {"name": "Saved", "count": sum(1 for j in jobs if j["is_saved"])},
                    {"name": "In Flow", "count": len(apps)},
                ],
                "score_distribution": [
                    {"range": "85–100", "jobs": sum(1 for j in jobs if j["match"] and j["match"]["overall_score"] >= 85)},
                    {"range": "70–84", "jobs": sum(1 for j in jobs if j["match"] and 70 <= j["match"]["overall_score"] < 85)},
                    {"range": "55–69", "jobs": sum(1 for j in jobs if j["match"] and 55 <= j["match"]["overall_score"] < 70)},
                    {"range": "< 55", "jobs": sum(1 for j in jobs if j["match"] and j["match"]["overall_score"] < 55)},
                ],
            }

        if action == "get_profile":
            profile = load_profile(conn)
            return {"profile": profile, "completion_percent": compute_profile_completion(profile)}

        if action == "update_profile":
            current = load_profile(conn)
            updated = {**current, **payload.get("profile", {})}
            updated["id"] = "default-candidate"
            conn.execute("UPDATE candidate_profile SET data_json = ?, updated_at = ? WHERE id = 'default-candidate'", (json.dumps(updated, ensure_ascii=False), now_iso()))
            recalculate_all_matches(conn)
            add_event(conn, None, "profile_updated", "info", "Candidate profile updated and job matches recalculated.")
            conn.commit()
            return {"profile": updated, "completion_percent": compute_profile_completion(updated)}

        if action == "list_jobs":
            jobs = list_all_jobs(conn, payload.get("params"))
            page = max(1, int(payload.get("params", {}).get("page", 1)))
            page_size = max(1, min(50, int(payload.get("params", {}).get("page_size", 20))))
            start = (page - 1) * page_size
            return {"items": jobs[start:start + page_size], "total": len(jobs), "page": page, "page_size": page_size}

        if action == "get_job":
            jid = payload["job_id"]
            jobs = list_all_jobs(conn)
            found = next((j for j in jobs if j["id"] == jid), None)
            if not found:
                return {"error": "Job not found", "status_code": 404}
            return {"job": found}

        if action == "toggle_save_job":
            jid = payload["job_id"]
            exists = conn.execute("SELECT 1 FROM jobs WHERE id = ?", (jid,)).fetchone()
            if not exists:
                return {"error": "Job not found", "status_code": 404}
            if payload.get("save", True):
                conn.execute("INSERT OR IGNORE INTO saved_jobs VALUES (?, ?)", (jid, now_iso()))
            else:
                conn.execute("DELETE FROM saved_jobs WHERE job_id = ?", (jid,))
            conn.commit()
            return {"job_id": jid, "is_saved": bool(payload.get("save", True))}

        if action == "apply_analysis":
            jid = payload["job_id"]
            a = payload["analysis"]
            conn.execute(
                """UPDATE jobs SET
                    description_en = COALESCE(NULLIF(?, ''), description_en),
                    responsibilities_json = ?,
                    required_skills_json = ?,
                    preferred_skills_json = ?,
                    education_requirement = ?,
                    experience_requirement = ?,
                    jlpt_requirement = ?,
                    english_requirement = ?,
                    new_grad_eligible = ?,
                    international_friendly = ?,
                    visa_sponsorship = ?,
                    salary_display = ?,
                    application_stages_json = ?,
                    requirements_json = ?,
                    ai_analyzed = 1
                   WHERE id = ?""",
                (
                    a.get("english_summary", ""),
                    json.dumps(a.get("responsibilities", []), ensure_ascii=False),
                    json.dumps(a.get("required_skills", []), ensure_ascii=False),
                    json.dumps(a.get("preferred_skills", []), ensure_ascii=False),
                    a.get("education_requirement", "Not specified"),
                    a.get("experience_requirement", "Not specified"),
                    a.get("jlpt_requirement", "Unknown"),
                    a.get("english_requirement", "Unknown"),
                    int(bool(a.get("new_grad_eligible", False))),
                    int(bool(a.get("international_friendly", False))),
                    a.get("visa_sponsorship", "unknown"),
                    a.get("salary_display", "Not disclosed"),
                    json.dumps(a.get("application_stages", []), ensure_ascii=False),
                    json.dumps(a.get("requirements", []), ensure_ascii=False),
                    jid,
                ),
            )
            recalculate_all_matches(conn)
            add_event(conn, None, "job_analyzed", "info", f"AI analysis saved and match recalculated for {jid}.")
            conn.commit()
            return handle_action("get_job", {"job_id": jid})

        if action == "recalculate_match":
            recalculate_all_matches(conn)
            return handle_action("get_job", {"job_id": payload["job_id"]})

        if action == "list_sources":
            sources = [dict(r) for r in conn.execute("SELECT * FROM job_sources").fetchall()]
            logs = [dict(r) for r in conn.execute("SELECT * FROM source_sync_logs ORDER BY created_at DESC LIMIT 20").fetchall()]
            return {"sources": sources, "logs": logs}

        if action == "add_source":
            sid = f"src-{uuid.uuid4().hex[:8]}"
            conn.execute(
                "INSERT INTO job_sources VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    sid, payload["company_name"], payload.get("website", ""), payload["careers_url"],
                    payload["ats_type"], payload.get("source_category", "ATS API"),
                    payload.get("access_method", "Official API"),
                    int(payload.get("monitoring_interval_minutes", 360)),
                    "unconfigured", now_iso(), None, 0, "Credentials or live access not yet configured.",
                ),
            )
            add_event(conn, None, "source_registered", "info", f"Registered job source: {payload['company_name']}.")
            conn.commit()
            return {"id": sid, "status": "unconfigured"}

        if action == "run_discovery":
            ts = now_iso()
            # Adds a clearly labelled demo discovery record if not already present (deduplication check)
            candidate_new = {
                "id": "job-demo-new-1",
                "title": "AI Platform Engineer — Distributed Training (Demo Discovery)",
                "company_name": "Sakura AI Labs (Demo)",
                "company_initials": "SA",
                "location": "Shibuya, Tokyo",
                "country": "Japan",
                "work_style": "hybrid",
                "employment_type": "Full-time",
                "experience_level": "New Graduate",
                "salary_min_jpy": 5600000,
                "salary_max_jpy": 7200000,
                "salary_display": "¥5.6M – ¥7.2M / yr",
                "language_primary": "Japanese / English",
                "jlpt_requirement": "N2",
                "english_requirement": "Business",
                "new_grad_eligible": True,
                "international_friendly": True,
                "visa_sponsorship": "yes",
                "description_en": "Support distributed PyTorch training jobs and FastAPI model registry APIs. Full sponsorship and bilingual mentorship included.",
                "description_ja": "PyTorch分散学習基盤およびFastAPIモデルレジストリAPIの開発。JLPT N2以上、Python経験、Docker経験。",
                "responsibilities": ["Operate containerized training clusters.", "Build model evaluation REST APIs in FastAPI."],
                "required_skills": ["Python", "PyTorch", "Docker", "FastAPI", "Linux"],
                "preferred_skills": ["AWS", "Kubernetes", "PostgreSQL"],
                "education_requirement": "STEM Bachelor's / 理工系学部卒",
                "experience_requirement": "New Graduate / Early Career",
                "application_stages": ["Screening", "Technical Assessment", "Final Interview"],
                "requirements": [
                    {"requirement_type": "language", "classification": "mandatory", "extracted_requirement": "JLPT N2 or higher", "original_text": "JLPT N2以上", "supporting_evidence": "Demo JD", "confidence": 0.97}
                ],
                "ats_type": "greenhouse",
                "automation_compatibility": "browser_assisted",
                "source_name": "Greenhouse Job Board API (Demo)",
                "original_url": "https://boards.greenhouse.io/sakura-ai-demo/jobs/9009",
                "posting_date": today_plus(0),
                "deadline_date": today_plus(28),
                "status": "open",
                "ai_analyzed": 1,
            }
            fp = compute_fingerprint(candidate_new["company_name"], candidate_new["title"], candidate_new["location"], candidate_new["original_url"])
            existing = conn.execute("SELECT 1 FROM jobs WHERE fingerprint = ?", (fp,)).fetchone()
            jobs_new = 0
            if not existing:
                conn.execute(
                    "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        candidate_new["id"], fp, candidate_new["title"], candidate_new["company_name"],
                        candidate_new["company_initials"], candidate_new["location"], candidate_new["country"],
                        candidate_new["work_style"], candidate_new["employment_type"], candidate_new["experience_level"],
                        candidate_new["salary_min_jpy"], candidate_new["salary_max_jpy"], candidate_new["salary_display"],
                        candidate_new["language_primary"], candidate_new["jlpt_requirement"], candidate_new["english_requirement"],
                        1, 1, "yes", candidate_new["description_en"], candidate_new["description_ja"],
                        json.dumps(candidate_new["responsibilities"]), json.dumps(candidate_new["required_skills"]),
                        json.dumps(candidate_new["preferred_skills"]), candidate_new["education_requirement"],
                        candidate_new["experience_requirement"], json.dumps(candidate_new["application_stages"]),
                        json.dumps(candidate_new["requirements"]), candidate_new["ats_type"],
                        candidate_new["automation_compatibility"], candidate_new["source_name"],
                        candidate_new["original_url"], candidate_new["posting_date"], candidate_new["deadline_date"],
                        ts, "open", 1, 1,
                    ),
                )
                recalculate_all_matches(conn)
                jobs_new = 1
                add_notification(conn, "new_match", "New demo vacancy discovered", f"{candidate_new['title']} added from Sakura AI Labs (Demo).", "discover")

            conn.execute("UPDATE job_sources SET last_checked_at = ? WHERE status IN ('demo_ready', 'manual_only')", (ts,))
            conn.execute(
                "INSERT INTO source_sync_logs VALUES (?,?,?,?,?,?,?,?,?)",
                (f"lg-{uuid.uuid4().hex[:8]}", "src-1", "All Demo Sources", "demo_ok", 9, jobs_new, 0,
                 f"[DEMO] Deduplication checked 9 items; {jobs_new} new vacancy added. Live external ATS polling requires production FastAPI + Celery deployment.", ts),
            )
            add_event(conn, None, "discovery_run", "info", f"[DEMO] Discovery cycle finished ({jobs_new} new, duplicates skipped).")
            conn.commit()
            return {"status": "completed", "jobs_new": jobs_new, "duplicates_skipped": 9 - jobs_new, "demo_mode": True}

        if action == "list_documents":
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
            return {"items": [{
                "id": r["id"], "title": r["title"], "category": r["category"], "language": r["language"],
                "file_name": r["file_name"], "mime_type": r["mime_type"], "file_size_bytes": r["file_size_bytes"],
                "version": r["version"], "parsed_status": r["parsed_status"],
                "parsed_payload": json.loads(r["parsed_payload_json"]),
                "content_preview": r["content_preview"], "target_job_id": r["target_job_id"], "created_at": r["created_at"],
            } for r in rows]}

        if action == "upload_document":
            file_name = os.path.basename(payload["file_name"])
            text = payload.get("plain_text") or extract_text_from_upload(file_name, payload.get("content_base64", ""))
            parsed = parse_resume_facts(text)
            did = f"doc-{uuid.uuid4().hex[:8]}"
            ts = now_iso()
            conn.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    did, payload.get("title") or file_name, payload.get("category", "resume"),
                    payload.get("language", "en"), file_name, payload.get("mime_type", "text/plain"),
                    int(payload.get("file_size_bytes", len(text.encode("utf-8")))),
                    int(payload.get("version", 1)), "needs_verification",
                    json.dumps(parsed, ensure_ascii=False), text[:5000], payload.get("target_job_id"), ts,
                ),
            )
            add_event(conn, None, "document_parsed", "info", f"Parsed uploaded document '{file_name}' ({len(parsed['detected_skills'])} skills detected; awaiting verification).")
            conn.commit()
            return {"id": did, "parsed_payload": parsed, "content_preview": text[:5000]}

        if action == "delete_document":
            conn.execute("DELETE FROM documents WHERE id = ?", (payload["document_id"],))
            conn.commit()
            return {"deleted": True}

        if action == "verify_document_to_profile":
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (payload["document_id"],)).fetchone()
            if not row:
                return {"error": "Document not found", "status_code": 404}
            parsed = json.loads(row["parsed_payload_json"])
            profile = load_profile(conn)
            existing_names = {s["name"].lower() for s in profile.get("skills", [])}
            added = 0
            for sk in parsed.get("detected_skills", []):
                if sk.lower() not in existing_names:
                    profile.setdefault("skills", []).append({
                        "id": f"sk-{uuid.uuid4().hex[:6]}", "category": "Extracted (Verified)",
                        "name": sk, "proficiency": "intermediate", "years": 1.0, "verified": True,
                    })
                    added += 1
            if parsed.get("github_url") and not profile.get("github_url"):
                profile["github_url"] = parsed["github_url"]
            if parsed.get("linkedin_url") and not profile.get("linkedin_url"):
                profile["linkedin_url"] = parsed["linkedin_url"]
            parsed["verification_required"] = False
            conn.execute("UPDATE documents SET parsed_status = 'verified', parsed_payload_json = ? WHERE id = ?", (json.dumps(parsed), payload["document_id"]))
            conn.execute("UPDATE candidate_profile SET data_json = ?, updated_at = ? WHERE id = 'default-candidate'", (json.dumps(profile, ensure_ascii=False), now_iso()))
            recalculate_all_matches(conn)
            conn.commit()
            return {"added_skills": added, "profile": profile}

        if action == "save_generated_document":
            did = f"doc-{uuid.uuid4().hex[:8]}"
            ts = now_iso()
            content = payload["content"]
            conn.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    did, payload["title"], payload["category"], payload.get("language", "en"),
                    f"{did}.md", "text/markdown", len(content.encode("utf-8")), 1, "verified",
                    json.dumps({"generated_from_verified_profile": True}), content, payload.get("target_job_id"), ts,
                ),
            )
            add_event(conn, None, "resume_prepared", "info", f"Prepared tailored document: {payload['title']}.")
            conn.commit()
            return {"id": did, "title": payload["title"], "content_preview": content}

        if action == "list_applications":
            rows = conn.execute("SELECT * FROM applications ORDER BY updated_at DESC").fetchall()
            return {"items": [hydrate_app(r) for r in rows]}

        if action == "start_application":
            jid = payload["job_id"]
            existing = conn.execute("SELECT * FROM applications WHERE job_id = ?", (jid,)).fetchone()
            if existing:
                return {"application": hydrate_app(existing), "duplicate_prevented": True}

            job_row = conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
            if not job_row:
                return {"error": "Job not found", "status_code": 404}
            if job_row["status"] != "open":
                return {"error": "Vacancy is closed.", "status_code": 400}

            profile = load_profile(conn)
            settings = load_settings(conn)
            mode = payload.get("mode") or settings.get("application_mode", "review_before_submission")
            adapter = select_adapter(job_row["ats_type"], job_row["original_url"])
            docs_rows = conn.execute("SELECT title, category, version FROM documents WHERE category = 'resume' ORDER BY version DESC LIMIT 1").fetchall()
            docs = [{"title": d["title"], "role": d["category"], "version": d["version"]} for d in docs_rows]

            missing = []
            if not profile.get("full_name"):
                missing.append("Full name")
            if not profile.get("email"):
                missing.append("Email address")
            if not docs:
                missing.append("Verified resume document")

            manual_instructions = []
            if not adapter["supported"]:
                status = "manual_action_required"
                method = "manual_handoff"
                manual_instructions = [
                    f"Open the original {job_row['company_name']} application page.",
                    "Complete login / MFA / CAPTCHA directly if requested (KAGERO NEX never bypasses access controls).",
                    "Attach the prepared resume and cover letter from My Documents.",
                    "Paste verified answers from the panel below and record the confirmation reference.",
                ]
            elif missing:
                status = "waiting_for_candidate"
                method = adapter["method"]
            else:
                status = "ready_to_submit"
                method = adapter["method"]
                manual_instructions = [
                    "Playwright browser automation is unconfigured in this preview environment.",
                    "Review prepared documents and answers, then click 'Confirm Manual Handoff' or 'Approve Dry-Run (Demo)'.",
                ]

            match_row = conn.execute("SELECT eligibility_status FROM job_matches WHERE job_id = ?", (jid,)).fetchone()
            elig_note = ""
            if match_row and match_row["eligibility_status"] == "does_not_meet":
                elig_note = "Warning: Deterministic eligibility check flagged a mandatory gap before starting."

            aid = f"app-{uuid.uuid4().hex[:8]}"
            ts = now_iso()
            answers = [{"question": a["question_text"], "answer": a["answer_text"]} for a in (profile.get("answers") or [])[:3]]
            conn.execute(
                "INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    aid, jid, job_row["company_name"], job_row["title"], job_row["original_url"],
                    status, method, adapter["name"], mode, "",
                    json.dumps(manual_instructions, ensure_ascii=False),
                    json.dumps(missing, ensure_ascii=False),
                    json.dumps(docs, ensure_ascii=False),
                    json.dumps(answers, ensure_ascii=False),
                    elig_note or f"Workflow started via {adapter['name']} ({mode.replace('_', ' ')}).",
                    None, None, job_row["deadline_date"], 1, ts, ts,
                ),
            )
            conn.execute("UPDATE automation_state SET state = ?, current_task = ?, adapter_name = ?, updated_at = ? WHERE id = 'main'",
                         ("running" if status == "ready_to_submit" else "idle", f"{job_row['company_name']} — {job_row['title']}", adapter["name"], ts))
            add_event(conn, aid, "application_started", "info" if status != "manual_action_required" else "warning",
                      f"One-Click Apply started for {job_row['company_name']} via {adapter['name']} → {status.replace('_', ' ')}.")
            add_notification(conn, "application", f"Application workflow: {job_row['company_name']}",
                             f"Status: {status.replace('_', ' ')}. Review prepared package in My Applications.", "applications")
            conn.commit()
            row = conn.execute("SELECT * FROM applications WHERE id = ?", (aid,)).fetchone()
            return {"application": hydrate_app(row), "duplicate_prevented": False}

        if action == "update_application":
            aid = payload["application_id"]
            row = conn.execute("SELECT * FROM applications WHERE id = ?", (aid,)).fetchone()
            if not row:
                return {"error": "Application not found", "status_code": 404}
            new_status = payload.get("status") or row["status"]
            conf_ref = payload.get("confirmation_reference") if payload.get("confirmation_reference") is not None else row["confirmation_reference"]
            notes = payload.get("notes") if payload.get("notes") is not None else row["notes"]
            interview_date = payload.get("interview_date") if payload.get("interview_date") is not None else row["interview_date"]
            applied_at = row["applied_at"] or (now_iso() if new_status in {"applied", "confirmation_verified"} else None)

            # Honesty rule: confirmation_verified requires a non-empty confirmation reference
            if new_status == "confirmation_verified" and not str(conf_ref).strip():
                new_status = "submission_unverified"
                notes = (notes + " (Marked unverified because no confirmation reference was provided.)").strip()

            conn.execute(
                "UPDATE applications SET status = ?, confirmation_reference = ?, notes = ?, interview_date = ?, applied_at = ?, updated_at = ? WHERE id = ?",
                (new_status, conf_ref, notes, interview_date, applied_at, now_iso(), aid),
            )
            add_event(conn, aid, f"status_{new_status}", "success" if new_status in {"confirmation_verified", "interview", "offer"} else "info",
                      f"{row['company_name']} updated to {new_status.replace('_', ' ')}.")
            conn.commit()
            return {"application": hydrate_app(conn.execute("SELECT * FROM applications WHERE id = ?", (aid,)).fetchone())}

        if action == "get_automation":
            auto = dict(conn.execute("SELECT * FROM automation_state WHERE id = 'main'").fetchone())
            apps = [hydrate_app(r) for r in conn.execute("SELECT * FROM applications ORDER BY updated_at DESC").fetchall()]
            events = [dict(r) for r in conn.execute("SELECT * FROM application_events ORDER BY created_at DESC LIMIT 30").fetchall()]
            sources = [dict(r) for r in conn.execute("SELECT id, company_name, ats_type, status, last_checked_at FROM job_sources").fetchall()]
            return {"state": auto, "applications": apps, "logs": events, "connectors": sources, "settings": load_settings(conn)}

        if action == "control_automation":
            cmd = payload["command"]  # start | pause | resume | stop
            state_map = {"start": "running", "resume": "running", "pause": "paused", "stop": "stopped"}
            next_state = state_map.get(cmd, "idle")
            task_msg = {
                "start": "Monitoring ready workflows (Preview: manual confirmation required before submission).",
                "resume": "Automation queue resumed.",
                "pause": "Automation queue paused by candidate.",
                "stop": "Automation queue stopped safely.",
            }.get(cmd, "Idle")
            conn.execute("UPDATE automation_state SET state = ?, current_task = ?, updated_at = ? WHERE id = 'main'", (next_state, task_msg, now_iso()))
            add_event(conn, None, f"automation_{cmd}", "info", f"Candidate executed automation control: {cmd.upper()}.")
            conn.commit()
            return handle_action("get_automation", {})

        if action == "list_notifications":
            rows = conn.execute("SELECT * FROM notifications ORDER BY created_at DESC LIMIT 50").fetchall()
            return {"items": [{**dict(r), "is_read": bool(r["is_read"])} for r in rows]}

        if action == "mark_notification_read":
            if payload.get("all"):
                conn.execute("UPDATE notifications SET is_read = 1")
            else:
                conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (payload["notification_id"],))
            conn.commit()
            return {"ok": True}

        if action == "get_settings":
            return {"settings": load_settings(conn)}

        if action == "update_settings":
            current = load_settings(conn)
            updated = {**current, **payload.get("settings", {})}
            conn.execute("UPDATE system_settings SET data_json = ?, updated_at = ? WHERE id = 'global'", (json.dumps(updated), now_iso()))
            if "scoring_weights" in payload.get("settings", {}):
                recalculate_all_matches(conn)
            add_event(conn, None, "settings_updated", "info", "Workspace and matching settings saved.")
            conn.commit()
            return {"settings": updated}

        if action == "reset_demo_data":
            for tbl in ("applications", "saved_jobs", "job_matches", "jobs", "job_sources", "source_sync_logs", "documents", "application_events", "notifications", "candidate_profile", "system_settings", "automation_state"):
                conn.execute(f"DELETE FROM {tbl}")
            conn.commit()
            seed_demo_data(conn)
            return {"reset": True}

        return {"error": f"Unknown action: {action}", "status_code": 400}
    finally:
        conn.close()


def main() -> None:
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"error": "Empty request payload", "status_code": 400}))
        return
    req = json.loads(raw)
    result = handle_action(req.get("action", ""), req.get("payload", {}))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
