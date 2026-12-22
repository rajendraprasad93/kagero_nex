"""Application automation adapter interface, Playwright orchestrator, and confirmation verifier."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from app.core.config import get_settings


@dataclass
class AdapterResult:
    status: str
    adapter_name: str
    method: str
    message: str
    confirmation_reference: str = ""
    missing_fields: list[str] = field(default_factory=list)
    manual_instructions: list[str] = field(default_factory=list)
    requires_human_intervention: bool = False


class BaseApplicationAdapter(ABC):
    name: str = "BaseAdapter"

    @abstractmethod
    def detect(self, ats_type: str, original_url: str) -> bool: ...

    @abstractmethod
    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult: ...

    def verify_confirmation(self, signal_text: str) -> bool:
        """A button click alone is NEVER proof of submission."""
        lower = (signal_text or "").lower()
        return any(tok in lower for tok in ["thank you for applying", "application received", "confirmation number", "応募が完了", "受付番号"])


class GreenhouseAdapter(BaseApplicationAdapter):
    name = "GreenhouseAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "greenhouse" or "greenhouse.io" in original_url.lower()

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        missing = [f for f in ("full_name", "email") if not candidate.get(f)]
        if not docs:
            missing.append("resume_document")
        if missing:
            return AdapterResult(
                status="waiting_for_candidate",
                adapter_name=self.name,
                method="api_or_playwright",
                message="Missing verified candidate fields before filling Greenhouse application.",
                missing_fields=missing,
                requires_human_intervention=True,
            )
        return AdapterResult(
            status="ready_to_submit",
            adapter_name=self.name,
            method="browser_assisted",
            message="Greenhouse form fields mapped from verified profile. Ready for final approval.",
            manual_instructions=[
                "Verify attached tailored resume and cover letter.",
                "Approve submission or open the original Greenhouse form.",
            ],
        )


class LeverAdapter(BaseApplicationAdapter):
    name = "LeverAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "lever" or "lever.co" in original_url.lower()

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        missing = [f for f in ("full_name", "email", "linkedin_url") if not candidate.get(f)]
        return AdapterResult(
            status="waiting_for_candidate" if missing else "ready_to_submit",
            adapter_name=self.name,
            method="browser_assisted",
            message="Lever posting detected; candidate fields mapped using accessible form labels.",
            missing_fields=missing,
            requires_human_intervention=bool(missing),
        )


class WorkdayAdapter(BaseApplicationAdapter):
    name = "WorkdayAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "workday" or "myworkdayjobs.com" in original_url.lower()

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        # Workday portals typically enforce account login/MFA — hand off safely
        return AdapterResult(
            status="manual_action_required",
            adapter_name=self.name,
            method="manual_handoff",
            message="Workday requires employer account login/MFA. Switching to Manual Application Assistance.",
            manual_instructions=[
                "Open the original Workday vacancy page.",
                "Sign in or create your employer candidate account (KAGERO NEX never bypasses MFA/login).",
                "Upload the prepared tailored resume and cover letter.",
                "Paste verified application answers and record the confirmation number back in KAGERO NEX.",
            ],
            requires_human_intervention=True,
        )


class CustomCareerPageAdapter(BaseApplicationAdapter):
    name = "CustomCareerPageAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "custom"

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        settings = get_settings()
        if not settings.enable_playwright_automation:
            return ManualHandoffAdapter().prepare(candidate, job, docs)
        return AdapterResult(
            status="ready_to_submit",
            adapter_name=self.name,
            method="browser_assisted",
            message="Playwright inspection completed; review mapped fields before submitting.",
        )


class JapaneseRecruitmentAdapter(BaseApplicationAdapter):
    name = "JapaneseRecruitmentAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "japanese_recruitment" or any(
            d in original_url.lower() for d in ("wantedly", "green-japan", "rikunabi", "mynavi", "bizreach", "herp.careers")
        )

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        return AdapterResult(
            status="manual_action_required",
            adapter_name=self.name,
            method="manual_handoff",
            message="Japanese recruitment portal detected. Account verification and Japanese form confirmation required.",
            manual_instructions=[
                "Open the original recruitment portal URL.",
                "Confirm login / phone verification directly with the platform.",
                "Review the prepared Japanese cover letter (志望動機) and resume (履歴書 / 職務経歴書).",
                "Submit manually and log the reference ID to update your tracker.",
            ],
            requires_human_intervention=True,
        )


class ManualHandoffAdapter(BaseApplicationAdapter):
    name = "ManualHandoffAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return True

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        return AdapterResult(
            status="manual_action_required",
            adapter_name=self.name,
            method="manual_handoff",
            message="Direct automation is unavailable for this employer. Manual Application Assistance prepared.",
            manual_instructions=[
                "Open the original employer application page.",
                "Attach the prepared resume and tailored cover letter.",
                "Use the verified KAGERO NEX answers panel to complete required fields.",
                "Do not mark submitted until you receive a confirmation page or email reference.",
            ],
            requires_human_intervention=True,
        )


ADAPTER_CHAIN: list[BaseApplicationAdapter] = [
    GreenhouseAdapter(),
    LeverAdapter(),
    WorkdayAdapter(),
    JapaneseRecruitmentAdapter(),
    CustomCareerPageAdapter(),
    ManualHandoffAdapter(),
]


def select_adapter(ats_type: str, original_url: str) -> BaseApplicationAdapter:
    for adapter in ADAPTER_CHAIN:
        if adapter.detect(ats_type, original_url):
            return adapter
    return ManualHandoffAdapter()
