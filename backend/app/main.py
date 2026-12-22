"""FastAPI main entry point using MongoDB (async PyMongo), Agentic AI Orchestrator, and persistent asyncio task queue."""

import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.mongodb import connect_mongodb, close_mongodb, ping_mongodb
from app.core.security import enforce_rate_limit
from app.api.v1.routes import router as v1_router

configure_logging()
settings = get_settings()
logger = logging.getLogger("kagero.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    for warning in settings.validate_startup():
        logger.warning("Startup validation: %s", warning)
    try:
        await connect_mongodb()
    except Exception as exc:
        logger.warning("MongoDB unavailable at startup (%s). Health check will report disconnected.", exc)
    yield
    await close_mongodb()


app = FastAPI(
    title="KAGERO NEX API",
    description="AI-powered Japan job discovery, career intelligence, and application automation backend (FastAPI + MongoDB + Async PyMongo).",
    version="2.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Correlation-ID"],
)


@app.middleware("http")
async def security_and_correlation_middleware(request: Request, call_next):
    corr_id = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex[:12]
    max_bytes = settings.max_request_body_mb * 1024 * 1024
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > max_bytes:
        return JSONResponse(status_code=413, content={"error": f"Request exceeds {settings.max_request_body_mb} MB limit."})
    enforce_rate_limit(request, settings.rate_limit_per_minute)
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = corr_id
    return response


app.include_router(v1_router, prefix="/api")


@app.get("/api/health", tags=["Health"])
async def health_check() -> dict:
    mongo_status = await ping_mongodb()
    return {
        "status": "ok" if mongo_status.get("connected") else "degraded",
        "service": "kagero-nex-fastapi-mongodb",
        "mongodb": mongo_status,
        "gemini_configured": bool(settings.effective_gemini_key),
        "gemini_model": settings.gemini_model,
        "playwright_enabled": settings.enable_playwright_automation,
        "storage_provider": settings.storage_provider,
        "task_queue": "mongodb_asyncio_persistent",
        "demo_mode": settings.kagero_demo_mode,
    }
