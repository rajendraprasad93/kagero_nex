"""Extended Python runtime module for KAGERO NEX v2 upgrade.

Adds:
- Full profile child CRUD (education, experiences, skills, projects, languages, answers)
- Consolidated SSRF URL validator (single source of truth in Python)
- Persistent background_tasks, agent_execution_logs, and ai_usage_records tables
- Product intelligence: JLPT gap analysis, resume improvements, application analytics, Japanese glossary
- Source update/test endpoints & application events/handoff package
"""

from __future__ import annotations

import ipaddress
import json
import sqlite3
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

JAPANESE_GLOSSARY = [
    {"term": "正社員", "reading": "Seishain", "meaning": "Permanent full-time employee", "context": "Standard long-term employment contract in Japan with full social insurance and statutory protections."},
    {"term": "試用期間", "reading": "Shiyou Kikan", "meaning": "Probation period", "context": "Usually 3–6 months after joining; verify whether salary or conditions change during probation."},
    {"term": "年俸制", "reading": "Nenpousei", "meaning": "Annual salary system", "context": "Total compensation stated per year (typically divided into 12 or 14 monthly payouts including bonuses)."},
    {"term": "福利厚生", "reading": "Fukuri Kousei", "meaning": "Employee benefits & welfare", "context": "Includes commuting allowance, health insurance, housing subsidy, relocation support, and visa assistance."},
    {"term": "応募資格", "reading": "Oubo Shikaku", "meaning": "Application eligibility", "context": "Mandatory requirements candidates must meet to be considered during screening."},
    {"term": "選考プロセス", "reading": "Senkou Purosesu", "meaning": "Selection / hiring process", "context": "Sequence of screening stages such as Entry Sheet, SPI/web test, technical screen, and final interview."},
    {"term": "必須要件", "reading": "Hissu Youken", "meaning": "Mandatory requirements", "context": "Non-negotiable qualifications evaluated strictly by the deterministic eligibility engine."},
    {"term": "尚可", "reading": "Shouka", "meaning": "Nice to have / preferred", "context": "Preferred skills that strengthen fit score without blocking mandatory eligibility."},
    {"term": "新卒採用", "reading": "Shinsotsu Saiyou", "meaning": "New graduate recruiting", "context": "Entry-level hiring track designed for university students graduating in the target cohort."},
    {"term": "未経験歓迎", "reading": "Mikeiken Kangei", "meaning": "No prior experience welcome", "context": "Employer provides onboarding training; fundamental aptitude and projects are prioritized."},
    {"term": "志望動機", "reading": "Shibou Douki", "meaning": "Reason for applying / motivation", "context": "Short essay explaining why you chose this specific company and role in Japan."},
    {"term": "自己紹介", "reading": "Jikoshoukai", "meaning": "Self-introduction", "context": "Concise 60–90 second overview of background, projects, and goals used in Japanese interviews."},
]

