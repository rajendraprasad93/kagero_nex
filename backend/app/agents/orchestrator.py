"""Modular Agentic AI system (Agents 1–8) and central KageroOrchestrator."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from app.automation.adapters import select_adapter
from app.discovery.connectors import GreenhouseConnector, LeverConnector, StructuredPageConnector
from app.integrations.ai.gemini import GeminiAIService, GeminiUnavailableError
from app.services.eligibility_service import evaluate_eligibility
from app.services.matching_service import calculate_match
from app.services.resume_service import extract_structured_facts_deterministic


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class AgentExecutionRecord:
    workflow_id: str
    agent_name: str
    status: str  # ok | degraded | paused_for_human | failed
    summary: str
    confidence: float = 1.0
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)


class BaseAgent:
    name: str = "BaseAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        raise NotImplementedError


class JobDiscoveryAgent(BaseAgent):
    name = "JobDiscoveryAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        ats_type = inputs.get("ats_type", "custom")
        careers_url = inputs.get("careers_url", "")
        company_name = inputs.get("company_name", "")
        connector = {
            "greenhouse": GreenhouseConnector(),
            "lever": LeverConnector(),
            "custom": StructuredPageConnector(),
        }.get(ats_type)
        if not connector:
            return AgentExecutionRecord(
                workflow_id, self.name, "paused_for_human",
                f"Source type '{ats_type}' requires manual review or official partnership.",
                confidence=1.0,
            )
        jobs = await connector.fetch(careers_url, company_name)
        return AgentExecutionRecord(
            workflow_id, self.name, "ok",
            f"Collected {len(jobs)} normalized vacancies from {company_name}.",
            payload={"jobs": jobs},
        )


class JobDescriptionAgent(BaseAgent):
    name = "JobDescriptionAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        ai = GeminiAIService()
        try:
            analysis = await ai.analyze_job(
                inputs["title"], inputs["company_name"], inputs["description"], db=db
            )
            return AgentExecutionRecord(
                workflow_id, self.name, "ok",
                "Structured bilingual job analysis validated via Pydantic.",
                confidence=0.9,
                payload={"analysis": analysis.model_dump()},
            )
        except GeminiUnavailableError as exc:
            return AgentExecutionRecord(
                workflow_id, self.name, "degraded",
                f"AI unavailable; retaining existing structured fields ({exc}).",
                confidence=0.0,
            )


class CandidateProfileAgent(BaseAgent):
    name = "CandidateProfileAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        facts = extract_structured_facts_deterministic(inputs.get("text", ""))
        return AgentExecutionRecord(
            workflow_id, self.name, "paused_for_human",
            f"Extracted {len(facts['detected_skills'])} candidate skills awaiting explicit candidate approval.",
            confidence=0.8,
            payload={"proposed_facts": facts, "requires_approval": True},
        )


class EligibilityAgent(BaseAgent):
    name = "EligibilityAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        result = evaluate_eligibility(inputs["candidate"], inputs["job"])
        return AgentExecutionRecord(
            workflow_id, self.name, "ok",
            f"Deterministic eligibility evaluated: {result['eligibility_status']}.",
            confidence=1.0,
            payload=result,
        )


class JobMatchingAgent(BaseAgent):
    name = "JobMatchingAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        match = calculate_match(inputs["candidate"], inputs["job"], inputs.get("weights"))
        return AgentExecutionRecord(
            workflow_id, self.name, "ok",
            f"Full-profile fit score calculated: {match['overall_score']}/100 ({match['eligibility_status']}).",
            confidence=1.0,
            payload={"match": match},
        )


class ApplicationPreparationAgent(BaseAgent):
    name = "ApplicationPreparationAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        ai = GeminiAIService()
        try:
            content = await ai.generate_document(
                inputs.get("doc_type", "cover_letter"),
                inputs.get("language", "en"),
                inputs["candidate"],
                inputs["job"],
                db=db,
            )
            return AgentExecutionRecord(
                workflow_id, self.name, "ok",
                f"Prepared tailored {inputs.get('doc_type', 'cover_letter')} strictly from verified facts.",
                confidence=0.9,
                payload={"content": content},
            )
        except GeminiUnavailableError as exc:
            return AgentExecutionRecord(
                workflow_id, self.name, "degraded",
                f"Gemini unavailable for drafting ({exc}). Existing documents remain attached.",
                confidence=0.0,
            )


class ApplicationAutomationAgent(BaseAgent):
    name = "ApplicationAutomationAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        job = inputs["job"]
        candidate = inputs["candidate"]
        docs = inputs.get("documents", [])
        adapter = select_adapter(job.get("ats_type", "custom"), job.get("original_url", ""))
        result = adapter.prepare(candidate, job, docs)
        status = "paused_for_human" if result.requires_human_intervention else "ok"
        return AgentExecutionRecord(
            workflow_id, self.name, status,
            result.message,
            confidence=1.0,
            payload=result.__dict__,
        )


class CareerAssistantAgent(BaseAgent):
    name = "CareerAssistantAgent"

    async def execute(self, workflow_id: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        ai = GeminiAIService()
        try:
            answer = await ai.career_assistant(inputs["question"], inputs.get("context", {}), db=db)
            return AgentExecutionRecord(
                workflow_id, self.name, "ok",
                "Career guidance generated.",
                confidence=0.85,
                payload={"answer": answer},
            )
        except GeminiUnavailableError as exc:
            return AgentExecutionRecord(
                workflow_id, self.name, "degraded",
                f"Career Assistant running in degraded mode ({exc}).",
                confidence=0.0,
            )


class KageroOrchestrator:
    """Central orchestrator dispatching tasks to modular agents with persistent execution logs."""

    def __init__(self) -> None:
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

    async def run(self, task_name: str, inputs: dict[str, Any], db: Any = None) -> AgentExecutionRecord:
        workflow_id = f"wf-{uuid.uuid4().hex[:10]}"
        agent = self.agents.get(task_name)
        if not agent:
            raise ValueError(f"Unsupported orchestrator task: {task_name}")
        record = await agent.execute(workflow_id, inputs, db=db)
        if db is not None:
            await db.agent_execution_logs.insert_one({
                "workflow_id": record.workflow_id,
                "agent_name": record.agent_name,
                "task_name": task_name,
                "status": record.status,
                "summary": record.summary,
                "confidence": record.confidence,
                "created_at": record.created_at,
            })
        return record
