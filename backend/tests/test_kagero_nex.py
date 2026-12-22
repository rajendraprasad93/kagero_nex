"""Automated tests for KAGERO NEX eligibility, matching, deduplication, adapters, and confirmation rules."""

import sys
from pathlib import Path

# Allow running directly from /backend or repo root
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import runtime_engine as eng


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
        "title": "AI Engineer",
        "location": "Tokyo",
        "work_style": "hybrid",
        "required_skills": ["Python", "PyTorch", "FastAPI"],
        "preferred_skills": [],
        "education_requirement": "STEM Bachelor's",
        "jlpt_requirement": "N1",
        "english_requirement": "Business",
        "new_grad_eligible": True,
        "visa_sponsorship": "no",
    }
    match = eng.compute_match(SAMPLE_CANDIDATE, job, eng.DEFAULT_WEIGHTS)
    assert match["eligibility_status"] == "does_not_meet"
    assert "overrides" in match["explanation"].lower()


def test_eligible_match_passes():
    job = {
        "title": "AI Engineer",
        "location": "Tokyo",
        "work_style": "hybrid",
        "required_skills": ["Python", "PyTorch", "FastAPI"],
        "preferred_skills": [],
        "education_requirement": "STEM Bachelor's",
        "jlpt_requirement": "N2",
        "english_requirement": "Business",
        "new_grad_eligible": True,
        "visa_sponsorship": "yes",
    }
    match = eng.compute_match(SAMPLE_CANDIDATE, job, eng.DEFAULT_WEIGHTS)
    assert match["eligibility_status"] == "meets"
    assert match["overall_score"] >= 80


def test_deduplication_fingerprint_is_stable():
    a = eng.compute_fingerprint("Sakura AI", "AI Engineer", "Tokyo", "https://boards.greenhouse.io/sakura/jobs/123/")
    b = eng.compute_fingerprint("  sakura ai ", "AI  Engineer", "tokyo", "https://boards.greenhouse.io/sakura/jobs/123?utm=test")
    assert a == b


def test_adapter_selection_and_manual_handoff():
    assert eng.select_adapter("greenhouse", "https://boards.greenhouse.io/x/1")["name"] == "GreenhouseAdapter"
    assert eng.select_adapter("workday", "https://corp.myworkdayjobs.com/x")["supported"] is False
    assert eng.select_adapter("japanese_recruitment", "https://herp.careers/x")["method"] == "manual_handoff"
    assert eng.select_adapter("custom", "https://unknown.example.com/jobs")["name"] == "ManualHandoffAdapter"


def test_resume_fact_parser():
    sample = "Contact: test.dev@example.com | JLPT N2 | Python, FastAPI, Docker, ESP32 | https://github.com/exampledev"
    facts = eng.parse_resume_facts(sample)
    assert facts["email"] == "test.dev@example.com"
    assert facts["jlpt_level"] == "N2"
    assert "Python" in facts["detected_skills"]
    assert "ESP32" in facts["detected_skills"]


def test_unverified_confirmation_guard():
    res = eng.handle_action("list_applications", {})
    assert isinstance(res["items"], list)
    app_id = res["items"][0]["id"]
    # Trying to set confirmation_verified without a confirmation_reference must downgrade to submission_unverified
    upd = eng.handle_action("update_application", {"application_id": app_id, "status": "confirmation_verified", "confirmation_reference": ""})
    assert upd["application"]["status"] == "submission_unverified"
    # Reset demo data so DB stays tidy
    eng.handle_action("reset_demo_data", {})


if __name__ == "__main__":
    test_mandatory_eligibility_overrides_high_fit_score()
    test_eligible_match_passes()
    test_deduplication_fingerprint_is_stable()
    test_adapter_selection_and_manual_handoff()
    test_resume_fact_parser()
    test_unverified_confirmation_guard()
    print("All 6 KAGERO NEX backend unit tests passed.")
