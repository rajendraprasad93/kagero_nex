"""Weighted job-fit matching engine built on the COMPLETE verified candidate profile."""

from typing import Any
from app.services.eligibility_service import evaluate_eligibility

DEFAULT_WEIGHTS: dict[str, float] = {
    "technical_skills": 0.30,
    "experience": 0.15,
    "project_relevance": 0.15,
    "education": 0.10,
    "language_proficiency": 0.15,
    "career_alignment": 0.10,
    "location_preferences": 0.05,
}


def calculate_match(
    candidate: dict[str, Any],
    job: dict[str, Any],
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Calculate explainable fit score (0–100) keeping mandatory eligibility strictly separate."""
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    total_w = sum(max(0.0, float(v)) for v in w.values()) or 1.0
    norm_w = {k: max(0.0, float(v)) / total_w for k, v in w.items()}

    elig = evaluate_eligibility(candidate, job)
    cand_skills = {s.get("name", "").strip().lower() for s in (candidate.get("skills") or []) if s.get("name")}
    req_skills = [s.strip() for s in (job.get("required_skills") or []) if s.strip()]
    pref_skills = [s.strip() for s in (job.get("preferred_skills") or []) if s.strip()]

    matched_req = [s for s in req_skills if s.lower() in cand_skills]
    missing_req = [s for s in req_skills if s.lower() not in cand_skills]
    matched_pref = [s for s in pref_skills if s.lower() in cand_skills]

    # Fixed preferred-skill bonus edge case: when preferred_skills is empty, award full 100% weight to required skills
    if req_skills:
        if pref_skills:
            tech_score = int(min(100, (len(matched_req) / len(req_skills)) * 82 + (len(matched_pref) / len(pref_skills)) * 18))
        else:
            tech_score = int(min(100, (len(matched_req) / len(req_skills)) * 100))
    elif pref_skills:
        tech_score = int(min(100, 60 + (len(matched_pref) / len(pref_skills)) * 40))
    else:
        tech_score = 65

    experiences = candidate.get("experiences") or []
    if job.get("new_grad_eligible") and candidate.get("career_stage") == "new_graduate":
        exp_score = 94
    elif experiences:
        exp_score = min(95, 65 + len(experiences) * 12)
    else:
        exp_score = 52

    projects = candidate.get("projects") or []
    project_text = " ".join(
        f"{p.get('title', '')} {p.get('description', '')} {' '.join(p.get('technologies') or [])}".lower()
        for p in projects
    )
    if projects and req_skills:
        proj_hits = sum(1 for s in req_skills if s.lower() in project_text)
        proj_score = int(min(98, 50 + (proj_hits / len(req_skills)) * 48))
    elif projects:
        proj_score = 72
    else:
        proj_score = 45

    edu_check = next((c for c in elig["checks"] if c["criterion"] == "Education"), None)
    edu_score = 95 if edu_check and edu_check["status"] == "meets" else (70 if edu_check and edu_check["status"] == "needs_verification" else 40)

    jp_check = next((c for c in elig["checks"] if c["criterion"] == "Japanese Proficiency"), None)
    en_check = next((c for c in elig["checks"] if c["criterion"] == "English Proficiency"), None)
    lang_parts = [95 if c["status"] == "meets" else (68 if c["status"] == "needs_verification" else 30) for c in (jp_check, en_check) if c]
    lang_score = int(sum(lang_parts) / max(1, len(lang_parts)))

    desired_titles = [t.lower() for t in ((candidate.get("preferences") or {}).get("desired_titles") or [])]
    job_title_low = (job.get("title") or "").lower()
    career_score = 92 if any(t in job_title_low or any(tok in job_title_low for tok in t.split() if len(tok) > 2) for t in desired_titles) else 62

    pref_locs = [l.lower() for l in (candidate.get("preferred_jp_locations") or (candidate.get("preferences") or {}).get("locations") or [])]
    job_loc_low = (job.get("location") or "").lower()
    loc_score = 96 if any(l in job_loc_low for l in pref_locs) or "remote" in (job.get("work_style") or "").lower() else 60

    category_scores = {
        "technical_skills": tech_score,
        "experience": exp_score,
        "project_relevance": proj_score,
        "education": edu_score,
        "language_proficiency": lang_score,
        "career_alignment": career_score,
        "location_preferences": loc_score,
    }

    overall = int(round(sum(category_scores[k] * norm_w[k] for k in category_scores)))
    strengths = []
    if matched_req:
        strengths.append(f"Verified required skills: {', '.join(matched_req[:5])}")
    if matched_pref:
        strengths.append(f"Bonus preferred skills: {', '.join(matched_pref[:3])}")
    if job.get("new_grad_eligible") and candidate.get("career_stage") == "new_graduate":
        strengths.append("Accepts new graduate candidates matching your career stage.")
    if job.get("visa_sponsorship") == "yes":
        strengths.append("Explicit visa sponsorship support indicated.")

    skill_gaps = [f"Missing listed requirement: {s}" for s in missing_req[:5]]
    if jp_check and jp_check["status"] == "does_not_meet":
        skill_gaps.insert(0, jp_check["detail"])

    explanation = (
        f"Overall fit {overall}/100 ({elig['eligibility_status'].replace('_', ' ')}). "
        f"Strongest alignment in technical skills ({tech_score}) and language proficiency ({lang_score})."
    )
    if elig["eligibility_status"] == "does_not_meet":
        explanation += " Note: A mandatory eligibility check failed and overrides the numeric fit score."

    return {
        "overall_score": max(0, min(100, overall)),
        "eligibility_status": elig["eligibility_status"],
        "category_scores": category_scores,
        "eligibility_checks": elig["checks"],
        "matched_skills": matched_req + matched_pref,
        "missing_skills": missing_req,
        "strengths": strengths,
        "skill_gaps": skill_gaps,
        "explanation": explanation,
    }
