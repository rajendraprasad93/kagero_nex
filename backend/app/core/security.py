"""Security helpers for URL validation (SSRF protection) and upload confinement."""

import ipaddress
import os
import re
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".jpeg"}


def validate_safe_external_url(raw_url: str) -> str:
    """Reject non-HTTP(S) schemes and loopback/private/link-local targets."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname:
        raise ValueError("URL must use http or https with a valid hostname.")

    host = parsed.hostname.lower()
    if host in {"localhost", "metadata.google.internal"}:
        raise ValueError("Localhost and metadata endpoints are not allowed.")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
            raise ValueError("Private, loopback, and link-local IP ranges are blocked.")
    except ValueError as exc:
        if "blocked" in str(exc):
            raise
        # Hostname is a domain name, not an IP literal.
    return parsed.geturl()


def sanitize_filename(filename: str) -> str:
    """Strip path separators and constrain characters for safe storage."""
    base = os.path.basename(filename).strip()
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    if not cleaned:
        raise ValueError("Invalid filename.")
    ext = Path(cleaned).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {ext}")
    return cleaned


def resolve_confined_path(base_dir: str, relative_name: str) -> Path:
    """Ensure resolved path remains strictly inside base_dir."""
    root = Path(base_dir).resolve()
    target = (root / relative_name).resolve()
    if not str(target).startswith(str(root) + os.sep):
        raise ValueError("Path escapes storage root.")
    return target
