"""Resume and document text extraction using PyMuPDF, python-docx, or stdlib XML fallback."""

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any


def extract_text_from_bytes(file_name: str, data: bytes) -> str:
    """Extract plain text from PDF, DOCX, TXT, or Markdown uploads."""
    lower = file_name.lower()
    if lower.endswith(".txt") or lower.endswith(".md"):
        return data.decode("utf-8", errors="replace")

    if lower.endswith(".docx"):
        try:
            import docx  # type: ignore
            document = docx.Document(io.BytesIO(data))
            return "\n".join(p.text for p in document.paragraphs if p.text.strip())
        except Exception:
            # Stdlib ZIP/XML fallback for DOCX files
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
            return " ".join(texts)

    if lower.endswith(".pdf"):
        try:
            import fitz  # PyMuPDF type: ignore
            pdf = fitz.open(stream=data, filetype="pdf")
            return "\n".join(page.get_text() for page in pdf)
        except Exception:
            return data.decode("latin-1", errors="ignore")[:8000]

    raise ValueError("Unsupported document type. Upload PDF, DOCX, TXT, or MD.")


def extract_structured_facts_deterministic(text: str) -> dict[str, Any]:
    """Extract verifiable contact, skill, JLPT, and degree hints for candidate confirmation."""
    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    phone_match = re.search(r"\+?\d[\d\s\-()]{7,18}\d", text)
    jlpt_match = re.search(r"\bJLPT\s*N[1-5]\b|\bN[1-5]\b", text, re.IGNORECASE)
    github_match = re.search(r"https?://github\.com/[\w.-]+", text, re.IGNORECASE)
    linkedin_match = re.search(r"https?://(?:www\.)?linkedin\.com/in/[\w.-]+", text, re.IGNORECASE)

    known_skills = [
        "Python", "TypeScript", "JavaScript", "C++", "Rust", "Go", "Java", "SQL",
        "FastAPI", "React", "PyTorch", "TensorFlow", "Scikit-learn", "Docker",
        "Kubernetes", "AWS", "GCP", "Azure", "PostgreSQL", "Redis", "Celery",
        "Linux", "ROS2", "MQTT", "Embedded C", "ESP32", "Playwright",
    ]
    low = text.lower()
    detected_skills = [s for s in known_skills if re.search(rf"(?<!\w){re.escape(s.lower())}(?!\w)", low)]

    return {
        "email": email_match.group(0) if email_match else "",
        "phone": phone_match.group(0).strip() if phone_match else "",
        "jlpt_level": jlpt_match.group(0).upper().replace("JLPT", "").strip() if jlpt_match else "",
        "github_url": github_match.group(0) if github_match else "",
        "linkedin_url": linkedin_match.group(0) if linkedin_match else "",
        "detected_skills": detected_skills,
        "verification_required": True,
        "char_count": len(text),
    }
