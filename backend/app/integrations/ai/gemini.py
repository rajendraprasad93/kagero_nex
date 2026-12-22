"""Google Gemini AI backend service abstraction with strict Pydantic validation."""

import json
from abc import ABC, abstractmethod
from typing import Any
from app.core.config import get_settings
from app.schemas.contracts import AIJobAnalysisSchema


class AIServiceBase(ABC):
    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def analyze_job(self, title: str, company: str, description: str) -> AIJobAnalysisSchema: ...

    @abstractmethod
    async def generate_document(self, doc_type: str, language: str, candidate: dict[str, Any], job: dict[str, Any]) -> str: ...


class GeminiAIService(AIServiceBase):
    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.gemini_api_key
        self.model = settings.gemini_model

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key != "MY_GEMINI_API_KEY")

    def _client(self):
        if not self.is_configured():
            raise RuntimeError("GEMINI_API_KEY is not configured in the backend environment.")
        from google import genai  # type: ignore
        return genai.Client(api_key=self.api_key)

    async def analyze_job(self, title: str, company: str, description: str) -> AIJobAnalysisSchema:
        client = self._client()
        prompt = (
            "Analyze the following job vacancy for an international candidate in Japan. "
            "Extract language, English summary, responsibilities, required/preferred skills, "
            "education, experience, JLPT requirement, English requirement, new graduate eligibility, "
            "international friendliness, explicit visa sponsorship, salary, stages, and evidence-backed "
            "requirements. Never fabricate uncertain facts; mark ambiguous items as 'uncertain'.\n\n"
            f"Title: {title}\nCompany: {company}\nDescription:\n{description}"
        )
        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": AIJobAnalysisSchema,
            },
        )
        raw = json.loads(response.text)
        return AIJobAnalysisSchema.model_validate(raw)

    async def generate_document(self, doc_type: str, language: str, candidate: dict[str, Any], job: dict[str, Any]) -> str:
        client = self._client()
        lang_label = "Japanese" if language == "ja" else "English"
        prompt = (
            f"Generate a tailored {doc_type} in {lang_label} strictly using ONLY the verified candidate facts below. "
            "Do NOT invent employers, degrees, certifications, JLPT levels, or achievements.\n\n"
            f"Verified Candidate:\n{json.dumps(candidate, ensure_ascii=False)}\n\n"
            f"Target Vacancy:\n{json.dumps(job, ensure_ascii=False)}"
        )
        response = client.models.generate_content(model=self.model, contents=prompt)
        return response.text or ""
