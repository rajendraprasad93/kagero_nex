"""Modular Agentic AI system (Agents 1–8) and Central Orchestrator Agent (Agent 9).

Executes chained, schema-validated multi-agent workflows with shared trace_id,
persisted workflow state (agent_workflows), per-agent execution logs
(agent_execution_logs), tool registry access, and human-in-the-loop pauses.
"""

from __future__ import annotations

import uuid
from typing import Any
from app.agents.contracts import (
    AgentStepRecord,
    DiscoveryPipelineSummary,
    DiscoverySourceStats,
    WorkflowRecord,
    utc_now_iso,
)
from app.agents.tools import AgentToolRegistry, build_default_tool_registry
from app.automation.adapters import select_adapter
from app.discovery.connectors import GreenhouseConnector, LeverConnector, StructuredPageConnector
from app.integrations.ai.gemini import GeminiAIService, GeminiUnavailableError
from app.services.eligibility_service import evaluate_eligibility
from app.services.matching_service import calculate_match
from app.services.resume_service import extract_structured_facts_deterministic


class BaseAgent:
    name: str = "BaseAgent"
    purpose: str = "Specialized agent"
    tools: list[str] = []

    async def execute(
        self,
        workflow_id: str,
        trace_id: str,
        step_index: int,
        inputs: dict[str, Any],
        db: Any = None,
        registry: AgentToolRegistry | None = None,
    ) -> AgentStepRecord:
        raise NotImplementedError


class JobDiscoveryAgent(BaseAgent):
    name = "JobDiscoveryAgent"
    purpose = "Retrieve, normalize, deduplicate, and track availability from permitted ATS/career sources."
    tools = ["search_jobs"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        ats_type = inputs.get("ats_type", "custom")
        careers_url = inputs.get("careers_url", "")
        company_name = inputs.get("company_name", "")
        connector = {
            "greenhouse": GreenhouseConnector(),
            "lever": LeverConnector(),
            "custom": StructuredPageConnector(),
        }.get(ats_type)
        if not connector:
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="discovery",
                trace_id=trace_id, workflow_id=workflow_id, status="waiting_for_candidate",
                summary=f"Source type '{ats_type}' requires manual review or official partnership.",
                tools_used=self.tools, started_at=started, completed_at=utc_now_iso(),
            )
        jobs = await connector.fetch(careers_url, company_name)
        return AgentStepRecord(
            step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="discovery",
            trace_id=trace_id, workflow_id=workflow_id, status="ok",
            summary=f"Retrieved {len(jobs)} normalized vacancies from {company_name} ({ats_type}).",
            tools_used=self.tools, metrics={"retrieved": len(jobs)},
            started_at=started, completed_at=utc_now_iso(),
            output_payload={"jobs": jobs},
        )


class JobDescriptionAgent(BaseAgent):
    name = "JobDescriptionAgent"
    purpose = "Extract bilingual structured requirements, JLPT level, visa status, and evidence quotes."
    tools = ["retrieve_job_details"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        ai = GeminiAIService()
        try:
            analysis = await ai.analyze_job(inputs["title"], inputs["company_name"], inputs["description"], db=db)
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="job_analysis",
                trace_id=trace_id, workflow_id=workflow_id, status="ok",
                summary="Structured bilingual job analysis validated via Pydantic.",
                confidence=0.92, tools_used=self.tools,
                metrics={"requirements": len(analysis.requirements), "visa_sponsorship": analysis.visa_sponsorship},
                started_at=started, completed_at=utc_now_iso(),
                output_payload={"analysis": analysis.model_dump()},
            )
        except GeminiUnavailableError as exc:
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="job_analysis",
                trace_id=trace_id, workflow_id=workflow_id, status="degraded",
                summary=f"AI unavailable; retaining existing structured fields ({exc}).",
                confidence=0.0, tools_used=self.tools, error=str(exc),
                started_at=started, completed_at=utc_now_iso(),
            )


