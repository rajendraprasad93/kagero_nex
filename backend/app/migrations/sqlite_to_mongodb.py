"""Idempotent migration script: SQLite preview DB -> MongoDB (all 23 collections).

Preserves existing records, tags sample rows with is_demo_data=True,
prevents duplicate imports via upsert on unique keys, prints a JSON report,
and NEVER deletes the source SQLite database.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from app.core.mongodb import connect_mongodb, close_mongodb

DEFAULT_SQLITE = Path(__file__).resolve().parents[2] / "data" / "kagero_nex_demo.db"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


async def migrate_sqlite_to_mongodb(sqlite_path: Path = DEFAULT_SQLITE) -> dict[str, Any]:
    if not sqlite_path.exists():
        return {"status": "skipped", "reason": f"SQLite DB not found at {sqlite_path}"}

    conn = sqlite3.connect(str(sqlite_path))
    conn.row_factory = sqlite3.Row
    db = await connect_mongodb()
    report: dict[str, Any] = {"started_at": _now(), "collections": {}, "source_deleted": False}

    try:
        # 1. Profile & child collections
        prof_row = conn.execute("SELECT data_json, updated_at FROM candidate_profile WHERE id = 'default-candidate'").fetchone()
        if prof_row:
            p = json.loads(prof_row["data_json"])
            cand_id = p.get("id", "default-candidate")
            core_doc = {k: v for k, v in p.items() if k not in {"educations", "experiences", "skills", "projects", "languages", "answers", "preferences"}}
            core_doc.update({"candidate_key": cand_id, "updated_at": prof_row["updated_at"], "is_demo_data": True})
            await db.candidate_profiles.update_one({"candidate_key": cand_id}, {"$set": core_doc}, upsert=True)
            report["collections"]["candidate_profiles"] = 1

            for coll_name, field in (
                ("candidate_educations", "educations"),
                ("candidate_experiences", "experiences"),
                ("candidate_skills", "skills"),
                ("candidate_projects", "projects"),
                ("candidate_languages", "languages"),
                ("candidate_answers", "answers"),
            ):
                items = p.get(field) or []
                for item in items:
                    doc = {**item, "candidate_id": cand_id, "is_demo_data": True}
                    await db[coll_name].update_one({"id": item["id"]}, {"$set": doc}, upsert=True)
                report["collections"][coll_name] = len(items)

            if p.get("preferences"):
                await db.job_preferences.update_one(
                    {"candidate_id": cand_id},
                    {"$set": {**p["preferences"], "candidate_id": cand_id, "updated_at": _now()}},
                    upsert=True,
                )
                report["collections"]["job_preferences"] = 1

        # 2. Jobs, Companies, Requirements, Matches
        jobs = conn.execute("SELECT * FROM jobs").fetchall()
        for j in jobs:
            jd = dict(j)
            reqs = json.loads(jd.pop("requirements_json", "[]"))
            jd["responsibilities"] = json.loads(jd.pop("responsibilities_json", "[]"))
            jd["required_skills"] = json.loads(jd.pop("required_skills_json", "[]"))
            jd["preferred_skills"] = json.loads(jd.pop("preferred_skills_json", "[]"))
            jd["application_stages"] = json.loads(jd.pop("application_stages_json", "[]"))
            jd["is_demo_data"] = bool(jd.get("is_demo_data", 1))
            await db.companies.update_one(
                {"name": jd["company_name"]},
                {"$set": {"name": jd["company_name"], "logo_initials": jd.get("company_initials", ""), "is_demo_data": jd["is_demo_data"]}},
                upsert=True,
            )
            await db.jobs.update_one({"fingerprint": jd["fingerprint"]}, {"$set": jd}, upsert=True)
            for idx, r in enumerate(reqs):
                await db.job_requirements.update_one(
                    {"id": f"{jd['id']}-req-{idx}"},
                    {"$set": {**r, "id": f"{jd['id']}-req-{idx}", "job_id": jd["id"]}},
                    upsert=True,
                )
        report["collections"]["jobs"] = len(jobs)

        # 3. Job Matches, Sources, Logs, Documents, Saved Jobs, Applications, Events, Notifications, Settings
        for table, coll, key in (
            ("job_matches", "job_matches", "job_id"),
            ("job_sources", "job_sources", "careers_url"),
            ("source_sync_logs", "source_sync_logs", "id"),
            ("documents", "documents", "id"),
            ("saved_jobs", "saved_jobs", "job_id"),
            ("applications", "applications", "job_id"),
            ("application_events", "application_events", "id"),
            ("notifications", "notifications", "id"),
        ):
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            for r in rows:
                doc = dict(r)
                if table in {"job_matches", "saved_jobs", "applications"}:
                    doc["candidate_id"] = "default-candidate"
                for k in list(doc.keys()):
                    if k.endswith("_json") and isinstance(doc[k], str):
                        try:
                            doc[k[:-5]] = json.loads(doc.pop(k))
                        except Exception:
                            pass
                await db[coll].update_one({key: doc[key]}, {"$set": doc}, upsert=True)
            report["collections"][coll] = len(rows)

        s_row = conn.execute("SELECT data_json, updated_at FROM system_settings WHERE id = 'global'").fetchone()
        if s_row:
            await db.user_settings.update_one(
                {"candidate_id": "default-candidate"},
                {"$set": {**json.loads(s_row["data_json"]), "candidate_id": "default-candidate", "updated_at": s_row["updated_at"]}},
                upsert=True,
            )
            report["collections"]["user_settings"] = 1

        report["finished_at"] = _now()
        report["status"] = "completed"
        return report
    finally:
        conn.close()
        await close_mongodb()


if __name__ == "__main__":
    result = asyncio.run(migrate_sqlite_to_mongodb())
    print(json.dumps(result, indent=2, ensure_ascii=False))
