"""Permitted job discovery collectors, normalizers, and deduplication logic."""

import hashlib
import re
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup
from app.core.security import validate_safe_external_url


def compute_job_fingerprint(company: str, title: str, location: str, original_url: str) -> str:
    """Deterministic SHA-256 fingerprint preventing duplicate job ingestion."""
    norm = "|".join([
        re.sub(r"\s+", " ", company.strip().lower()),
        re.sub(r"\s+", " ", title.strip().lower()),
        re.sub(r"\s+", " ", location.strip().lower()),
        urlparse(original_url.strip()).path.rstrip("/").lower(),
    ])
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]


def normalize_job_record(raw: dict[str, Any], source_name: str, ats_type: str) -> dict[str, Any]:
    title = (raw.get("title") or "").strip()
    company = (raw.get("company_name") or "").strip()
    location = (raw.get("location") or "Tokyo, Japan").strip()
    url = validate_safe_external_url(raw.get("original_url") or "")
    return {
        "title": title,
        "company_name": company,
        "location": location,
        "country": "Japan" if any(k in location.lower() for k in ["japan", "tokyo", "osaka", "kyoto", "fukuoka", "東京", "大阪"]) else raw.get("country", "Japan"),
        "description_en": raw.get("description_en", ""),
        "description_ja": raw.get("description_ja", ""),
        "original_url": url,
        "ats_type": ats_type,
        "source_name": source_name,
        "fingerprint": compute_job_fingerprint(company, title, location, url),
        "external_id": str(raw.get("external_id", "")),
    }


class JobConnector(ABC):
    @abstractmethod
    async def fetch(self, careers_url: str, company_name: str) -> list[dict[str, Any]]: ...


class GreenhouseConnector(JobConnector):
    """Official Greenhouse Job Board API connector."""

    async def fetch(self, careers_url: str, company_name: str) -> list[dict[str, Any]]:
        safe_url = validate_safe_external_url(careers_url)
        board_token = urlparse(safe_url).path.strip("/").split("/")[-1]
        api_url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(api_url)
            resp.raise_for_status()
            jobs = resp.json().get("jobs", [])
        return [
            normalize_job_record(
                {
                    "external_id": j.get("id"),
                    "title": j.get("title", ""),
                    "company_name": company_name,
                    "location": (j.get("location") or {}).get("name", "Tokyo, Japan"),
                    "description_en": BeautifulSoup(j.get("content", ""), "html.parser").get_text(" ", strip=True),
                    "original_url": j.get("absolute_url", safe_url),
                },
                source_name="Greenhouse Job Board API",
                ats_type="greenhouse",
            )
            for j in jobs
        ]


class LeverConnector(JobConnector):
    """Official Lever Postings API connector."""

    async def fetch(self, careers_url: str, company_name: str) -> list[dict[str, Any]]:
        safe_url = validate_safe_external_url(careers_url)
        site = urlparse(safe_url).path.strip("/").split("/")[-1]
        api_url = f"https://api.lever.co/v0/postings/{site}?mode=json"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(api_url)
            resp.raise_for_status()
            postings = resp.json()
        return [
            normalize_job_record(
                {
                    "external_id": p.get("id"),
                    "title": p.get("text", ""),
                    "company_name": company_name,
                    "location": (p.get("categories") or {}).get("location", "Tokyo, Japan"),
                    "description_en": p.get("descriptionPlain", ""),
                    "original_url": p.get("hostedUrl", safe_url),
                },
                source_name="Lever Postings API",
                ats_type="lever",
            )
            for p in postings
        ]


class StructuredPageConnector(JobConnector):
    """Extracts Schema.org JobPosting JSON-LD from permitted company career pages."""

    async def fetch(self, careers_url: str, company_name: str) -> list[dict[str, Any]]:
        import json
        safe_url = validate_safe_external_url(careers_url)
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(safe_url, headers={"User-Agent": "KAGERO-NEX-Bot/1.0"})
            resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        results: list[dict[str, Any]] = []
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "{}")
            except json.JSONDecodeError:
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if item.get("@type") == "JobPosting":
                    results.append(
                        normalize_job_record(
                            {
                                "external_id": item.get("identifier", {}).get("value", ""),
                                "title": item.get("title", ""),
                                "company_name": company_name,
                                "location": (item.get("jobLocation") or {}).get("address", {}).get("addressLocality", "Tokyo, Japan"),
                                "description_en": item.get("description", ""),
                                "original_url": item.get("url", safe_url),
                            },
                            source_name="Structured JobPosting JSON-LD",
                            ats_type="custom",
                        )
                    )
        return results