class CandidateProfileAgent(BaseAgent):
    name = "CandidateProfileAgent"
    purpose = "Load verified candidate profile and stage resume extractions awaiting explicit approval."
    tools = ["get_candidate_profile"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        if inputs.get("text"):
            facts = extract_structured_facts_deterministic(inputs["text"])
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="profile_parse",
                trace_id=trace_id, workflow_id=workflow_id, status="waiting_for_candidate",
                summary=f"Extracted {len(facts['detected_skills'])} candidate skills awaiting explicit approval.",
                confidence=0.8, tools_used=self.tools,
                metrics={"detected_skills": len(facts["detected_skills"])},
                started_at=started, completed_at=utc_now_iso(),
                output_payload={"proposed_facts": facts, "requires_approval": True},
            )
        profile = inputs.get("candidate") or {}
        if not profile and registry and db is not None:
            res = await registry.invoke("get_candidate_profile", {}, db=db)
            profile = res.data.get("profile", {})
        return AgentStepRecord(
            step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="profile_load",
            trace_id=trace_id, workflow_id=workflow_id, status="ok",
            summary=f"Loaded verified profile with {len(profile.get('skills', []))} skills and {len(profile.get('languages', []))} languages.",
            tools_used=self.tools,
            metrics={"skills": len(profile.get("skills", [])), "languages": len(profile.get("languages", []))},
            started_at=started, completed_at=utc_now_iso(),
            output_payload={"candidate": profile},
        )


