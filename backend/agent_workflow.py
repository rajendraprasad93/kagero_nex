"""Live Python 3.11 stdlib Agentic AI Orchestrator, Tool Registry & Real ATS Discovery Pipeline.

Mirrors /backend/app/agents/ (contracts.py, tools.py, orchestrator.py) for the
interactive runtime on port 3000 so every button in the UI runs a genuine,
persisted, multi-agent chained workflow with real counts and real tool results.
"""

from __future__ import annotations

import html
import json
import re
import sqlite3
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse


AGENTS_CATALOG: list[dict[str, Any]] = [
    {"id": "agent-1", "name": "JobDiscoveryAgent", "role": "Agent 1", "purpose": "Discover, normalize, deduplicate, and revalidate vacancies from permitted ATS/career sources.", "tools": ["search_jobs", "fetch_ats_source"]},
    {"id": "agent-2", "name": "JobDescriptionAgent", "role": "Agent 2", "purpose": "Extract bilingual skills, JLPT requirements, visa status, and evidence quotes.", "tools": ["retrieve_job_details", "extract_job_requirements"]},
    {"id": "agent-3", "name": "CandidateProfileAgent", "role": "Agent 3", "purpose": "Load verified candidate profile and stage resume facts for explicit approval.", "tools": ["get_candidate_profile"]},
    {"id": "agent-4", "name": "EligibilityAgent", "role": "Agent 4", "purpose": "Deterministically evaluate mandatory education, JLPT, English, visa, and skill rules.", "tools": ["evaluate_job_eligibility"]},
    {"id": "agent-5", "name": "JobMatchingAgent", "role": "Agent 5", "purpose": "Compute explainable 7-dimension fit scores separate from mandatory eligibility.", "tools": ["calculate_job_match", "get_missing_skills"]},
    {"id": "agent-6", "name": "ApplicationPreparationAgent", "role": "Agent 6", "purpose": "Tailor resumes, cover letters, and 志望動機/自己紹介 strictly from verified facts.", "tools": ["get_candidate_profile", "retrieve_job_details"]},
    {"id": "agent-7", "name": "ApplicationAutomationAgent", "role": "Agent 7", "purpose": "Run permitted ATS adapters or prepare complete Manual Handoff packages.", "tools": ["get_pending_applications"]},
    {"id": "agent-8", "name": "CareerAssistantAgent", "role": "Agent 8", "purpose": "Answer candidate questions using real candidate, job, and application tools.", "tools": ["get_candidate_profile", "search_jobs", "get_recently_discovered_jobs", "get_pending_applications", "get_missing_skills", "evaluate_job_eligibility"]},
    {"id": "agent-9", "name": "KageroOrchestrator", "role": "Agent 9", "purpose": "Coordinate Agents 1–8 in chained workflows with trace IDs, state persistence, and human pauses.", "tools": ["get_latest_workflow", "list_workflows"]},
]

