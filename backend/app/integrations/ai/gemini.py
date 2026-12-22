"""Consolidated server-side Google Gemini AI service with retries, timeouts, Pydantic validation, and usage logging."""

import asyncio
import json
import time
from typing import Any, TypeVar
from pydantic import BaseModel
from app.core.config import get_settings
from app.integrations.ai.prompts import (
    PROMPT_CAREER_ASSISTANT,
    PROMPT_DOCUMENT_GENERATION,
    PROMPT_JOB_ANALYSIS,
)
from app.schemas.contracts import AIJobAnalysisSchema

T = TypeVar("T", bound=BaseModel)


class GeminiUnavailableError(RuntimeError):
    """Raised when Gemini credentials are absent or upstream calls fail after retries."""


class GeminiAIService:
    """Single backend Gemini adapter supporting Emergent Universal Key or GEMINI_API_KEY."""

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.effective_gemini_key
        self.model = settings.gemini_model
        self.timeout_sec = settings.gemini_timeout_sec
        self.max_retries = settings.gemini_max_retries

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _client(self):
        if not self.is_configured():
            raise GeminiUnavailableError(
                "Gemini credentials are not configured. Set EMERGENT_LLM_KEY or GEMINI_API_KEY."
            )
        from google import genai  # type: ignore
        return genai.Client(api_key=self.api_key)

    async def _log_usage(self, db: Any, operation: str, latency_ms: int, status: str, prompt_tokens: int = 0, output_tokens: int = 0, error: str = "") -> None:
        if db is None:
            return
        try:
            await db.ai_usage_records.insert_one({
                "operation": operation,
                "model": self.model,
                "latency_ms": latency_ms,
                "status": status,
                "prompt_tokens": prompt_tokens,
                "output_tokens": output_tokens,
                "error": error[:500],
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            })
        except Exception:
            pass

    async def generate_structured(self, prompt: str, schema: type[T], operation: str, db: Any = None) -> T:
        client = self._client()
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            t0 = time.monotonic()
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.generate_content,
                        model=self.model,
                        contents=prompt,
                        config={
                            "response_mime_type": "application/json",
                            "response_schema": schema,
                        },
                    ),
                    timeout=self.timeout_sec,
                )
                latency_ms = int((time.monotonic() - t0) * 1000)
                raw = json.loads(response.text or "{}")
                validated = schema.model_validate(raw)
                usage = getattr(response, "usage_metadata", None)
                await self._log_usage(
                    db, operation, latency_ms, "ok",
                    getattr(usage, "prompt_token_count", 0) or 0,
                    getattr(usage, "candidates_token_count", 0) or 0,
                )
                return validated
            except Exception as exc:
                last_err = exc
                latency_ms = int((time.monotonic() - t0) * 1000)
                await self._log_usage(db, operation, latency_ms, "error", error=str(exc))
                if attempt < self.max_retries:
                    await asyncio.sleep(0.8 * (2 ** attempt))
        raise GeminiUnavailableError(f"Gemini {operation} failed after retries: {last_err}")

    async def analyze_job(self, title: str, company: str, description: str, db: Any = None) -> AIJobAnalysisSchema:
        prompt = f"{PROMPT_JOB_ANALYSIS}\n\nTitle: {title}\nCompany: {company}\nDescription:\n{description}"
        return await self.generate_structured(prompt, AIJobAnalysisSchema, "analyze_job", db=db)

    async def generate_document(self, doc_type: str, language: str, candidate: dict[str, Any], job: dict[str, Any], db: Any = None) -> str:
        client = self._client()
        lang_label = "Japanese (敬語)" if language == "ja" else "English"
        prompt = (
            f"{PROMPT_DOCUMENT_GENERATION}\n\nTask: Generate a tailored {doc_type} in {lang_label}.\n"
            f"Verified Candidate:\n{json.dumps(candidate, ensure_ascii=False)}\n\n"
            f"Target Vacancy:\n{json.dumps(job, ensure_ascii=False)}"
        )
        t0 = time.monotonic()
        response = await asyncio.wait_for(
            asyncio.to_thread(client.models.generate_content, model=self.model, contents=prompt),
            timeout=self.timeout_sec,
        )
        await self._log_usage(db, f"generate_{doc_type}", int((time.monotonic() - t0) * 1000), "ok")
        return (response.text or "").strip()

    async def career_assistant(self, question: str, context: dict[str, Any], db: Any = None) -> str:
        client = self._client()
        prompt = f"{PROMPT_CAREER_ASSISTANT}\n\nContext:\n{json.dumps(context, ensure_ascii=False)}\n\nQuestion:\n{question}"
        t0 = time.monotonic()
        response = await asyncio.wait_for(
            asyncio.to_thread(client.models.generate_content, model=self.model, contents=prompt),
            timeout=self.timeout_sec,
        )
        await self._log_usage(db, "career_assistant", int((time.monotonic() - t0) * 1000), "ok")
        return (response.text or "").strip()
