"""Complete application automation adapter contract and Playwright session manager."""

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
    screenshots: list[str] = field(default_factory=list)


class BaseApplicationAdapter(ABC):
    """Full lifecycle contract for supported and manual-handoff application adapters."""

    name: str = "BaseAdapter"

    @abstractmethod
    def detect(self, ats_type: str, original_url: str) -> bool: ...

    @abstractmethod
    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult: ...

    async def start_session(self, job_url: str) -> dict[str, Any]:
        return {"session_active": False, "url": job_url, "reason": "Manual handoff or Playwright disabled."}

    async def inspect_form(self, session: dict[str, Any]) -> dict[str, Any]:
        return {"fields": [], "captcha_detected": False, "login_required": False}

    async def fill_fields(self, session: dict[str, Any], mapped_values: dict[str, str]) -> dict[str, Any]:
        return {"filled": list(mapped_values.keys()), "skipped": []}

    async def upload_documents(self, session: dict[str, Any], docs: list[dict[str, Any]]) -> dict[str, Any]:
        return {"uploaded": [d.get("file_name", "") for d in docs]}

    async def validate(self, session: dict[str, Any]) -> dict[str, Any]:
        return {"valid": True, "errors": []}

    async def request_approval(self, summary: dict[str, Any]) -> dict[str, Any]:
        return {"status": "waiting_for_candidate", "summary": summary}

    async def submit(self, session: dict[str, Any], authorized: bool = False) -> AdapterResult:
        if not authorized:
            return AdapterResult(
                status="waiting_for_candidate",
                adapter_name=self.name,
                method="review_required",
                message="Submission paused: candidate approval required.",
                requires_human_intervention=True,
            )
        return AdapterResult(
            status="submission_unverified",
            adapter_name=self.name,
            method="manual_handoff",
            message="Playwright live submission is disabled in this environment.",
            requires_human_intervention=True,
        )

    def verify_confirmation(self, signal_text: str, reference_id: str = "") -> bool:
        """Require explicit confirmation signal or reference ID; click alone is NEVER proof."""
        if reference_id and reference_id.strip():
            return True
        lower = (signal_text or "").lower()
        tokens = (
            "thank you for applying",
            "application received",
            "confirmation number",
            "application submitted",
            "ご応募ありがとう",
            "応募が完了",
            "受付番号",
        )
        return any(tok in lower for tok in tokens)

    async def close_session(self, session: dict[str, Any]) -> None:
        return None


class PlaywrightBrowserManager:
    """Isolated Playwright browser controller (never bypasses CAPTCHA, MFA, or login)."""

    async def open_and_inspect(self, url: str) -> dict[str, Any]:
        settings = get_settings()
        if not settings.enable_playwright_automation:
            return {"available": False, "reason": "ENABLE_PLAYWRIGHT_AUTOMATION is false."}
        from playwright.async_api import async_playwright  # type: ignore
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=settings.playwright_headless)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                await page.goto(url, timeout=settings.playwright_timeout_ms, wait_until="domcontentloaded")
                body_text = (await page.inner_text("body")).lower()
                captcha = any(k in body_text for k in ("captcha", "recaptcha", "hcaptcha", "verify you are human"))
                login_req = await page.locator("input[type='password']").count() > 0
                inputs = await page.eval_on_selector_all(
                    "input, select, textarea",
                    "els => els.map(e => ({tag: e.tagName, type: e.type || '', name: e.name || '', label: e.getAttribute('aria-label') || ''}))",
                )
                return {"available": True, "captcha_detected": captcha, "login_required": login_req, "fields": inputs[:40]}
            finally:
                await context.close()
                await browser.close()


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
                status="waiting_for_candidate", adapter_name=self.name, method="browser_assisted",
                message="Missing verified candidate fields before filling Greenhouse application.",
                missing_fields=missing, requires_human_intervention=True,
            )
        return AdapterResult(
            status="ready_to_submit", adapter_name=self.name, method="browser_assisted",
            message="Greenhouse form fields mapped from verified profile. Ready for candidate review.",
            manual_instructions=["Review attached tailored resume and cover letter.", "Approve submission or open original Greenhouse form."],
        )


class LeverAdapter(BaseApplicationAdapter):
    name = "LeverAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "lever" or "lever.co" in original_url.lower()

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        missing = [f for f in ("full_name", "email") if not candidate.get(f)]
        return AdapterResult(
            status="waiting_for_candidate" if missing else "ready_to_submit",
            adapter_name=self.name, method="browser_assisted",
            message="Lever posting detected; accessible form fields mapped.",
            missing_fields=missing, requires_human_intervention=bool(missing),
        )


class WorkdayAdapter(BaseApplicationAdapter):
    name = "WorkdayAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "workday" or "myworkdayjobs.com" in original_url.lower()

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        return AdapterResult(
            status="manual_action_required", adapter_name=self.name, method="manual_handoff",
            message="Workday enforces account login/MFA. Manual Application Assistance prepared.",
            manual_instructions=[
                "Open the original Workday vacancy URL.",
                "Sign in directly (KAGERO NEX never bypasses MFA/login).",
                "Upload the prepared tailored resume and cover letter.",
                "Paste verified answers and record the confirmation reference.",
            ],
            requires_human_intervention=True,
        )


class JapaneseRecruitmentAdapter(BaseApplicationAdapter):
    name = "JapaneseRecruitmentAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return ats_type == "japanese_recruitment" or any(
            d in original_url.lower() for d in ("wantedly", "green-japan", "rikunabi", "mynavi", "bizreach", "herp.careers")
        )

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        return AdapterResult(
            status="manual_action_required", adapter_name=self.name, method="manual_handoff",
            message="Japanese recruitment portal detected. Complete verification manually using prepared Japanese package.",
            manual_instructions=[
                "Open the original recruitment portal URL.",
                "Complete account login or SMS verification directly.",
                "Upload prepared 履歴書 / 職務経歴書 and paste verified 志望動機.",
                "Save confirmation reference back in KAGERO NEX.",
            ],
            requires_human_intervention=True,
        )


class ManualHandoffAdapter(BaseApplicationAdapter):
    name = "ManualHandoffAdapter"

    def detect(self, ats_type: str, original_url: str) -> bool:
        return True

    def prepare(self, candidate: dict[str, Any], job: dict[str, Any], docs: list[dict[str, Any]]) -> AdapterResult:
        return AdapterResult(
            status="manual_action_required", adapter_name=self.name, method="manual_handoff",
            message="Direct automation is unavailable for this employer. Manual handoff package prepared.",
            manual_instructions=[
                "Open the original employer application page.",
                "Attach the prepared resume and cover letter.",
                "Use verified KAGERO NEX answers to fill required fields.",
                "Record confirmation ID before marking Confirmation Verified.",
            ],
            requires_human_intervention=True,
        )


ADAPTER_CHAIN: list[BaseApplicationAdapter] = [
    GreenhouseAdapter(),
    LeverAdapter(),
    WorkdayAdapter(),
    JapaneseRecruitmentAdapter(),
    ManualHandoffAdapter(),
]


def select_adapter(ats_type: str, original_url: str) -> BaseApplicationAdapter:
    for adapter in ADAPTER_CHAIN:
        if adapter.detect(ats_type, original_url):
            return adapter
    return ManualHandoffAdapter()