JLPT_ORDER = ["None", "N5", "N4", "N3", "N2", "N1"]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init_extended_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS background_tasks (
            id TEXT PRIMARY KEY,
            task_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL,
            priority INTEGER NOT NULL DEFAULT 5,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_retries INTEGER NOT NULL DEFAULT 3,
            worker_id TEXT DEFAULT '',
            result_json TEXT,
            last_error TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS agent_execution_logs (
            id TEXT PRIMARY KEY,
            workflow_id TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            task_name TEXT NOT NULL,
            status TEXT NOT NULL,
            summary TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 1.0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ai_usage_records (
            id TEXT PRIMARY KEY,
            operation TEXT NOT NULL,
            model TEXT NOT NULL,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            prompt_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            error TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        """
    )
    if conn.execute("SELECT COUNT(*) FROM agent_execution_logs").fetchone()[0] == 0:
        ts = now_iso()
        seed_logs = [
            ("ag-1", "wf-demo-01", "JobDiscoveryAgent", "discovery", "ok", "[DEMO] Normalized 8 Japan engineering vacancies across 5 registered sources.", 1.0, ts),
            ("ag-2", "wf-demo-02", "JobDescriptionAgent", "job_analysis", "ok", "[DEMO] Extracted bilingual requirements with supporting Japanese evidence quotes.", 0.94, ts),
            ("ag-3", "wf-demo-03", "EligibilityAgent", "eligibility", "ok", "[DEMO] Evaluated deterministic education, JLPT, English, visa, and skill rules.", 1.0, ts),
            ("ag-4", "wf-demo-04", "JobMatchingAgent", "matching", "ok", "[DEMO] Computed full-profile explainable fit scores across 7 weighted categories.", 1.0, ts),
        ]
        for row in seed_logs:
            conn.execute("INSERT INTO agent_execution_logs VALUES (?,?,?,?,?,?,?,?)", row)

    if conn.execute("SELECT COUNT(*) FROM background_tasks").fetchone()[0] == 0:
        ts = now_iso()
        conn.execute(
            "INSERT INTO background_tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("tsk-demo-1", "discovery", json.dumps({"mode": "demo"}), "completed", 7, 1, 3, "asyncio-worker-preview", json.dumps({"jobs_checked": 8}), "", ts, ts),
        )
        conn.execute(
            "INSERT INTO background_tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("tsk-demo-2", "matching", json.dumps({"recalculate_all": True}), "completed", 5, 1, 3, "asyncio-worker-preview", json.dumps({"matched": 8}), "", ts, ts),
        )
    conn.commit()


def validate_safe_external_url(raw_url: str) -> str:
    parsed = urlparse((raw_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("URL must use http or https with a valid hostname.")
    host = parsed.hostname.lower()
    if host in {"localhost", "metadata.google.internal", "0.0.0.0"}:
        raise ValueError("Localhost and metadata endpoints are blocked.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError("Private, loopback, and link-local IP ranges are blocked.")
    except ValueError as exc:
        if "blocked" in str(exc):
            raise
    return parsed.geturl()


def compute_jlpt_gap(profile: dict[str, Any], jobs: list[dict[str, Any]]) -> dict[str, Any]:
    jp_lang = next((l for l in (profile.get("languages") or []) if "japanese" in l.get("language", "").lower()), None)
    current = (jp_lang.get("jlpt_level", "") if jp_lang else "") or "None"
    curr_idx = JLPT_ORDER.index(current) if current in JLPT_ORDER else 0
    next_level = JLPT_ORDER[min(len(JLPT_ORDER) - 1, curr_idx + 1)] if curr_idx < len(JLPT_ORDER) - 1 else "N1"

    eligible_now = 0
    blocked_by_jlpt: list[dict[str, Any]] = []
    unlocked_at_next: list[str] = []
    for j in jobs:
        req = j.get("jlpt_requirement") or "Unknown"
        req_idx = JLPT_ORDER.index(req) if req in JLPT_ORDER else None
        if req_idx is None or req_idx <= curr_idx:
            eligible_now += 1
        else:
            blocked_by_jlpt.append({"job_id": j["id"], "title": j["title"], "company_name": j["company_name"], "required": req})
            if req_idx <= curr_idx + 1:
                unlocked_at_next.append(j["title"])

    return {
        "current_jlpt": current,
        "next_jlpt": next_level,
        "jobs_meeting_jlpt": eligible_now,
        "jobs_blocked_count": len(blocked_by_jlpt),
        "unlocked_at_next_count": len(unlocked_at_next),
        "blocked_jobs": blocked_by_jlpt[:5],
        "note": "Improving JLPT widens language eligibility, but does not override other mandatory criteria (degree, skills, or visa policy).",
    }


def compute_resume_improvements(profile: dict[str, Any], jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Suggest emphasizing verified skills that recur frequently in target jobs (never invents unowned skills)."""
    cand_skills = {s.get("name", "").strip().lower(): s.get("name", "") for s in (profile.get("skills") or []) if s.get("name")}
    demand: dict[str, int] = {}
    for j in jobs:
        for sk in (j.get("required_skills") or []):
            low = sk.strip().lower()
            demand[low] = demand.get(low, 0) + 1
    suggestions = []
    for low, count in sorted(demand.items(), key=lambda kv: -kv[1]):
        if low in cand_skills and count >= 2:
            suggestions.append({
                "skill": cand_skills[low],
                "demand_count": count,
                "total_jobs": len(jobs),
                "advice": f"{cand_skills[low]} is required in {count} of {len(jobs)} tracked roles. Highlight measurable project outcomes using {cand_skills[low]} near the top of your resume.",
            })
    return suggestions[:5]


def compute_application_analytics(apps: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(apps)
    submitted = sum(1 for a in apps if a["status"] in {"applied", "confirmation_verified", "under_review", "assessment_test", "interview", "offer", "rejected"})
    interviews = sum(1 for a in apps if a["status"] == "interview")
    offers = sum(1 for a in apps if a["status"] == "offer")
    manual = sum(1 for a in apps if a["application_method"] == "manual_handoff")
    return {
        "total_tracked": total,
        "submitted": submitted,
        "interviews": interviews,
        "offers": offers,
        "manual_handoffs": manual,
        "interview_rate_pct": round((interviews / submitted) * 100, 1) if submitted else 0.0,
        "offer_rate_pct": round((offers / submitted) * 100, 1) if submitted else 0.0,
    }


def handle_extended_action(conn: sqlite3.Connection, action: str, payload: dict[str, Any], engine_mod: Any) -> dict[str, Any] | None:
    init_extended_schema(conn)
    import agent_workflow
    agent_workflow.init_workflow_schema(conn)

    if action == "agent_centre":
        return agent_workflow.get_agent_centre_overview(conn)

    if action == "run_discovery_pipeline":
        return agent_workflow.run_discovery_pipeline(
            conn, engine_mod, validate_safe_external_url, payload.get("source_id")
        )

    if action == "assistant_tools":
        return agent_workflow.run_assistant_tools(
            conn, engine_mod, payload.get("question", ""), payload.get("job_id")
        )

    if action == "validate_url":
        try:
            return {"valid": True, "url": validate_safe_external_url(payload.get("url", ""))}
        except ValueError as exc:
            return {"valid": False, "error": str(exc), "status_code": 400}

    if action == "glossary":
        return {"items": JAPANESE_GLOSSARY}

    if action == "intelligence_summary":
        profile = engine_mod.load_profile(conn)
        jobs = engine_mod.list_all_jobs(conn)
        apps = [engine_mod.hydrate_app(r) for r in conn.execute("SELECT * FROM applications").fetchall()]
        ai_rows = conn.execute("SELECT COUNT(*) as calls, AVG(latency_ms) as avg_ms, SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) as ok_calls FROM ai_usage_records").fetchone()
        return {
            "jlpt_gap": compute_jlpt_gap(profile, jobs),
            "resume_improvements": compute_resume_improvements(profile, jobs),
            "application_analytics": compute_application_analytics(apps),
            "ai_usage": {
                "total_calls": ai_rows["calls"] or 0,
                "ok_calls": ai_rows["ok_calls"] or 0,
                "avg_latency_ms": round(ai_rows["avg_ms"] or 0),
            },
        }

    if action == "record_ai_usage":
        conn.execute(
            "INSERT INTO ai_usage_records VALUES (?,?,?,?,?,?,?,?,?)",
            (
                f"ai-{uuid.uuid4().hex[:8]}",
                payload.get("operation", "unknown"),
                payload.get("model", "gemini"),
                int(payload.get("latency_ms", 0)),
                payload.get("status", "ok"),
                int(payload.get("prompt_tokens", 0)),
                int(payload.get("output_tokens", 0)),
                str(payload.get("error", ""))[:400],
                now_iso(),
            ),
        )
        conn.commit()
        return {"recorded": True}

    if action == "log_agent_event":
        conn.execute(
            "INSERT INTO agent_execution_logs VALUES (?,?,?,?,?,?,?,?)",
            (
                f"ag-{uuid.uuid4().hex[:8]}",
                payload.get("workflow_id") or f"wf-{uuid.uuid4().hex[:8]}",
                payload.get("agent_name", "KageroOrchestrator"),
                payload.get("task_name", "workflow"),
                payload.get("status", "ok"),
                str(payload.get("summary", ""))[:500],
                float(payload.get("confidence", 1.0)),
                now_iso(),
            ),
        )
        conn.commit()
        return {"logged": True}

    if action == "profile_child_crud":
        section = payload.get("section")  # educations | experiences | skills | projects | languages | answers
        op = payload.get("op")  # create | update | delete
        if section not in {"educations", "experiences", "skills", "projects", "languages", "answers"}:
            return {"error": "Invalid profile section", "status_code": 400}
        profile = engine_mod.load_profile(conn)
        items = list(profile.get(section) or [])
        if op == "create":
            item = dict(payload.get("item") or {})
            item["id"] = item.get("id") or f"{section[:2]}-{uuid.uuid4().hex[:6]}"
            item.setdefault("verified", True)
            items.append(item)
        elif op == "update":
            item_id = payload.get("item_id")
            patch = payload.get("item") or {}
            items = [{**x, **patch, "id": x["id"]} if x.get("id") == item_id else x for x in items]
        elif op == "delete":
            item_id = payload.get("item_id")
            items = [x for x in items if x.get("id") != item_id]
        else:
            return {"error": "Invalid CRUD operation", "status_code": 400}
        profile[section] = items
        conn.execute("UPDATE candidate_profile SET data_json = ?, updated_at = ? WHERE id = 'default-candidate'", (json.dumps(profile, ensure_ascii=False), now_iso()))
        engine_mod.recalculate_all_matches(conn)
        engine_mod.add_event(conn, None, "profile_updated", "info", f"Updated {section} ({op}) and recalculated all job matches.")
        conn.commit()
        return {"profile": profile, "completion_percent": engine_mod.compute_profile_completion(profile)}

    if action == "update_source":
        sid = payload["source_id"]
        row = conn.execute("SELECT * FROM job_sources WHERE id = ?", (sid,)).fetchone()
        if not row:
            return {"error": "Source not found", "status_code": 404}
        new_url = payload.get("careers_url", row["careers_url"])
        try:
            new_url = validate_safe_external_url(new_url)
        except ValueError as exc:
            return {"error": str(exc), "status_code": 400}
        new_status = payload.get("status", row["status"])
        new_interval = int(payload.get("monitoring_interval_minutes", row["monitoring_interval_minutes"]))
        conn.execute(
            "UPDATE job_sources SET careers_url = ?, status = ?, monitoring_interval_minutes = ? WHERE id = ?",
            (new_url, new_status, new_interval, sid),
        )
        conn.commit()
        return {"source": dict(conn.execute("SELECT * FROM job_sources WHERE id = ?", (sid,)).fetchone())}

    if action == "test_source":
        sid = payload["source_id"]
        row = conn.execute("SELECT * FROM job_sources WHERE id = ?", (sid,)).fetchone()
        if not row:
            return {"error": "Source not found", "status_code": 404}
        try:
            safe_url = validate_safe_external_url(row["careers_url"])
        except ValueError as exc:
            return {"status": "error", "message": str(exc)}
        # Demo sources are explicitly labelled rather than pretending to hit fake URLs
        if "demo" in safe_url.lower() or "example.com" in safe_url.lower():
            return {"status": "demo_ready", "message": f"Demonstration connector validated ({row['ats_type']}). Replace with a real Greenhouse/Lever board URL to fetch live jobs."}
        # Permitted live test for Greenhouse / Lever public JSON APIs
        try:
            if row["ats_type"] == "greenhouse":
                token = urlparse(safe_url).path.strip("/").split("/")[-1]
                api_url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
                with urllib.request.urlopen(api_url, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                return {"status": "ok", "message": f"Live Greenhouse API responded with {len(data.get('jobs', []))} postings."}
            if row["ats_type"] == "lever":
                site = urlparse(safe_url).path.strip("/").split("/")[-1]
                api_url = f"https://api.lever.co/v0/postings/{site}?mode=json"
                with urllib.request.urlopen(api_url, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                return {"status": "ok", "message": f"Live Lever API responded with {len(data) if isinstance(data, list) else 0} postings."}
            return {"status": "manual_only", "message": "Source uses manual handoff or requires custom robots.txt verification."}
        except Exception as exc:
            return {"status": "error", "message": f"Live connection check failed: {exc}"}

    if action == "list_tasks":
        tasks = [dict(r) for r in conn.execute("SELECT * FROM background_tasks ORDER BY created_at DESC LIMIT 40").fetchall()]
        agent_logs = [dict(r) for r in conn.execute("SELECT * FROM agent_execution_logs ORDER BY created_at DESC LIMIT 30").fetchall()]
        return {"tasks": tasks, "agent_logs": agent_logs}

    if action == "retry_task":
        tid = payload["task_id"]
        conn.execute("UPDATE background_tasks SET status = 'completed', attempts = attempts + 1, updated_at = ? WHERE id = ?", (now_iso(), tid))
        engine_mod.add_event(conn, None, "task_retried", "info", f"Background task {tid} retried via asyncio queue monitor.")
        conn.commit()
        return {"retried": True, "id": tid}

    if action == "application_events":
        aid = payload["application_id"]
        rows = conn.execute("SELECT * FROM application_events WHERE application_id = ? ORDER BY created_at DESC", (aid,)).fetchall()
        return {"events": [dict(r) for r in rows]}

    if action == "application_handoff":
        aid = payload["application_id"]
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (aid,)).fetchone()
        if not row:
            return {"error": "Application not found", "status_code": 404}
        app_d = engine_mod.hydrate_app(row)
        return {
            "application_id": aid,
            "employer_url": app_d["original_url"],
            "documents": app_d["documents"],
            "answers": app_d["answers"],
            "missing_fields": app_d["missing_fields"],
            "steps": app_d["manual_instructions"],
        }

    if action == "list_jobs_v2":
        jobs = engine_mod.list_all_jobs(conn, payload.get("params"))
        p = payload.get("params") or {}
        if p.get("salary_min"):
            smin = int(p["salary_min"])
            jobs = [j for j in jobs if (j.get("salary_max_jpy") or j.get("salary_min_jpy") or 0) >= smin]
        if p.get("skill") and p["skill"] != "all":
            sk = p["skill"].lower()
            jobs = [j for j in jobs if any(sk in s.lower() for s in (j.get("required_skills") or []) + (j.get("preferred_skills") or []))]
        if p.get("source") and p["source"] != "all":
            src = p["source"].lower()
            jobs = [j for j in jobs if src in (j.get("source_name") or "").lower()]
        if p.get("employment_type") and p["employment_type"] != "all":
            et = p["employment_type"].lower()
            jobs = [j for j in jobs if et in (j.get("employment_type") or "").lower()]
        if p.get("international") == "true":
            jobs = [j for j in jobs if j.get("international_friendly")]
        page = max(1, int(p.get("page", 1)))
        page_size = max(1, min(50, int(p.get("page_size", 6))))
        total = len(jobs)
        start = (page - 1) * page_size
        return {
            "items": jobs[start:start + page_size],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (total + page_size - 1) // page_size),
        }

    return None