class EligibilityAgent(BaseAgent):
    name = "EligibilityAgent"
    purpose = "Deterministically evaluate mandatory criteria (education, skills, JLPT, visa, experience)."
    tools = ["evaluate_eligibility"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        jobs = inputs.get("jobs") or ([inputs["job"]] if inputs.get("job") else [])
        candidate = inputs["candidate"]
        results = []
        counts = {"meets": 0, "does_not_meet": 0, "needs_verification": 0, "unknown": 0}
        for job in jobs:
            ev = evaluate_eligibility(candidate, job)
            st = ev["eligibility_status"]
            counts[st] = counts.get(st, 0) + 1
            results.append({"job_id": job.get("id"), "eligibility": ev})
        return AgentStepRecord(
            step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="eligibility",
            trace_id=trace_id, workflow_id=workflow_id, status="ok",
            summary=f"Evaluated {len(jobs)} jobs: {counts['meets']} eligible, {counts['does_not_meet']} ineligible, {counts['needs_verification'] + counts['unknown']} needing verification.",
            tools_used=self.tools, metrics=counts,
            started_at=started, completed_at=utc_now_iso(),
            output_payload={"results": results, "counts": counts},
        )


class JobMatchingAgent(BaseAgent):
    name = "JobMatchingAgent"
    purpose = "Compute explainable 7-dimension match scores keeping eligibility strictly separate."
    tools = ["calculate_job_match"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        jobs = inputs.get("jobs") or ([inputs["job"]] if inputs.get("job") else [])
        candidate = inputs["candidate"]
        weights = inputs.get("weights")
        matches = []
        strong = 0
        for job in jobs:
            m = calculate_match(candidate, job, weights)
            if m["overall_score"] >= 70 and m["eligibility_status"] == "meets":
                strong += 1
            matches.append({"job_id": job.get("id"), "match": m})
        matches.sort(key=lambda x: x["match"]["overall_score"], reverse=True)
        return AgentStepRecord(
            step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="matching",
            trace_id=trace_id, workflow_id=workflow_id, status="ok",
            summary=f"Ranked {len(jobs)} roles; identified {strong} strong eligible matches (>=70/100).",
            tools_used=self.tools, metrics={"total_ranked": len(jobs), "strong_matches": strong},
            started_at=started, completed_at=utc_now_iso(),
            output_payload={"matches": matches, "strong_matches": strong},
        )


class ApplicationPreparationAgent(BaseAgent):
    name = "ApplicationPreparationAgent"
    purpose = "Prepare tailored resumes, cover letters, and 志望動機/自己紹介 from verified facts only."
    tools = ["get_candidate_profile", "retrieve_job_details"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        ai = GeminiAIService()
        try:
            content = await ai.generate_document(
                inputs.get("doc_type", "cover_letter"),
                inputs.get("language", "en"),
                inputs["candidate"],
                inputs["job"],
                db=db,
            )
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="prepare_document",
                trace_id=trace_id, workflow_id=workflow_id, status="waiting_for_candidate",
                summary=f"Prepared tailored {inputs.get('doc_type', 'cover_letter')} awaiting candidate approval.",
                confidence=0.9, tools_used=self.tools,
                started_at=started, completed_at=utc_now_iso(),
                output_payload={"content": content, "requires_approval": True},
            )
        except GeminiUnavailableError as exc:
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="prepare_document",
                trace_id=trace_id, workflow_id=workflow_id, status="degraded",
                summary=f"Gemini unavailable for drafting ({exc}). Existing verified documents attached.",
                confidence=0.0, tools_used=self.tools, error=str(exc),
                started_at=started, completed_at=utc_now_iso(),
            )


class ApplicationAutomationAgent(BaseAgent):
    name = "ApplicationAutomationAgent"
    purpose = "Execute permitted ATS/Playwright workflows or switch safely to Manual Handoff."
    tools = ["get_pending_applications"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        job = inputs["job"]
        candidate = inputs["candidate"]
        docs = inputs.get("documents", [])
        adapter = select_adapter(job.get("ats_type", "custom"), job.get("original_url", ""))
        result = adapter.prepare(candidate, job, docs)
        status = "waiting_for_candidate" if result.requires_human_intervention else "ok"
        return AgentStepRecord(
            step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="apply_workflow",
            trace_id=trace_id, workflow_id=workflow_id, status=status,
            summary=result.message, tools_used=self.tools,
            started_at=started, completed_at=utc_now_iso(),
            output_payload=result.__dict__,
        )


class CareerAssistantAgent(BaseAgent):
    name = "CareerAssistantAgent"
    purpose = "Answer career questions grounded in real candidate, job, and application data via tools."
    tools = ["get_candidate_profile", "search_jobs", "get_pending_applications"]

    async def execute(self, workflow_id: str, trace_id: str, step_index: int, inputs: dict[str, Any], db: Any = None, registry: AgentToolRegistry | None = None) -> AgentStepRecord:
        started = utc_now_iso()
        question = inputs.get("question", "")
        tool_results = []
        if registry and db is not None:
            q_low = question.lower()
            tool_results.append((await registry.invoke("get_candidate_profile", {}, db=db)).model_dump())
            if any(k in q_low for k in ["job", "role", "ai", "engineer", "fresh", "n3", "n2", "new"]):
                params = {"new_grad": "fresh" in q_low or "grad" in q_low}
                if "n3" in q_low:
                    params["jlpt"] = "N3"
                tool_results.append((await registry.invoke("search_jobs", params, db=db)).model_dump())
            if any(k in q_low for k in ["pending", "application", "status", "applied", "manual"]):
                tool_results.append((await registry.invoke("get_pending_applications", {}, db=db)).model_dump())

        ai = GeminiAIService()
        try:
            answer = await ai.career_assistant(
                question,
                {"tool_results": tool_results, **inputs.get("context", {})},
                db=db,
            )
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="career_assistant",
                trace_id=trace_id, workflow_id=workflow_id, status="ok",
                summary=f"Answered via {len(tool_results)} registered tool call(s) + Gemini.",
                confidence=0.88, tools_used=[t["tool_name"] for t in tool_results] or self.tools,
                started_at=started, completed_at=utc_now_iso(),
                output_payload={"answer": answer, "tool_results": tool_results},
            )
        except GeminiUnavailableError as exc:
            return AgentStepRecord(
                step_index=step_index, agent_name=self.name, purpose=self.purpose, task_name="career_assistant",
                trace_id=trace_id, workflow_id=workflow_id, status="degraded",
                summary=f"Career Assistant running in degraded mode ({exc}).",
                confidence=0.0, tools_used=[t["tool_name"] for t in tool_results] or self.tools,
                error=str(exc), started_at=started, completed_at=utc_now_iso(),
                output_payload={"tool_results": tool_results},
            )


class KageroOrchestrator:
    """Agent 9 — Central Orchestrator coordinating Agents 1–8 with persisted WorkflowRecord state."""

    name = "KageroOrchestrator"

    def __init__(self, registry: AgentToolRegistry | None = None) -> None:
        self.registry = registry or build_default_tool_registry()
        self.agents: dict[str, BaseAgent] = {
            "discovery": JobDiscoveryAgent(),
            "job_analysis": JobDescriptionAgent(),
            "profile_parse": CandidateProfileAgent(),
            "eligibility": EligibilityAgent(),
            "matching": JobMatchingAgent(),
            "prepare_document": ApplicationPreparationAgent(),
            "apply_workflow": ApplicationAutomationAgent(),
            "career_assistant": CareerAssistantAgent(),
        }

    async def _persist_step(self, db: Any, step: AgentStepRecord) -> None:
        if db is None:
            return
        await db.agent_execution_logs.insert_one(step.model_dump())

    async def _persist_workflow(self, db: Any, wf: WorkflowRecord) -> None:
        if db is None:
            return
        wf.updated_at = utc_now_iso()
        await db.agent_workflows.replace_one({"workflow_id": wf.workflow_id}, wf.model_dump(), upsert=True)

    async def run(self, task_name: str, inputs: dict[str, Any], db: Any = None) -> AgentStepRecord:
        workflow_id = f"wf-{uuid.uuid4().hex[:10]}"
        trace_id = f"tr-{uuid.uuid4().hex[:12]}"
        agent = self.agents.get(task_name)
        if not agent:
            raise ValueError(f"Unsupported orchestrator task: {task_name}")
        step = await agent.execute(workflow_id, trace_id, 1, inputs, db=db, registry=self.registry)
        await self._persist_step(db, step)
        wf = WorkflowRecord(
            workflow_id=workflow_id, trace_id=trace_id, workflow_type="single_agent",
            status="waiting_for_candidate" if step.status == "waiting_for_candidate" else ("failed" if step.status == "failed" else "completed"),
            current_agent=step.agent_name, summary=step.summary, steps=[step],
            requires_human_approval=step.status == "waiting_for_candidate",
            completed_at=utc_now_iso(),
        )
        await self._persist_workflow(db, wf)
        return step

    async def run_discovery_pipeline(self, sources: list[dict[str, Any]], candidate: dict[str, Any], db: Any = None, weights: dict[str, float] | None = None) -> WorkflowRecord:
        """Full chained workflow: Discovery -> Description Analysis -> Candidate Profile -> Eligibility -> Matching."""
        workflow_id = f"wf-{uuid.uuid4().hex[:10]}"
        trace_id = f"tr-{uuid.uuid4().hex[:12]}"
        wf = WorkflowRecord(
            workflow_id=workflow_id, trace_id=trace_id, workflow_type="discovery_pipeline",
            status="running", current_agent="JobDiscoveryAgent",
        )
        await self._persist_workflow(db, wf)

        collected_jobs: list[dict[str, Any]] = []
        source_stats: list[DiscoverySourceStats] = []
        for src in sources:
            try:
                step = await self.agents["discovery"].execute(workflow_id, trace_id, len(wf.steps) + 1, src, db=db, registry=self.registry)
                jobs = step.output_payload.get("jobs", [])
                collected_jobs.extend(jobs)
                source_stats.append(DiscoverySourceStats(
                    source_id=str(src.get("id", "")),
                    company_name=src.get("company_name", ""),
                    ats_type=src.get("ats_type", "custom"),
                    status="ok" if step.status == "ok" else "manual_only",
                    retrieved=len(jobs),
                    new_jobs=len(jobs),
                    message=step.summary,
                ))
            except Exception as exc:
                source_stats.append(DiscoverySourceStats(
                    source_id=str(src.get("id", "")),
                    company_name=src.get("company_name", ""),
                    ats_type=src.get("ats_type", "custom"),
                    status="error",
                    message=str(exc)[:300],
                ))

        # Step 1 summary record
        disc_step = AgentStepRecord(
            step_index=1, agent_name="JobDiscoveryAgent", purpose=self.agents["discovery"].purpose,
            task_name="discovery", trace_id=trace_id, workflow_id=workflow_id,
            status="ok", summary=f"Checked {len(sources)} sources; retrieved {len(collected_jobs)} vacancies.",
            metrics={"sources_checked": len(sources), "retrieved": len(collected_jobs)},
            tools_used=["search_jobs"],
        )
        wf.steps.append(disc_step)
        await self._persist_step(db, disc_step)

        # Step 2: Candidate Profile Agent
        prof_step = await self.agents["profile_parse"].execute(
            workflow_id, trace_id, 2, {"candidate": candidate}, db=db, registry=self.registry
        )
        wf.steps.append(prof_step)
        await self._persist_step(db, prof_step)
        verified_candidate = prof_step.output_payload.get("candidate") or candidate

        # Step 3: Eligibility Agent
        elig_step = await self.agents["eligibility"].execute(
            workflow_id, trace_id, 3, {"candidate": verified_candidate, "jobs": collected_jobs}, db=db, registry=self.registry
        )
        wf.steps.append(elig_step)
        await self._persist_step(db, elig_step)

        # Step 4: Matching Agent
        match_step = await self.agents["matching"].execute(
            workflow_id, trace_id, 4, {"candidate": verified_candidate, "jobs": collected_jobs, "weights": weights}, db=db, registry=self.registry
        )
        wf.steps.append(match_step)
        await self._persist_step(db, match_step)

        counts = elig_step.metrics
        pipeline_summary = DiscoveryPipelineSummary(
            sources_checked=len(sources),
            sources_failed=sum(1 for s in source_stats if s.status == "error"),
            jobs_retrieved=len(collected_jobs),
            new_jobs=sum(s.new_jobs for s in source_stats),
            eligible_count=counts.get("meets", 0),
            ineligible_count=counts.get("does_not_meet", 0),
            needs_verification_count=counts.get("needs_verification", 0) + counts.get("unknown", 0),
            strong_matches_count=match_step.metrics.get("strong_matches", 0),
            source_results=source_stats,
        )
        wf.status = "completed"
        wf.current_agent = ""
        wf.metrics = pipeline_summary.model_dump()
        wf.summary = f"Pipeline completed: {len(collected_jobs)} retrieved, {pipeline_summary.eligible_count} eligible, {pipeline_summary.strong_matches_count} strong matches."
        wf.completed_at = utc_now_iso()
        await self._persist_workflow(db, wf)
        return wf

    async def run_apply_pipeline(self, job: dict[str, Any], candidate: dict[str, Any], documents: list[dict[str, Any]] | None = None, db: Any = None) -> WorkflowRecord:
        """Chained workflow: Profile -> Eligibility -> Preparation -> Automation / Manual Handoff."""
        workflow_id = f"wf-{uuid.uuid4().hex[:10]}"
        trace_id = f"tr-{uuid.uuid4().hex[:12]}"
        wf = WorkflowRecord(
            workflow_id=workflow_id, trace_id=trace_id, workflow_type="apply_pipeline",
            status="running", current_agent="CandidateProfileAgent",
        )
        prof_step = await self.agents["profile_parse"].execute(workflow_id, trace_id, 1, {"candidate": candidate}, db=db, registry=self.registry)
        wf.steps.append(prof_step)
        await self._persist_step(db, prof_step)

        elig_step = await self.agents["eligibility"].execute(workflow_id, trace_id, 2, {"candidate": candidate, "job": job}, db=db, registry=self.registry)
        wf.steps.append(elig_step)
        await self._persist_step(db, elig_step)

        auto_step = await self.agents["apply_workflow"].execute(workflow_id, trace_id, 3, {"candidate": candidate, "job": job, "documents": documents or []}, db=db, registry=self.registry)
        wf.steps.append(auto_step)
        await self._persist_step(db, auto_step)

        wf.requires_human_approval = auto_step.status == "waiting_for_candidate"
        wf.status = "waiting_for_candidate" if wf.requires_human_approval else "completed"
        wf.current_agent = "ApplicationAutomationAgent" if wf.requires_human_approval else ""
        wf.summary = auto_step.summary
        wf.completed_at = None if wf.requires_human_approval else utc_now_iso()
        await self._persist_workflow(db, wf)
        return wf
