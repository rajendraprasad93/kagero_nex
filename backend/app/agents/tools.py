"""Central Tool Registry for KAGERO NEX agents (especially Agent 8 Career Assistant & Agent 9 Orchestrator)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from app.agents.contracts import AgentToolSpec, AssistantToolCallResult

ToolHandler = Callable[[dict[str, Any], Any], Awaitable[AssistantToolCallResult]]


class RegisteredTool:
    def __init__(self, spec: AgentToolSpec, handler: ToolHandler) -> None:
        self.spec = spec
        self.handler = handler


class AgentToolRegistry:
    """Explicit registry of permitted, auditable backend tools available to agents."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, spec: AgentToolSpec, handler: ToolHandler) -> None:
        self._tools[spec.name] = RegisteredTool(spec=spec, handler=handler)

    def list_specs(self) -> list[dict[str, Any]]:
        return [t.spec.model_dump() for t in self._tools.values()]

    def has_tool(self, name: str) -> bool:
        return name in self._tools

    async def invoke(self, name: str, params: dict[str, Any], db: Any = None) -> AssistantToolCallResult:
        tool = self._tools.get(name)
        if not tool:
            raise ValueError(f"Unregistered agent tool: {name}")
        return await tool.handler(params, db)


def build_default_tool_registry() -> AgentToolRegistry:
    """Register core read/write tools backed by deterministic Python services and MongoDB."""
    from app.services.eligibility_service import evaluate_eligibility
    from app.services.matching_service import calculate_match

    reg = AgentToolRegistry()

    async def _get_candidate_profile(params: dict[str, Any], db: Any) -> AssistantToolCallResult:
        if db is None:
            return AssistantToolCallResult(tool_name="get_candidate_profile", summary="Database unavailable.", data={})
        profile = await db.candidate_profiles.find_one({"candidate_key": "default-candidate"}, {"_id": 0})
        return AssistantToolCallResult(
            tool_name="get_candidate_profile",
            summary=f"Loaded verified profile for {profile.get('full_name', 'candidate')}." if profile else "No profile found.",
            data={"profile": profile or {}},
        )

    async def _search_jobs(params: dict[str, Any], db: Any) -> AssistantToolCallResult:
        if db is None:
            return AssistantToolCallResult(tool_name="search_jobs", summary="Database unavailable.", data={"items": []})
        query: dict[str, Any] = {"status": "open"}
        if params.get("new_grad"):
            query["new_grad_eligible"] = True
        if params.get("jlpt"):
            query["jlpt_requirement"] = {"$in": ["None", params["jlpt"]]}
        if params.get("keyword"):
            kw = str(params["keyword"]).strip()
            query["$or"] = [
                {"title": {"$regex": kw, "$options": "i"}},
                {"description_en": {"$regex": kw, "$options": "i"}},
                {"required_skills": {"$regex": kw, "$options": "i"}},
            ]
        docs = await db.jobs.find(query, {"_id": 0}).limit(int(params.get("limit", 10))).to_list(length=20)
        return AssistantToolCallResult(
            tool_name="search_jobs",
            summary=f"Found {len(docs)} matching open roles.",
            data={"items": [{"id": d.get("id"), "title": d.get("title"), "company_name": d.get("company_name"), "location": d.get("location"), "jlpt_requirement": d.get("jlpt_requirement")} for d in docs]},
        )

    async def _retrieve_job_details(params: dict[str, Any], db: Any) -> AssistantToolCallResult:
        if db is None:
            return AssistantToolCallResult(tool_name="retrieve_job_details", summary="Database unavailable.", data={})
        job = await db.jobs.find_one({"id": params.get("job_id")}, {"_id": 0})
        return AssistantToolCallResult(
            tool_name="retrieve_job_details",
            summary=f"Loaded {job.get('title')} at {job.get('company_name')}." if job else "Job not found.",
            data={"job": job or {}},
        )

    async def _evaluate_eligibility_tool(params: dict[str, Any], db: Any) -> AssistantToolCallResult:
        res = evaluate_eligibility(params.get("candidate", {}), params.get("job", {}))
        return AssistantToolCallResult(
            tool_name="evaluate_eligibility",
            summary=f"Deterministic eligibility: {res['eligibility_status']}.",
            data=res,
        )

    async def _calculate_match_tool(params: dict[str, Any], db: Any) -> AssistantToolCallResult:
        res = calculate_match(params.get("candidate", {}), params.get("job", {}), params.get("weights"))
        return AssistantToolCallResult(
            tool_name="calculate_job_match",
            summary=f"Fit score {res['overall_score']}/100 ({res['eligibility_status']}).",
            data=res,
        )

    async def _get_pending_applications(params: dict[str, Any], db: Any) -> AssistantToolCallResult:
        if db is None:
            return AssistantToolCallResult(tool_name="get_pending_applications", summary="Database unavailable.", data={"items": []})
        apps = await db.applications.find(
            {"status": {"$in": ["ready_to_apply", "preparing_application", "filling_application", "waiting_for_candidate", "ready_to_submit", "manual_action_required", "submission_unverified"]}},
            {"_id": 0},
        ).to_list(length=50)
        return AssistantToolCallResult(
            tool_name="get_pending_applications",
            summary=f"Retrieved {len(apps)} pending or manual-action applications.",
            data={"items": apps},
        )

    reg.register(
        AgentToolSpec(name="get_candidate_profile", description="Load the candidate's verified profile and preferences.", category="profile"),
        _get_candidate_profile,
    )
    reg.register(
        AgentToolSpec(name="search_jobs", description="Query real discovered jobs by role, JLPT, or new-graduate eligibility.", category="discovery"),
        _search_jobs,
    )
    reg.register(
        AgentToolSpec(name="retrieve_job_details", description="Retrieve full bilingual description and metadata for a job.", category="analysis"),
        _retrieve_job_details,
    )
    reg.register(
        AgentToolSpec(name="evaluate_eligibility", description="Run deterministic mandatory eligibility checks.", category="eligibility"),
        _evaluate_eligibility_tool,
    )
    reg.register(
        AgentToolSpec(name="calculate_job_match", description="Compute explainable 7-dimension fit score separate from eligibility.", category="matching"),
        _calculate_match_tool,
    )
    reg.register(
        AgentToolSpec(name="get_pending_applications", description="List pending, waiting-for-candidate, and manual-handoff applications.", category="tracking"),
        _get_pending_applications,
    )
    return reg
