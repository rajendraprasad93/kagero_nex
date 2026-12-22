"""Deterministic Python eligibility rules engine.

A high fit score never overrides a failed mandatory eligibility criterion.
"""

from typing import Any

JLPT_RANK = {
    "none": 0,
    "not required": 0,
    "n5": 1,
    "n4": 2,
    "n3": 3,
    "n2": 4,
    "n1": 5,
    "native": 6,
}

ENGLISH_RANK = {
    "none": 0,
    "basic": 1,
    "conversational": 2,
    "business": 3,
    "fluent": 4,
    "native": 5,
}


def _normalize_jlpt(value: str) -> int | None:
    if not value:
        return None
    low = value.strip().lower()
    for token, rank in JLPT_RANK.items():
        if token in low:
            return rank
    return None


def _normalize_english(value: str) -> int | None:
    if not value:
        return None
    low = value.strip().lower()
    for token, rank in ENGLISH_RANK.items():
        if token in low:
            return rank
    return None


def evaluate_eligibility(candidate: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    """Return deterministic per-criterion checks and overall eligibility status."""
    checks: list[dict[str, str]] = []

    # 1. Education check
    edu_req = (job.get("education_requirement") or "").lower()
    educations = candidate.get("educations") or []
    if not edu_req or "not specified" in edu_req or "any" in edu_req:
        checks.append({
            "criterion": "Education",
            "status": "meets",
            "detail": "No strict degree restriction specified.",
        })
    elif educations:
        degree_blob = " ".join(
            f"{e.get('degree', '')} {e.get('major', '')}".lower() for e in educations
        )
        if any(k in edu_req for k in ["bachelor", "stem", "理工", "undergraduate", "degree", "学部"]):
            stem_hit = any(k in degree_blob for k in ["b.s", "b.e", "b.tech", "bachelor", "computer", "engineering", "ai", "data", "master", "m.s"])
            checks.append({
                "criterion": "Education",
                "status": "meets" if stem_hit else "needs_verification",
                "detail": "Verified STEM/bachelor degree found in profile." if stem_hit else f"Verify degree alignment with: {job.get('education_requirement')}",
            })
        else:
            checks.append({
                "criterion": "Education",
                "status": "needs_verification",
                "detail": f"Confirm degree meets: {job.get('education_requirement')}",
            })
    else:
        checks.append({
            "criterion": "Education",
            "status": "unknown",
            "detail": "No education records in candidate profile.",
        })

    # 2. Japanese proficiency check
    jp_req = job.get("jlpt_requirement") or "Unknown"
    req_rank = _normalize_jlpt(jp_req)
    jp_lang = next((l for l in (candidate.get("languages") or []) if "japanese" in l.get("language", "").lower() or "日本語" in l.get("language", "")), None)
    cand_rank = _normalize_jlpt(jp_lang.get("jlpt_level", "") or jp_lang.get("proficiency", "")) if jp_lang else 0

    if jp_req.lower() in {"none", "not required", "not specified"} or req_rank == 0:
        checks.append({
            "criterion": "Japanese Proficiency",
            "status": "meets",
            "detail": f"Job requirement: {jp_req}",
        })
    elif req_rank is None or jp_req.lower() == "unknown":
        checks.append({
            "criterion": "Japanese Proficiency",
            "status": "needs_verification",
            "detail": "Japanese requirement is unspecified in job posting.",
        })
    elif cand_rank is not None and cand_rank >= req_rank:
        checks.append({
            "criterion": "Japanese Proficiency",
            "status": "meets",
            "detail": f"Candidate {jp_lang.get('jlpt_level') or jp_lang.get('proficiency')} meets {jp_req}.",
        })
    else:
        cand_label = (jp_lang.get("jlpt_level") if jp_lang else "None") or "None"
        checks.append({
            "criterion": "Japanese Proficiency",
            "status": "does_not_meet",
            "detail": f"Job requires {jp_req}; candidate profile lists {cand_label}.",
        })

    # 3. English proficiency check
    en_req = job.get("english_requirement") or "Unknown"
    en_req_rank = _normalize_english(en_req)
    en_lang = next((l for l in (candidate.get("languages") or []) if "english" in l.get("language", "").lower()), None)
    en_cand_rank = _normalize_english(en_lang.get("proficiency", "")) if en_lang else 0
    if en_req_rank is None or en_req_rank == 0:
        checks.append({
            "criterion": "English Proficiency",
            "status": "meets",
            "detail": f"English requirement: {en_req}",
        })
    elif en_cand_rank is not None and en_cand_rank >= en_req_rank:
        checks.append({
            "criterion": "English Proficiency",
            "status": "meets",
            "detail": f"Candidate {en_lang.get('proficiency')} meets {en_req}.",
        })
    else:
        checks.append({
            "criterion": "English Proficiency",
            "status": "needs_verification",
            "detail": f"Confirm English level meets {en_req}.",
        })

    # 4. Work authorization / Visa sponsorship
    needs_sponsor = bool(candidate.get("requires_sponsorship", True))
    visa_status = (job.get("visa_sponsorship") or "unknown").lower()
    if not needs_sponsor:
        checks.append({
            "criterion": "Work Authorization",
            "status": "meets",
            "detail": "Candidate reports existing work authorization without sponsorship.",
        })
    elif visa_status == "yes":
        checks.append({
            "criterion": "Work Authorization",
            "status": "meets",
            "detail": "Employer explicitly mentions visa sponsorship availability.",
        })
    elif visa_status == "no":
        checks.append({
            "criterion": "Work Authorization",
            "status": "does_not_meet",
            "detail": "Employer explicitly states no visa sponsorship is available.",
        })
    else:
        checks.append({
            "criterion": "Work Authorization",
            "status": "needs_verification",
            "detail": "Visa sponsorship is not explicitly stated in the vacancy.",
        })

    # 5. Mandatory technical skills overlap
    cand_skills = {s.get("name", "").strip().lower() for s in (candidate.get("skills") or [])}
    req_skills = [s.strip() for s in (job.get("required_skills") or []) if s.strip()]
    if not req_skills:
        checks.append({
            "criterion": "Mandatory Skills",
            "status": "needs_verification",
            "detail": "Required skills list is empty; review original description.",
        })
    else:
        matched = [s for s in req_skills if s.lower() in cand_skills]
        ratio = len(matched) / len(req_skills)
        if ratio >= 0.5:
            checks.append({
                "criterion": "Mandatory Skills",
                "status": "meets",
                "detail": f"Matches {len(matched)}/{len(req_skills)} required skills.",
            })
        elif ratio > 0:
            checks.append({
                "criterion": "Mandatory Skills",
                "status": "needs_verification",
                "detail": f"Matches {len(matched)}/{len(req_skills)} required skills; review gaps.",
            })
        else:
            checks.append({
                "criterion": "Mandatory Skills",
                "status": "does_not_meet",
                "detail": f"Matches 0/{len(req_skills)} mandatory technical skills.",
            })

    # Aggregate status (strict: any does_not_meet blocks overall meets)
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