TOOLS_CATALOG: list[dict[str, Any]] = [
    {"name": "get_candidate_profile", "category": "profile", "description": "Load the verified candidate profile, languages, skills, education, and preferences.", "read_only": True},
    {"name": "search_jobs", "category": "discovery", "description": "Search open discovered vacancies by keyword, JLPT level, new-graduate status, or location.", "read_only": True},
    {"name": "get_recently_discovered_jobs", "category": "discovery", "description": "List the most recently discovered or verified jobs in the database.", "read_only": True},
    {"name": "retrieve_job_details", "category": "analysis", "description": "Retrieve full bilingual description, requirements, and source metadata for a job.", "read_only": True},
    {"name": "extract_job_requirements", "category": "analysis", "description": "Deterministically parse skill keywords, JLPT level, and visa evidence without inventing data.", "read_only": True},
    {"name": "evaluate_job_eligibility", "category": "eligibility", "description": "Evaluate mandatory eligibility rules separately from match score.", "read_only": True},
    {"name": "calculate_job_match", "category": "matching", "description": "Compute explainable 7-dimension fit score and skill gaps.", "read_only": True},
    {"name": "get_missing_skills", "category": "matching", "description": "Aggregate recurring required skills missing from the candidate's verified profile.", "read_only": True},
    {"name": "get_pending_applications", "category": "tracking", "description": "List pending, waiting-for-candidate, unverified, and manual-handoff applications.", "read_only": True},
    {"name": "get_latest_workflow", "category": "orchestration", "description": "Inspect the latest multi-agent orchestrator workflow and step metrics.", "read_only": True},
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def init_workflow_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS agent_workflows (
            workflow_id TEXT PRIMARY KEY,
            trace_id TEXT NOT NULL,
            workflow_type TEXT NOT NULL,
            status TEXT NOT NULL,
            current_agent TEXT DEFAULT '',
            summary TEXT NOT NULL,
            initiator TEXT DEFAULT 'candidate',
            metrics_json TEXT NOT NULL,
            steps_json TEXT NOT NULL,
            requires_human_approval INTEGER NOT NULL DEFAULT 0,
            error TEXT DEFAULT '',
            started_at TEXT NOT NULL,
            completed_at TEXT,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_wf_status_ts ON agent_workflows(status, started_at DESC);
        CREATE INDEX IF NOT EXISTS ix_wf_trace ON agent_workflows(trace_id);
        """
    )
    if conn.execute("SELECT COUNT(*) FROM agent_workflows").fetchone()[0] == 0:
        ts = _utc_now()
        wf_id = "wf-demo-bootstrap"
        trace_id = "tr-demo-bootstrap"
        job_count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        match_rows = conn.execute("SELECT eligibility_status, overall_score FROM job_matches").fetchall()
        eligible = sum(1 for r in match_rows if r["eligibility_status"] == "meets")
        ineligible = sum(1 for r in match_rows if r["eligibility_status"] == "does_not_meet")
        needs_ver = len(match_rows) - eligible - ineligible
        strong = sum(1 for r in match_rows if r["eligibility_status"] == "meets" and (r["overall_score"] or 0) >= 70)
        steps = [
            {
                "step_index": 1, "agent_name": "JobDiscoveryAgent", "task_name": "discovery",
                "status": "ok", "confidence": 1.0, "tools_used": ["search_jobs"],
                "summary": f"[DEMO] Initialized {job_count} clearly labelled demonstration vacancies.",
                "metrics": {"sources_checked": conn.execute("SELECT COUNT(*) FROM job_sources").fetchone()[0], "retrieved": job_count, "new_jobs": job_count, "duplicates_skipped": 0, "expired_marked": 0},
                "started_at": ts, "completed_at": ts,
            },
            {
                "step_index": 2, "agent_name": "JobDescriptionAgent", "task_name": "job_analysis",
                "status": "ok", "confidence": 0.94, "tools_used": ["extract_job_requirements"],
                "summary": f"[DEMO] Structured bilingual requirements ready for {job_count} roles.",
                "metrics": {"analyzed_jobs": job_count},
                "started_at": ts, "completed_at": ts,
            },
            {
                "step_index": 3, "agent_name": "CandidateProfileAgent", "task_name": "profile_load",
                "status": "ok", "confidence": 1.0, "tools_used": ["get_candidate_profile"],
                "summary": "Loaded verified candidate profile for deterministic evaluation.",
                "metrics": {}, "started_at": ts, "completed_at": ts,
            },
            {
                "step_index": 4, "agent_name": "EligibilityAgent", "task_name": "eligibility",
                "status": "ok", "confidence": 1.0, "tools_used": ["evaluate_job_eligibility"],
                "summary": f"Evaluated {len(match_rows)} roles: {eligible} eligible, {ineligible} ineligible, {needs_ver} requiring verification.",
                "metrics": {"meets": eligible, "does_not_meet": ineligible, "needs_verification": needs_ver},
                "started_at": ts, "completed_at": ts,
            },
            {
                "step_index": 5, "agent_name": "JobMatchingAgent", "task_name": "matching",
                "status": "ok", "confidence": 1.0, "tools_used": ["calculate_job_match"],
                "summary": f"Ranked {len(match_rows)} roles; found {strong} strong eligible matches (>=70/100).",
                "metrics": {"total_ranked": len(match_rows), "strong_matches": strong},
                "started_at": ts, "completed_at": ts,
            },
        ]
        metrics = {
            "sources_checked": conn.execute("SELECT COUNT(*) FROM job_sources").fetchone()[0],
            "sources_failed": 0,
            "jobs_retrieved": job_count,
            "new_jobs": job_count,
            "updated_jobs": 0,
            "duplicates_skipped": 0,
            "expired_marked": 0,
            "analyzed_jobs": job_count,
            "eligible_count": eligible,
            "ineligible_count": ineligible,
            "needs_verification_count": needs_ver,
            "strong_matches_count": strong,
        }
        conn.execute(
            "INSERT INTO agent_workflows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                wf_id, trace_id, "discovery_pipeline", "completed", "",
                f"[DEMO] Baseline pipeline ready: {eligible} eligible, {strong} strong matches across {job_count} vacancies.",
                "system_bootstrap", json.dumps(metrics), json.dumps(steps), 0, "", ts, ts, ts,
            ),
        )
        conn.commit()


def _extract_deterministic_requirements(title: str, description: str) -> dict[str, Any]:
    """Never invent requirements: extract only terms explicitly present in the source text."""
    text = f"{title}\n{description}"
    low = text.lower()
    skill_vocab = [
        "Python", "TypeScript", "JavaScript", "React", "FastAPI", "Django", "Go", "Rust", "Java", "C++",
        "SQL", "PostgreSQL", "MongoDB", "Docker", "Kubernetes", "AWS", "GCP", "Azure", "PyTorch",
        "TensorFlow", "Machine Learning", "LLM", "NLP", "Computer Vision", "Node.js", "Next.js", "GraphQL",
    ]
    found_skills = [sk for sk in skill_vocab if re.search(rf"(?<![a-z0-9]){re.escape(sk.lower())}(?![a-z0-9])", low)]
    jlpt = "Unknown"
    m = re.search(r"jlpt\s*(n[1-5])", low)
    if m:
        jlpt = m.group(1).upper()
    elif "no japanese" in low or "english only" in low or "english-only" in low or "japanese not required" in low:
        jlpt = "None"
    visa = "unknown"
    if "visa sponsorship" in low or "sponsor visa" in low or "relocation support" in low:
        visa = "yes" if "no visa sponsorship" not in low and "without sponsorship" not in low else "no"
    new_grad = any(k in low for k in ["new grad", "new graduate", "entry level", "entry-level", "新卒", "intern"])
    return {
        "required_skills": found_skills[:8],
        "jlpt_requirement": jlpt,
        "visa_sponsorship": visa,
        "new_grad_eligible": new_grad,
        "international_friendly": (visa == "yes" or jlpt == "None" or "global" in low or "international" in low),
    }


def fetch_live_ats_jobs(source: dict[str, Any], validate_url_fn: Any) -> tuple[str, list[dict[str, Any]], str]:
    """Fetch real jobs from permitted Greenhouse / Lever public JSON APIs only.

    Demo/example URLs are explicitly skipped as 'demo_ready' so fake network pulls are never reported.
    """
    raw_url = source.get("careers_url", "")
    ats = (source.get("ats_type") or "custom").lower()
    company = source.get("company_name") or "Unknown"
    try:
        safe_url = validate_url_fn(raw_url)
    except Exception as exc:
        return "error", [], f"Blocked unsafe URL: {exc}"

    if "demo" in safe_url.lower() or "example.com" in safe_url.lower():
        return "demo_ready", [], f"Demo source ({ats}) validated; add a real Greenhouse/Lever board URL to pull live jobs."

    try:
        if ats == "greenhouse":
            token = urlparse(safe_url).path.strip("/").split("/")[-1]
            if not token:
                return "error", [], "Missing Greenhouse board token in URL."
            api_url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
            req = urllib.request.Request(api_url, headers={"User-Agent": "KAGERO-NEX-Bot/1.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            items = []
            for j in (data.get("jobs") or [])[:25]:
                desc = _strip_html(j.get("content", ""))
                loc = ((j.get("location") or {}).get("name") or "Japan").strip()
                items.append({
                    "external_id": str(j.get("id", "")),
                    "title": (j.get("title") or "").strip(),
                    "company_name": company,
                    "location": loc,
                    "country": "Japan" if any(k in loc.lower() for k in ["japan", "tokyo", "osaka", "kyoto", "yokohama", "fukuoka", "東京", "大阪"]) else "Global / Check listing",
                    "description_en": desc[:4000],
                    "description_ja": "",
                    "original_url": j.get("absolute_url") or safe_url,
                    "posting_date": (j.get("updated_at") or _utc_now())[:10],
                    "ats_type": "greenhouse",
                    "source_name": "Greenhouse Job Board API",
                })
            return "ok", items, f"Fetched {len(items)} live postings from Greenhouse board '{token}'."

        if ats == "lever":
            site = urlparse(safe_url).path.strip("/").split("/")[-1]
            if not site:
                return "error", [], "Missing Lever site slug in URL."
            api_url = f"https://api.lever.co/v0/postings/{site}?mode=json"
            req = urllib.request.Request(api_url, headers={"User-Agent": "KAGERO-NEX-Bot/1.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                postings = json.loads(resp.read().decode("utf-8"))
            if not isinstance(postings, list):
                return "error", [], "Unexpected Lever API payload."
            items = []
            for p in postings[:25]:
                cats = p.get("categories") or {}
                loc = (cats.get("location") or "Japan").strip()
                desc = _strip_html(p.get("descriptionPlain") or p.get("description") or "")
                items.append({
                    "external_id": str(p.get("id", "")),
                    "title": (p.get("text") or "").strip(),
                    "company_name": company,
                    "location": loc,
                    "country": "Japan" if any(k in loc.lower() for k in ["japan", "tokyo", "osaka", "kyoto", "yokohama", "fukuoka", "東京", "大阪"]) else "Global / Check listing",
                    "description_en": desc[:4000],
                    "description_ja": "",
                    "original_url": p.get("hostedUrl") or safe_url,
                    "posting_date": _utc_now()[:10],
                    "ats_type": "lever",
                    "source_name": "Lever Postings API",
                })
            return "ok", items, f"Fetched {len(items)} live postings from Lever site '{site}'."

        return "manual_only", [], f"Source type '{ats}' uses manual import or requires custom robots.txt verification."
    except Exception as exc:
        return "error", [], f"Live fetch failed: {str(exc)[:220]}"


def _record_step(conn: sqlite3.Connection, workflow_id: str, trace_id: str, step: dict[str, Any]) -> None:
    conn.execute(
        "INSERT INTO agent_execution_logs VALUES (?,?,?,?,?,?,?,?)",
        (
            f"ag-{uuid.uuid4().hex[:8]}",
            workflow_id,
            step["agent_name"],
            step["task_name"],
            step["status"],
            step["summary"][:500],
            float(step.get("confidence", 1.0)),
            step.get("completed_at") or _utc_now(),
        ),
    )


def _save_workflow(conn: sqlite3.Connection, wf: dict[str, Any]) -> None:
    ts = _utc_now()
    conn.execute(
        "INSERT OR REPLACE INTO agent_workflows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            wf["workflow_id"],
            wf["trace_id"],
            wf["workflow_type"],
            wf["status"],
            wf.get("current_agent", ""),
            wf["summary"],
            wf.get("initiator", "candidate"),
            json.dumps(wf.get("metrics", {}), ensure_ascii=False),
            json.dumps(wf.get("steps", []), ensure_ascii=False),
            1 if wf.get("requires_human_approval") else 0,
            wf.get("error", ""),
            wf.get("started_at", ts),
            wf.get("completed_at"),
            ts,
        ),
    )


def _hydrate_workflow(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "workflow_id": row["workflow_id"],
        "trace_id": row["trace_id"],
        "workflow_type": row["workflow_type"],
        "status": row["status"],
        "current_agent": row["current_agent"],
        "summary": row["summary"],
        "initiator": row["initiator"],
        "metrics": json.loads(row["metrics_json"] or "{}"),
        "steps": json.loads(row["steps_json"] or "[]"),
        "requires_human_approval": bool(row["requires_human_approval"]),
        "error": row["error"],
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
        "updated_at": row["updated_at"],
    }


def _insert_or_update_live_job(conn: sqlite3.Connection, raw: dict[str, Any], engine_mod: Any) -> str:
    """Persist a live discovered job; returns 'new' | 'updated' | 'duplicate'."""
    fp = engine_mod.compute_fingerprint(raw["company_name"], raw["title"], raw["location"], raw["original_url"])
    existing = conn.execute("SELECT id, description_en FROM jobs WHERE fingerprint = ?", (fp,)).fetchone()
    ts = _utc_now()
    if existing:
        if (raw.get("description_en") or "")[:300] != (existing["description_en"] or "")[:300]:
            conn.execute(
                "UPDATE jobs SET description_en = ?, last_verified_at = ?, status = 'open' WHERE id = ?",
                (raw["description_en"], ts, existing["id"]),
            )
            return "updated"
        conn.execute("UPDATE jobs SET last_verified_at = ? WHERE id = ?", (ts, existing["id"]))
        return "duplicate"

    req = _extract_deterministic_requirements(raw["title"], raw.get("description_en", ""))
    initials = "".join(w[0] for w in raw["company_name"].split()[:2]).upper() or "KN"
    jid = f"job-{uuid.uuid4().hex[:8]}"
    conn.execute(
        """
        INSERT INTO jobs (
            id, fingerprint, title, company_name, company_initials, location, country,
            work_style, employment_type, experience_level, salary_min_jpy, salary_max_jpy, salary_display,
            language_primary, jlpt_requirement, english_requirement, new_grad_eligible, international_friendly,
            visa_sponsorship, description_en, description_ja, responsibilities_json, required_skills_json,
            preferred_skills_json, education_requirement, experience_requirement, application_stages_json,
            requirements_json, ats_type, automation_compatibility, source_name, original_url,
            posting_date, deadline_date, last_verified_at, status, ai_analyzed, is_demo_data
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            jid, fp, raw["title"], raw["company_name"], initials, raw["location"], raw["country"],
            "Hybrid / Check listing", "Full-time", "Check listing", None, None, "Not disclosed",
            "en", req["jlpt_requirement"], "Unknown", 1 if req["new_grad_eligible"] else 0,
            1 if req["international_friendly"] else 0, req["visa_sponsorship"],
            raw.get("description_en", ""), raw.get("description_ja", ""),
            json.dumps([]), json.dumps(req["required_skills"]), json.dumps([]),
            "Not specified", "Not specified", json.dumps(["Application Review"]), json.dumps([]),
            raw["ats_type"], "browser_assisted" if raw["ats_type"] == "greenhouse" else "manual",
            raw["source_name"], raw["original_url"],
            raw.get("posting_date", ts[:10]), None, ts, "open", 0, 0,
        ),
    )
    return "new"


def run_discovery_pipeline(conn: sqlite3.Connection, engine_mod: Any, validate_url_fn: Any, source_id: str | None = None) -> dict[str, Any]:
    """Execute real chained multi-agent pipeline: Agents 1 -> 2 -> 3 -> 4 -> 5 via Agent 9."""
    init_workflow_schema(conn)
    wf_id = f"wf-{uuid.uuid4().hex[:10]}"
    trace_id = f"tr-{uuid.uuid4().hex[:12]}"
    started = _utc_now()

    # Record task in background_tasks
    task_id = f"tsk-{uuid.uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO background_tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (task_id, "discovery_pipeline", json.dumps({"source_id": source_id}), "running", 8, 1, 3, "asyncio-orchestrator", None, "", started, started),
    )

    if source_id:
        sources = [dict(r) for r in conn.execute("SELECT * FROM job_sources WHERE id = ?", (source_id,)).fetchall()]
    else:
        sources = [dict(r) for r in conn.execute("SELECT * FROM job_sources WHERE status != 'disabled'").fetchall()]

    # Step 1: Agent 1 — JobDiscoveryAgent
    s1_start = _utc_now()
    new_jobs = 0
    updated_jobs = 0
    duplicates_skipped = 0
    expired_marked = 0
    jobs_retrieved = 0
    sources_failed = 0
    source_results = []
    seen_live_urls_by_company: dict[str, set[str]] = {}

    for src in sources:
        status, items, msg = fetch_live_ats_jobs(src, validate_url_fn)
        s_new = s_upd = s_dup = s_exp = 0
        if status == "ok":
            jobs_retrieved += len(items)
            seen_urls = set()
            for item in items:
                outcome = _insert_or_update_live_job(conn, item, engine_mod)
                seen_urls.add(item["original_url"])
                if outcome == "new":
                    s_new += 1
                elif outcome == "updated":
                    s_upd += 1
                else:
                    s_dup += 1
            seen_live_urls_by_company[src["company_name"]] = seen_urls
            # Revalidate existing live jobs from this exact source (never touch demo jobs)
            existing_live = conn.execute(
                "SELECT id, original_url FROM jobs WHERE company_name = ? AND is_demo_data = 0 AND status = 'open'",
                (src["company_name"],),
            ).fetchall()
            for ej in existing_live:
                if ej["original_url"] not in seen_urls and items:
                    conn.execute("UPDATE jobs SET status = 'closed', last_verified_at = ? WHERE id = ?", (_utc_now(), ej["id"]))
                    s_exp += 1
            conn.execute(
                "UPDATE job_sources SET last_checked_at = ?, last_success_at = ?, status = 'active', error_count = 0, last_error = '' WHERE id = ?",
                (_utc_now(), _utc_now(), src["id"]),
            )
        elif status == "demo_ready":
            conn.execute("UPDATE job_sources SET last_checked_at = ? WHERE id = ?", (_utc_now(), src["id"]))
            # Count demo jobs already tracked for this source accurately as duplicates checked
            existing_demo = conn.execute("SELECT COUNT(*) FROM jobs WHERE company_name = ? AND is_demo_data = 1", (src["company_name"],)).fetchone()[0]
            s_dup += existing_demo
        elif status == "error":
            sources_failed += 1
            conn.execute(
                "UPDATE job_sources SET last_checked_at = ?, error_count = error_count + 1, last_error = ? WHERE id = ?",
                (_utc_now(), msg[:300], src["id"]),
            )
        new_jobs += s_new
        updated_jobs += s_upd
        duplicates_skipped += s_dup
        expired_marked += s_exp
        source_results.append({
            "source_id": src["id"],
            "company_name": src["company_name"],
            "ats_type": src["ats_type"],
            "status": status,
            "retrieved": len(items),
            "new_jobs": s_new,
            "updated_jobs": s_upd,
            "duplicates_skipped": s_dup,
            "expired_marked": s_exp,
            "message": msg,
        })

    step1 = {
        "step_index": 1, "agent_name": "JobDiscoveryAgent", "task_name": "discovery",
        "status": "ok" if sources_failed < len(sources) or len(sources) == 0 else "degraded",
        "confidence": 1.0, "tools_used": ["fetch_ats_source", "search_jobs"],
        "summary": f"Checked {len(sources)} source(s): {new_jobs} new, {updated_jobs} updated, {duplicates_skipped} duplicate/existing, {expired_marked} closed, {sources_failed} failed.",
        "metrics": {"sources_checked": len(sources), "retrieved": jobs_retrieved, "new_jobs": new_jobs, "updated_jobs": updated_jobs, "duplicates_skipped": duplicates_skipped, "expired_marked": expired_marked, "sources_failed": sources_failed},
        "started_at": s1_start, "completed_at": _utc_now(),
    }
    _record_step(conn, wf_id, trace_id, step1)

    # Step 2: Agent 2 — JobDescriptionAgent (deterministic requirement verification pass)
    s2_start = _utc_now()
    open_jobs = conn.execute("SELECT id, title, description_en, required_skills_json FROM jobs WHERE status = 'open'").fetchall()
    analyzed_count = 0
    for r in open_jobs:
        reqs = json.loads(r["required_skills_json"] or "[]")
        if not reqs and r["description_en"]:
            parsed = _extract_deterministic_requirements(r["title"], r["description_en"])
            if parsed["required_skills"]:
                conn.execute(
                    "UPDATE jobs SET required_skills_json = ?, jlpt_requirement = CASE WHEN jlpt_requirement='Unknown' THEN ? ELSE jlpt_requirement END WHERE id = ?",
                    (json.dumps(parsed["required_skills"]), parsed["jlpt_requirement"], r["id"]),
                )
        analyzed_count += 1
    step2 = {
        "step_index": 2, "agent_name": "JobDescriptionAgent", "task_name": "job_analysis",
        "status": "ok", "confidence": 0.9, "tools_used": ["extract_job_requirements"],
        "summary": f"Verified structured fields across {analyzed_count} open job description(s) without inventing missing requirements.",
        "metrics": {"analyzed_jobs": analyzed_count},
        "started_at": s2_start, "completed_at": _utc_now(),
    }
    _record_step(conn, wf_id, trace_id, step2)

    # Step 3: Agent 3 — CandidateProfileAgent
    s3_start = _utc_now()
    profile = engine_mod.load_profile(conn)
    completion = engine_mod.compute_profile_completion(profile)
    step3 = {
        "step_index": 3, "agent_name": "CandidateProfileAgent", "task_name": "profile_load",
        "status": "ok", "confidence": 1.0, "tools_used": ["get_candidate_profile"],
        "summary": f"Loaded verified profile ({completion}% complete, {len(profile.get('skills', []))} skills, {len(profile.get('languages', []))} languages).",
        "metrics": {"completion_percent": completion, "skills": len(profile.get("skills", [])), "languages": len(profile.get("languages", []))},
        "started_at": s3_start, "completed_at": _utc_now(),
    }
    _record_step(conn, wf_id, trace_id, step3)

    # Step 4 & 5: Recalculate deterministic EligibilityAgent & JobMatchingAgent across all open roles
    s4_start = _utc_now()
    engine_mod.recalculate_all_matches(conn)
    match_rows = conn.execute(
        "SELECT m.eligibility_status, m.overall_score FROM job_matches m JOIN jobs j ON j.id = m.job_id WHERE j.status = 'open'"
    ).fetchall()
    eligible = sum(1 for r in match_rows if r["eligibility_status"] == "meets")
    ineligible = sum(1 for r in match_rows if r["eligibility_status"] == "does_not_meet")
    needs_ver = len(match_rows) - eligible - ineligible
    strong = sum(1 for r in match_rows if r["eligibility_status"] == "meets" and (r["overall_score"] or 0) >= 70)

    step4 = {
        "step_index": 4, "agent_name": "EligibilityAgent", "task_name": "eligibility",
        "status": "ok", "confidence": 1.0, "tools_used": ["evaluate_job_eligibility"],
        "summary": f"Evaluated {len(match_rows)} open roles: {eligible} eligible, {ineligible} ineligible, {needs_ver} needing verification.",
        "metrics": {"meets": eligible, "does_not_meet": ineligible, "needs_verification": needs_ver},
        "started_at": s4_start, "completed_at": _utc_now(),
    }
    _record_step(conn, wf_id, trace_id, step4)

    s5_start = _utc_now()
    step5 = {
        "step_index": 5, "agent_name": "JobMatchingAgent", "task_name": "matching",
        "status": "ok", "confidence": 1.0, "tools_used": ["calculate_job_match"],
        "summary": f"Ranked {len(match_rows)} open roles; identified {strong} strong eligible matches (>=70/100).",
        "metrics": {"total_ranked": len(match_rows), "strong_matches": strong},
        "started_at": s5_start, "completed_at": _utc_now(),
    }
    _record_step(conn, wf_id, trace_id, step5)

    done_ts = _utc_now()
    metrics = {
        "sources_checked": len(sources),
        "sources_failed": sources_failed,
        "jobs_retrieved": jobs_retrieved,
        "new_jobs": new_jobs,
        "updated_jobs": updated_jobs,
        "duplicates_skipped": duplicates_skipped,
        "expired_marked": expired_marked,
        "analyzed_jobs": analyzed_count,
        "eligible_count": eligible,
        "ineligible_count": ineligible,
        "needs_verification_count": needs_ver,
        "strong_matches_count": strong,
        "source_results": source_results,
    }
    wf_summary = f"Pipeline completed: {new_jobs} new, {updated_jobs} updated, {duplicates_skipped} existing/duplicate, {eligible} eligible, {strong} strong matches."
    wf = {
        "workflow_id": wf_id, "trace_id": trace_id, "workflow_type": "discovery_pipeline",
        "status": "completed", "current_agent": "", "summary": wf_summary,
        "initiator": "candidate", "metrics": metrics,
        "steps": [step1, step2, step3, step4, step5],
        "requires_human_approval": False, "error": "",
        "started_at": started, "completed_at": done_ts,
    }
    _save_workflow(conn, wf)
    conn.execute(
        "UPDATE background_tasks SET status = 'completed', result_json = ?, updated_at = ? WHERE id = ?",
        (json.dumps({"workflow_id": wf_id, "new_jobs": new_jobs, "strong_matches": strong}), done_ts, task_id),
    )
    engine_mod.add_event(conn, None, "discovery_pipeline_completed", "info", wf_summary)
    conn.commit()
    return {"workflow": wf, "status": "completed", "jobs_new": new_jobs, "duplicates_skipped": duplicates_skipped, "demo_mode": new_jobs == 0}


