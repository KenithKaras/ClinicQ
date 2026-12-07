import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, status, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.supabase import supabase_admin
from app.core.security import (
    SecurityHeadersMiddleware,
    RequestSizeLimitMiddleware,
    global_exception_handler,
)
from app.routers import auth, clinics, bookings, appointments, notifications
from app.services.notifications.outbox import outbox_worker_loop, stop_outbox_worker

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: launch outbox background loop
    worker_task = asyncio.create_task(outbox_worker_loop())
    yield
    # Shutdown: stop outbox loop
    stop_outbox_worker()
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass

# In production: disable OpenAPI docs and schema inspection endpoints
app = FastAPI(
    title="ClinicQ Multi-Tenant SaaS API",
    version="1.0.0",
    description="Backend API for ClinicQ Clinic Queue and Management SaaS",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# Request size limiter (1MB)
app.add_middleware(RequestSizeLimitMiddleware)

# Strict production security headers
app.add_middleware(SecurityHeadersMiddleware)

# CORS configuration
# In production: exact origins from CORS_ORIGINS only (no local-network regex)
cors_regex = None if settings.is_production else r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?$"
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=cors_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Global unhandled exception handler
app.add_exception_handler(Exception, global_exception_handler)

# Register routers
app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(clinics.router, prefix=settings.API_V1_PREFIX)
app.include_router(bookings.router, prefix=settings.API_V1_PREFIX)
app.include_router(appointments.router, prefix=settings.API_V1_PREFIX)
app.include_router(notifications.router, prefix=settings.API_V1_PREFIX)

@app.get("/")
async def root():
    return {
        "service": "ClinicQ Multi-Tenant SaaS API",
        "status": "online",
        "version": "1.0.0",
        "environment": settings.ENVIRONMENT,
    }

@app.get(f"{settings.API_V1_PREFIX}/health", status_code=status.HTTP_200_OK)
async def health_check():
    """
    Production health & connectivity probe.
    """
    try:
        res = supabase_admin.table("public_clinics").select("id").limit(1).execute()
        return {
            "status": "healthy",
            "database": "connected",
            "region": "ap-south-1 (Mumbai)",
            "outbox_worker": "active",
        }
    except Exception as e:
        return {
            "status": "degraded",
            "database": "disconnected",
            "error": "Database connectivity probe failed",
        }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
