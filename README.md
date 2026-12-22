# KAGERO NEX — Find Beyond. Move Forward.

AI-powered job discovery, career intelligence, and application automation platform built for international candidates seeking employment in Japan.

## Architecture

This repository ships two cleanly aligned layers:

1. **Frontend (`/src`)** — React 19, TypeScript, Vite, Tailwind CSS v4, Lucide icons, and Recharts. Uses the exact KAGERO NEX palette (`#FFF2E0`, `#C0C9EE`, `#A2AADB`, `#898AC4`, `#25243A`, `#68677A`, `#27845B`, `#C58B37`, `#C65B62`).
2. **Production Python FastAPI Backend (`/backend/app`)** — Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (23 relational PostgreSQL tables), Alembic migrations, HTTPX + BeautifulSoup collectors, Playwright browser automation adapters, PyMuPDF / python-docx document processing, Celery + Redis background workers, Azure Blob / Local private storage, and server-side Google Gemini AI.
3. **Interactive Preview Runtime (`server.ts` + `backend/runtime_engine.py`)** — Serves the live workspace on port 3000 with every `/api/*` mutation, deterministic eligibility check, weighted match score, resume parser, deduplication engine, and one-click `APPLY NOW` workflow executed directly in Python (SQLite local preview DB), while Gemini analysis and document generation run server-side through the `@google/genai` Interactions API.

## Demonstration Mode & External Integrations

All pre-loaded companies, vacancies, resumes, and application records are **clearly labelled Demonstration Mode data**. No demonstration record is ever represented as a live employer submission.

| Component | Preview Sandbox Status | Production Deployment Path |
| --- | --- | --- |
| Python Business Logic & Eligibility Engine | Active (`backend/runtime_engine.py`) | FastAPI (`backend/app/main.py`) |
| Google Gemini AI | Live when `GEMINI_API_KEY` is configured | Server-side `GEMINI_API_KEY` |
| PostgreSQL + Alembic (23 tables) | Unconfigured in preview (SQLite fallback) | `docker-compose.yml` + `alembic upgrade head` |
| Redis + Celery Workers / Beat | Unconfigured in preview | `worker` & `beat` services in `docker-compose.yml` |
| Playwright Browser Automation | Unconfigured in preview (Manual Handoff active) | `ENABLE_PLAYWRIGHT_AUTOMATION=true` in `backend/Dockerfile` |
| Azure Blob Storage | Local fallback active | Set `AZURE_STORAGE_CONNECTION_STRING` |

## Running the Production Python Stack

```bash
cp backend/.env.example backend/.env
# Configure GEMINI_API_KEY and POSTGRES_PASSWORD in backend/.env
docker compose up --build
docker compose exec backend alembic upgrade head
```

OpenAPI interactive docs are served at `http://localhost:8000/api/docs`.

## Running Backend Unit Tests

```bash
python3 backend/tests/test_kagero_nex.py
# Or with pytest installed:
pytest backend/tests/
```
