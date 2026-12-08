from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api.v1 import api_v1_router
from backend.app.core.logging import get_logger, setup_logging
from backend.app.core.settings import get_settings
from backend.app.database import test_database_connection


settings = get_settings()
setup_logging(settings.LOG_LEVEL)
logger = get_logger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    description="Proactive Relocation Intelligence for Disaster-Prone Habitations (SIH26191, MHA/NDRF)",
    version=settings.APP_VERSION,
)


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"error": "bad_request", "detail": str(exc)})


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled application error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": "internal_server_error", "detail": "An unexpected error occurred."},
    )

# Configure CORS for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include versioned API routers
app.include_router(api_v1_router)


# --------------------------------------------------
# Root & Health Check Endpoints (Preserved)
# --------------------------------------------------

@app.get("/")
def root():
    return {
        "project": "Surakshit Basti",
        "status": "running",
        "version": settings.APP_VERSION,
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.get("/health/db")
def database_health():
    postgis_version = test_database_connection()

    return {
        "database": "connected",
        "postgis_version": postgis_version,
    }