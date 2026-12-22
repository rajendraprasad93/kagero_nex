"""Permitted job discovery collectors with robots.txt check, retry backoff, normalization, and deduplication."""

import asyncio
import hashlib
import json
import re
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup
from app.core.security import is_allowed_by_robots, validate_safe_external_url


def compute_job_fingerprint(company: str, title: str, location: str, original_url: str) -> str:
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
        "company_initials": "".join(w[0] for w in company.split()[:2]).upper() or "KN",
        "location": location,
        "country": "Japan" if any(k in location.lower() for k in ["japan", "tokyo", "osaka", "kyoto", "yokohama", "fukuoka", "東京", "大阪"]) else raw.get("country", "Japan"),
        "description_en": raw.get("description_en", ""),
        "description_ja": raw.get("description_ja", ""),
        "original_url": url,
        "ats_type": ats_type,
        "source_name": source_name,
        "fingerprint": compute_job_fingerprint(company, title, location, url),
        "external_id": str(raw.get("external_id", "")),
        "is_demo_data": False,
        "status": "open",
    }


async def _get_with_retry(url: str, headers: dict[str, str] | None = None, max_retries: int = 3) -> httpx.Response:
    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        for attempt in range(max_retries):
            try:
                resp = await client.get(url, headers=headers or {"User-Agent": "KAGERO-NEX-Bot/1.0"})
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise httpx.HTTPStatusError("Retryable status", request=resp.request, response=resp)
                resp.raise_for_status()
                return resp
            except Exception as exc:
                last_exc = exc
                if attempt < max_retries - 1:
                    await asyncio.sleep(0.8 * (2 ** attempt))
    raise RuntimeError(f"Failed fetching {url} after {max_retries} attempts: {last_exc}")


class JobConnector(ABC):
    @abstractmethod
    async def fetch(self, careers_url: str, company_name: str) -> list[dict[str, Any]]: ...


class GreenhouseConnector(JobConnector):
    """Official Greenhouse Job Board API connector."""

    async def fetch(self, careers_url: str, company_name: str) -> list[dict[str, Any]]:
        safe_url = validate_safe_external_url(careers_url)
        board_token = urlparse(safe_url).path.strip("/").split("/")[-1]
        api_url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
        resp = await _get_with_retry(api_url)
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
        resp = await _get_with_retry(api_url)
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
    """Extracts Schema.org JobPosting JSON-LD only when robots.txt allows automated access."""

    async def fetch(self, careers_url: str, company_name: str) -> list[dict[str, Any]]:
        safe_url = validate_safe_external_url(careers_url)
        if not is_allowed_by_robots(safe_url):
            raise PermissionError("Automated access disallowed or robots.txt unreachable; use manual import.")
        resp = await _get_with_retry(safe_url)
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
                                "external_id": (item.get("identifier") or {}).get("value", ""),
                                "title": item.get("title", ""),
                                "company_name": company_name,
                                "location": ((item.get("jobLocation") or {}).get("address") or {}).get("addressLocality", "Tokyo, Japan"),
                                "description_en": item.get("description", ""),
                                "original_url": item.get("url", safe_url),
                            },
                            source_name="Structured JobPosting JSON-LD",
                            ats_type="custom",
                        )
                    )
        return results
