# KAGERO NEX — Find Beyond. Move Forward.

AI-powered job discovery, career intelligence, and application automation platform built for international candidates seeking employment in Japan.

## Architecture

This repository ships two cleanly aligned layers:

1. **Frontend (`/src`)** — React 19, TypeScript, Vite, Tailwind CSS v4, Lucide icons, and Recharts. Uses the exact KAGERO NEX palette (`#FFF2E0`, `#C0C9EE`, `#A2AADB`, `#898AC4`, `#25243A`, `#68677A`, `#27845B`, `#C58B37`, `#C65B62`). Includes full profile CRUD, real paginated job discovery with salary/skill/source filters, JLPT gap & resume improvement intelligence, application success analytics & event timelines, persistent task queue & agent log monitoring, source testing/toggling, and a Career Assistant with a Japanese hiring glossary.
2. **Production Python FastAPI Backend (`/backend/app`)** — Python 3.12, FastAPI, Pydantic v2, **MongoDB** via the official **asynchronous PyMongo API (`AsyncMongoClient`)** (23 logical collections + 6 technical collections with unique & compound indexes), **persistent MongoDB-backed asyncio task queue** (`backend/app/workers/task_queue.py`), **modular Agentic AI orchestrator** (Agents 1–8 + `KageroOrchestrator`), HTTPX + BeautifulSoup collectors with SSRF & `robots.txt` checks, Playwright browser automation adapters, PyMuPDF / python-docx document processing, Azure Blob / Local private storage, and consolidated server-side **Google Gemini AI** (`EMERGENT_LLM_KEY` or `GEMINI_API_KEY`).
3. **Interactive Preview Runtime (`server.ts` + `backend/runtime_engine.py` + `backend/runtime_extensions.py`)** — Serves the live workspace on port 3000 with every `/api/*` mutation, deterministic eligibility check, weighted match score, SSRF validation, intelligence summary, and one-click `APPLY NOW` workflow executed directly in Python (SQLite local preview DB), while Gemini analysis, document generation, and Career Assistant calls run server-side through the `@google/genai` Interactions API with retry and usage telemetry.

## Demonstration Mode & External Integrations

All pre-loaded companies, vacancies, resumes, and application records are **clearly labelled Demonstration Mode data**. No demonstration record is ever represented as a live employer submission.

| Component | Preview Sandbox Status | Production Deployment Path |
| --- | --- | --- |
| Python Business Logic & Eligibility Engine | Active (`backend/runtime_engine.py` + `runtime_extensions.py`) | FastAPI (`backend/app/main.py`) |
| Google Gemini AI | Live when `GEMINI_API_KEY` is configured | `EMERGENT_LLM_KEY` or `GEMINI_API_KEY` (server-side) |
| MongoDB + Async PyMongo | Unconfigured in preview (SQLite fallback active) | `docker-compose.yml` (`mongo:7`) + `backend/app/core/mongodb.py` |
| Persistent Asyncio Task Queue | Preview queue table active | `python -m app.workers.task_queue` worker service |
| Playwright Browser Automation | Unconfigured in preview (Manual Handoff active) | `ENABLE_PLAYWRIGHT_AUTOMATION=true` in `backend/Dockerfile` |
| Azure Blob Storage | Local fallback active | Set `AZURE_STORAGE_CONNECTION_STRING` |

## Running the Production Python Stack

```bash
cp backend/.env.example backend/.env
# Configure MONGO_URL / MONGODB_DB_NAME and EMERGENT_LLM_KEY or GEMINI_API_KEY
docker compose up --build
```

OpenAPI interactive docs are served at `http://localhost:8000/api/docs`.

### Proxying Vite Directly to FastAPI

```bash
VITE_USE_FASTAPI=true FASTAPI_URL=http://127.0.0.1:8000 npm run dev
```

### Migrating Local Preview Data to MongoDB

An idempotent migration script preserves Demonstration Mode flags and upserts on unique keys without deleting the source SQLite database:

```bash
python3 backend/app/migrations/sqlite_to_mongodb.py
```

## Running Backend Unit Tests

```bash
python3 backend/tests/test_kagero_nex.py
# Or with pytest installed:
pytest backend/tests/
```

The test suite verifies 8 core areas: mandatory eligibility override, preferred-skill bonus scoring, SSRF blocking, profile child CRUD, intelligence summary & Japanese glossary, v2 job pagination/filtering, deduplication & adapter selection, and task queue / agent log / unverified confirmation guards.

> Note: Legacy PostgreSQL/SQLAlchemy/Celery files from the initial scaffold may remain for reference only; `/backend/app/core/mongodb.py`, `/backend/app/workers/task_queue.py`, and `/backend/app/agents/orchestrator.py` are the active production architecture.