def run_assistant_tools(conn: sqlite3.Connection, engine_mod: Any, question: str, job_id: str | None = None) -> dict[str, Any]:
    """Execute registered real-data tools for Agent 8 (CareerAssistantAgent) before Gemini summarizes."""
    init_workflow_schema(conn)
    q_low = (question or "").lower()
    tool_results: list[dict[str, Any]] = []

    profile = engine_mod.load_profile(conn)
    jp_lang = next((l for l in (profile.get("languages") or []) if "japanese" in l.get("language", "").lower()), None)
    tool_results.append({
        "tool_name": "get_candidate_profile",
        "summary": f"Loaded verified profile for {profile.get('full_name')} ({len(profile.get('skills', []))} skills, JLPT {(jp_lang or {}).get('jlpt_level') or 'None'}).",
        "data": {
            "full_name": profile.get("full_name"),
            "career_stage": profile.get("career_stage"),
            "jlpt_level": (jp_lang or {}).get("jlpt_level") or "None",
            "skills": [s.get("name") for s in (profile.get("skills") or [])[:15]],
            "preferred_locations": profile.get("preferred_jp_locations") or [],
        },
    })

    all_jobs = engine_mod.list_all_jobs(conn)
    if any(k in q_low for k in ["job", "role", "find", "ai", "engineer", "fresh", "grad", "n3", "n2", "n1", "suitable", "recommend", "new", "discover"]):
        filtered = list(all_jobs)
        if "fresh" in q_low or "grad" in q_low or "entry" in q_low:
            filtered = [j for j in filtered if j.get("new_grad_eligible")]
        if "n3" in q_low:
            filtered = [j for j in filtered if j.get("jlpt_requirement") in {"None", "N5", "N4", "N3"}]
        elif "n2" in q_low:
            filtered = [j for j in filtered if j.get("jlpt_requirement") in {"None", "N5", "N4", "N3", "N2"}]
        elif "english" in q_low:
            filtered = [j for j in filtered if j.get("jlpt_requirement") == "None"]
        if "ai" in q_low or "ml" in q_low or "machine" in q_low:
            ai_hits = [j for j in filtered if any(t in (j.get("title", "") + " " + " ".join(j.get("required_skills", []))).lower() for t in ["ai", "ml", "machine", "nlp", "data", "python"])]
            if ai_hits:
                filtered = ai_hits
        top = [
            {
                "id": j["id"], "company_name": j["company_name"], "title": j["title"],
                "location": j["location"], "jlpt_requirement": j["jlpt_requirement"],
                "score": (j.get("match") or {}).get("overall_score", 0),
                "eligibility": (j.get("match") or {}).get("eligibility_status", "unknown"),
                "is_demo_data": j.get("is_demo_data", True),
            }
            for j in sorted(filtered, key=lambda x: (x.get("match") or {}).get("overall_score", 0), reverse=True)[:5]
        ]
        tool_results.append({
            "tool_name": "search_jobs",
            "summary": f"Matched {len(filtered)} open role(s); returning top {len(top)} ranked by deterministic fit score.",
            "data": {"total_matched": len(filtered), "items": top},
        })

    if job_id:
        job = next((j for j in all_jobs if j["id"] == job_id), None)
        if job:
            m = job.get("match") or {}
            tool_results.append({
                "tool_name": "evaluate_job_eligibility",
                "summary": f"{job['company_name']} — {job['title']}: {m.get('eligibility_status')} (fit {m.get('overall_score')}/100).",
                "data": {
                    "job_id": job["id"],
                    "title": job["title"],
                    "company_name": job["company_name"],
                    "eligibility_status": m.get("eligibility_status"),
                    "overall_score": m.get("overall_score"),
                    "eligibility_checks": m.get("eligibility_checks", []),
                    "skill_gaps": m.get("skill_gaps", []),
                    "strengths": m.get("strengths", []),
                },
            })

    if any(k in q_low for k in ["missing", "gap", "skill", "improve", "not eligible", "why"]):
        cand_low = {s.get("name", "").lower() for s in (profile.get("skills") or [])}
        missing: dict[str, int] = {}
        for j in all_jobs:
            for sk in (j.get("required_skills") or []):
                if sk.lower() not in cand_low:
                    missing[sk] = missing.get(sk, 0) + 1
        top_gaps = [{"skill": k, "roles_requiring": v} for k, v in sorted(missing.items(), key=lambda kv: -kv[1])[:6]]
        tool_results.append({
            "tool_name": "get_missing_skills",
            "summary": f"Identified {len(top_gaps)} recurring required skill(s) absent from your verified profile.",
            "data": {"missing_skills": top_gaps},
        })

    if any(k in q_low for k in ["application", "pending", "applied", "status", "track", "manual", "interview"]):
        apps = [engine_mod.hydrate_app(r) for r in conn.execute("SELECT * FROM applications ORDER BY updated_at DESC").fetchall()]
        tool_results.append({
            "tool_name": "get_pending_applications",
            "summary": f"Found {len(apps)} tracked application(s) in database.",
            "data": {"items": [{"company_name": a["company_name"], "job_title": a["job_title"], "status": a["status"], "adapter_name": a["adapter_name"]} for a in apps]},
        })

    wf_row = conn.execute("SELECT * FROM agent_workflows ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()
    if wf_row and any(k in q_low for k in ["workflow", "agent", "discover", "pipeline", "status"]):
        wf = _hydrate_workflow(wf_row)
        tool_results.append({
            "tool_name": "get_latest_workflow",
            "summary": wf["summary"],
            "data": {"workflow_id": wf["workflow_id"], "status": wf["status"], "metrics": wf["metrics"]},
        })

    # Log tool-grounded assistant execution
    wf_id = f"wf-asst-{uuid.uuid4().hex[:6]}"
    _record_step(conn, wf_id, f"tr-{uuid.uuid4().hex[:10]}", {
        "agent_name": "CareerAssistantAgent", "task_name": "career_assistant",
        "status": "ok", "confidence": 0.9,
        "summary": f"Executed {len(tool_results)} registered tool(s): {', '.join(t['tool_name'] for t in tool_results)}.",
    })
    conn.commit()
    return {"tools_used": [t["tool_name"] for t in tool_results], "tool_results": tool_results}


def get_agent_centre_overview(conn: sqlite3.Connection) -> dict[str, Any]:
    init_workflow_schema(conn)
    wf_rows = conn.execute("SELECT * FROM agent_workflows ORDER BY started_at DESC, rowid DESC LIMIT 15").fetchall()
    workflows = [_hydrate_workflow(r) for r in wf_rows]
    latest_wf = workflows[0] if workflows else None

    total_jobs = conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'open'").fetchone()[0]
    match_rows = conn.execute(
        "SELECT m.eligibility_status, m.overall_score FROM job_matches m JOIN jobs j ON j.id = m.job_id WHERE j.status = 'open'"
    ).fetchall()
    eligible = sum(1 for r in match_rows if r["eligibility_status"] == "meets")
    ineligible = sum(1 for r in match_rows if r["eligibility_status"] == "does_not_meet")
    needs_ver = len(match_rows) - eligible - ineligible
    strong = sum(1 for r in match_rows if r["eligibility_status"] == "meets" and (r["overall_score"] or 0) >= 70)
    waiting_apps = conn.execute(
        "SELECT COUNT(*) FROM applications WHERE status IN ('waiting_for_candidate','manual_action_required','ready_to_submit','submission_unverified')"
    ).fetchone()[0]

    tasks_done = conn.execute("SELECT COUNT(*) FROM background_tasks WHERE status = 'completed'").fetchone()[0]
    tasks_failed = conn.execute("SELECT COUNT(*) FROM background_tasks WHERE status IN ('failed','dead_letter')").fetchone()[0]
    last_logs = [dict(r) for r in conn.execute("SELECT * FROM agent_execution_logs ORDER BY created_at DESC LIMIT 25").fetchall()]

    return {
        "agents": AGENTS_CATALOG,
        "tools": TOOLS_CATALOG,
        "latest_workflow": latest_wf,
        "workflows": workflows,
        "live_summary": {
            "open_jobs": total_jobs,
            "eligible_count": eligible,
            "ineligible_count": ineligible,
            "needs_verification_count": needs_ver,
            "strong_matches_count": strong,
            "waiting_for_candidate": waiting_apps,
            "completed_tasks": tasks_done,
            "failed_tasks": tasks_failed,
        },
        "recent_logs": last_logs,
    }
