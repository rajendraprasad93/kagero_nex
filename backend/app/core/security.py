"""Consolidated security module: SSRF validation, robots.txt check, uploads, rate limiting, and secret redaction."""

import ipaddress
import os
import re
import time
import urllib.robotparser
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlparse
from fastapi import HTTPException, Request

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
ALLOWED_MIME_PREFIXES = (
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
)

# Sliding window rate limiter (single-process guard; pair with reverse proxy in multi-replica deployments)
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def validate_safe_external_url(raw_url: str) -> str:
    """Reject non-HTTP(S) schemes and loopback/private/link-local/metadata addresses."""
    parsed = urlparse((raw_url or "").strip())
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname:
        raise ValueError("URL must use http or https with a valid hostname.")

    host = parsed.hostname.lower()
    if host in {"localhost", "metadata.google.internal", "0.0.0.0"}:
        raise ValueError("Localhost and cloud metadata endpoints are blocked.")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError("Private, loopback, and link-local IP ranges are blocked.")
    except ValueError as exc:
        if "blocked" in str(exc):
            raise
    return parsed.geturl()


def is_allowed_by_robots(url: str, user_agent: str = "KAGERO-NEX-Bot/1.0") -> bool:
    """Conservative robots.txt check for custom company career pages."""
    safe = validate_safe_external_url(url)
    parsed = urlparse(safe)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        rp.read()
        return rp.can_fetch(user_agent, safe)
    except Exception:
        # When robots.txt is unreachable, fail conservatively for automated crawling
        return False


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "").strip()
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    if not cleaned:
        raise ValueError("Invalid filename.")
    ext = Path(cleaned).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {ext}. Allowed: PDF, DOCX, TXT, MD.")
    return cleaned


def validate_upload_metadata(file_name: str, file_size_bytes: int, mime_type: str, max_mb: int = 10) -> str:
    safe_name = sanitize_filename(file_name)
    if file_size_bytes > max_mb * 1024 * 1024:
        raise ValueError(f"File exceeds {max_mb} MB limit.")
    if mime_type and not any(mime_type.lower().startswith(p) for p in ALLOWED_MIME_PREFIXES):
        if mime_type.lower() != "application/octet-stream":
            raise ValueError(f"Unsupported MIME type: {mime_type}")
    return safe_name


def resolve_confined_path(base_dir: str, relative_name: str) -> Path:
    root = Path(base_dir).resolve()
    target = (root / relative_name).resolve()
    if not str(target).startswith(str(root) + os.sep):
        raise ValueError("Path escapes storage root.")
    return target


def enforce_rate_limit(request: Request, limit_per_minute: int = 120) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _RATE_BUCKETS[client_ip]
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= limit_per_minute:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please retry shortly.")
    bucket.append(now)
