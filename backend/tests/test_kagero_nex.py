"""Automated tests for KAGERO NEX v2: eligibility, matching edge cases, profile CRUD, SSRF consolidation, intelligence, tasks, and confirmation guards."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import runtime_engine as eng
import runtime_extensions as ext


SAMPLE_CANDIDATE = {
    "career_stage": "new_graduate",
    "requires_sponsorship": True,
    "preferred_jp_locations": ["Tokyo"],
    "educations": [{"degree": "B.Tech", "major": "Artificial Intelligence"}],
    "skills": [{"name": "Python"}, {"name": "PyTorch"}, {"name": "FastAPI"}],
    "languages": [
        {"language": "Japanese", "jlpt_level": "N2", "proficiency": "Business"},
        {"language": "English", "proficiency": "Fluent"},
    ],
    "projects": [{"title": "NLP Service", "description": "FastAPI PyTorch API", "technologies": ["Python", "FastAPI"]}],
    "experiences": [],
    "preferences": {"desired_titles": ["AI Engineer"]},
}


def test_mandatory_eligibility_overrides_high_fit_score():
    job = {
        "title": "AI Engineer", "location": "Tokyo", "work_style": "hybrid",
        "required_skills": ["Python", "PyTorch", "FastAPI"], "preferred_skills": [],
        "education_requirement": "STEM Bachelor's", "jlpt_requirement": "N1",
        "english_requirement": "Business", "new_grad_eligible": True, "visa_sponsorship": "no",
    }
    match = eng.compute_match(SAMPLE_CANDIDATE, job, eng.DEFAULT_WEIGHTS)
    assert match["eligibility_status"] == "does_not_meet"
    assert "overrides" in match["explanation"].lower()


def test_preferred_skill_bonus_edge_case_fixed():
    job = {
        "title": "AI Engineer", "location": "Tokyo", "work_style": "hybrid",
        "required_skills": ["Python", "PyTorch", "FastAPI"], "preferred_skills": [],
        "education_requirement": "STEM Bachelor's", "jlpt_requirement": "N2",
        "english_requirement": "Business", "new_grad_eligible": True, "visa_sponsorship": "yes",
    }
    match = eng.compute_match(SAMPLE_CANDIDATE, job, eng.DEFAULT_WEIGHTS)
    assert match["category_scores"]["technical_skills"] == 100
    assert match["eligibility_status"] == "meets"


def test_consolidated_ssrf_blocks_private_and_metadata():
    for bad in ("http://localhost:8000", "http://127.0.0.1/admin", "http://169.254.169.254/latest/meta-data", "file:///etc/passwd"):
        res = eng.handle_action("validate_url", {"url": bad})
        assert res["valid"] is False
    ok = eng.handle_action("validate_url", {"url": "https://boards.greenhouse.io/example"})
    assert ok["valid"] is True


def test_profile_child_crud_and_recalc():
    created = eng.handle_action("profile_child_crud", {
        "section": "educations", "op": "create",
        "item": {"institution": "Test University", "degree": "M.S.", "major": "Robotics", "start_date": "2026-04", "graduation_date": "2028-03", "gpa_or_percentage": "3.9/4.0"},
    })
    assert any(e["institution"] == "Test University" for e in created["profile"]["educations"])
    edu_id = next(e["id"] for e in created["profile"]["educations"] if e["institution"] == "Test University")
    eng.handle_action("profile_child_crud", {"section": "educations", "op": "delete", "item_id": edu_id})


def test_intelligence_summary_and_glossary():
    intel = eng.handle_action("intelligence_summary", {})
    assert "jlpt_gap" in intel and intel["jlpt_gap"]["current_jlpt"] == "N2"
    assert isinstance(intel["resume_improvements"], list)
    assert "interview_rate_pct" in intel["application_analytics"]
    gloss = eng.handle_action("glossary", {})
    assert any(g["term"] == "正社員" for g in gloss["items"])


def test_pagination_v2_and_filters():
    p1 = eng.handle_action("list_jobs_v2", {"params": {"page": 1, "page_size": 3}})
    assert len(p1["items"]) == 3
    assert p1["total_pages"] >= 2


def test_deduplication_and_adapters():
    a = eng.compute_fingerprint("Sakura AI", "AI Engineer", "Tokyo", "https://boards.greenhouse.io/sakura/jobs/123/")
    b = eng.compute_fingerprint("  sakura ai ", "AI  Engineer", "tokyo", "https://boards.greenhouse.io/sakura/jobs/123?utm=test")
    assert a == b
    assert eng.select_adapter("greenhouse", "https://boards.greenhouse.io/x/1")["name"] == "GreenhouseAdapter"
    assert eng.select_adapter("workday", "https://corp.myworkdayjobs.com/x")["supported"] is False


def test_tasks_agent_logs_and_unverified_guard():
    q = eng.handle_action("list_tasks", {})
    assert len(q["tasks"]) >= 1
    assert len(q["agent_logs"]) >= 1
    apps = eng.handle_action("list_applications", {})["items"]
    upd = eng.handle_action("update_application", {"application_id": apps[0]["id"], "status": "confirmation_verified", "confirmation_reference": ""})
    assert upd["application"]["status"] == "submission_unverified"
    eng.handle_action("reset_demo_data", {})


import agent_workflow as aw


def test_orchestrator_discovery_pipeline_chains_agents():
    res = eng.handle_action("run_discovery_pipeline", {})
    wf = res["workflow"]
    assert wf["workflow_type"] == "discovery_pipeline"
    assert wf["status"] == "completed"
    assert wf["trace_id"].startswith("tr-")
    assert len(wf["steps"]) == 5
    names = [s["agent_name"] for s in wf["steps"]]
    assert names == [
        "JobDiscoveryAgent",
        "JobDescriptionAgent",
        "CandidateProfileAgent",
        "EligibilityAgent",
        "JobMatchingAgent",
    ]
    assert wf["metrics"]["sources_checked"] >= 1
    centre = eng.handle_action("agent_centre", {})
    assert len(centre["agents"]) == 9
    assert len(centre["tools"]) >= 8
    assert centre["latest_workflow"]["workflow_id"] == wf["workflow_id"]


def test_career_assistant_invokes_registered_tools():
    res = eng.handle_action("assistant_tools", {"question": "Find AI Engineer jobs for fresh graduate and show pending applications and missing skills"})
    used = set(res["tools_used"])
    assert "get_candidate_profile" in used
    assert "search_jobs" in used
    assert "get_missing_skills" in used
    assert "get_pending_applications" in used


def test_requirement_extraction_never_invents_visa_or_jlpt():
    parsed = aw._extract_deterministic_requirements("Backend Engineer", "Build APIs with Python and FastAPI in Tokyo.")
    assert "Python" in parsed["required_skills"]
    assert "FastAPI" in parsed["required_skills"]
    assert parsed["visa_sponsorship"] == "unknown"
    assert parsed["jlpt_requirement"] == "Unknown"


def test_live_ats_connector_blocks_ssrf_and_labels_demo():
    status, items, msg = aw.fetch_live_ats_jobs(
        {"company_name": "Evil", "ats_type": "greenhouse", "careers_url": "http://169.254.169.254/latest/meta-data"},
        ext.validate_safe_external_url,
    )
    assert status == "error" and items == []
    status2, items2, msg2 = aw.fetch_live_ats_jobs(
        {"company_name": "Demo Corp", "ats_type": "greenhouse", "careers_url": "https://boards.greenhouse.io/demo-corp"},
        ext.validate_safe_external_url,
    )
    assert status2 == "demo_ready" and items2 == []


if __name__ == "__main__":
    test_mandatory_eligibility_overrides_high_fit_score()
    test_preferred_skill_bonus_edge_case_fixed()
    test_consolidated_ssrf_blocks_private_and_metadata()
    test_profile_child_crud_and_recalc()
    test_intelligence_summary_and_glossary()
    test_pagination_v2_and_filters()
    test_deduplication_and_adapters()
    test_tasks_agent_logs_and_unverified_guard()
    test_orchestrator_discovery_pipeline_chains_agents()
    test_career_assistant_invokes_registered_tools()
    test_requirement_extraction_never_invents_visa_or_jlpt()
    test_live_ats_connector_blocks_ssrf_and_labels_demo()
    print("All 12 KAGERO NEX agentic backend unit tests passed.")
