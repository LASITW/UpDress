import logging
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.core.config import settings
from app.core.logging_config import configure_logging
from app.core.rate_limit import limiter
from app.services.upkeep import find_problems
from app.api.routes import deck, swipes, outfits, listings, feed, brands, bookmarks, profile, reports, submissions

configure_logging()
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Startup validation — fail fast in production if secrets are default values
# ---------------------------------------------------------------------------
if settings.ENVIRONMENT == "production":
    if settings.SECRET_KEY == "change_me_in_production":
        logger.critical(
            "SECRET_KEY is set to the default value in production. "
            "Set a strong random SECRET_KEY environment variable and restart."
        )
        sys.exit(1)

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(
    title="UpDress API",
    description=(
        "Clothing discovery platform — marketplace aggregation, "
        "CLIP-powered aesthetic classification, and preference learning."
    ),
    version="0.1.0",
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# CORS
allowed_origins = [settings.FRONTEND_URL, "http://localhost:5173"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Session-ID"],
    expose_headers=["X-Session-ID", "X-Total-Count"],
    max_age=600,
)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(deck.router)
app.include_router(swipes.router)
app.include_router(outfits.router)
app.include_router(listings.router)
app.include_router(feed.router)
app.include_router(brands.router)
app.include_router(bookmarks.router)
app.include_router(profile.router)
app.include_router(submissions.router)
app.include_router(reports.router)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------
@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok", "environment": settings.ENVIRONMENT}


@app.get("/health/upkeep", tags=["meta"])
@limiter.limit("10/minute")
async def upkeep_health(request: Request):
    """For an outside monitor: 503 when the automatic jobs need a person. Details stay private."""
    ok = not await find_problems()
    return JSONResponse({"ok": ok}, status_code=200 if ok else 503)


# ---------------------------------------------------------------------------
# Global exception handler — prevents stack traces leaking to clients
# ---------------------------------------------------------------------------
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )
