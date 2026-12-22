"""FastAPI application entry point with OpenAPI documentation, CORS, and health checks."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.api.v1.routes import router as v1_router

configure_logging()
settings = get_settings()

app = FastAPI(
    title="KAGERO NEX API",
    description="AI-powered job discovery, career intelligence, and application automation backend.",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(v1_router, prefix="/api")


@app.get("/api/health", tags=["Health"])
def health_check() -> dict:
    return {
        "status": "ok",
        "service": "kagero-nex-python-backend",
        "demo_mode": settings.kagero_demo_mode,
        "gemini_configured": bool(settings.gemini_api_key and settings.gemini_api_key != "MY_GEMINI_API_KEY"),
        "playwright_enabled": settings.enable_playwright_automation,
        "storage_provider": settings.storage_provider,
    }
