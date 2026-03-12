"""
Hauula Oceanfront Retreat — Property Management System
Entry point for the FastAPI application.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse

from app.models.database import init_db, get_db, async_session
from app.api.routes import public_router, admin_router
from app.services.scheduler import start_scheduler, stop_scheduler
from app.services.seed_rooms import seed_rooms
from config.settings import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Startup
    logger.info("Initializing database...")
    await init_db()

    # Seed rooms
    async with async_session() as db:
        result = await seed_rooms(db)
        logger.info(result)

    # Start background scheduler
    start_scheduler()
    logger.info("Hauula Oceanfront Retreat management system is running!")

    yield

    # Shutdown
    stop_scheduler()
    logger.info("System shut down.")


app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_DESCRIPTION,
    lifespan=lifespan,
)

# Static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Templates
templates = Jinja2Templates(directory="app/templates")

# API routes
app.include_router(public_router)
app.include_router(admin_router)


# ──────────────────────────────────────
# HTML page routes
# ──────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Public booking website."""
    return templates.TemplateResponse("public/index.html", {
        "request": request,
        "property_name": settings.PROPERTY_NAME,
        "address": settings.PROPERTY_ADDRESS,
        "weekly_base_rent": settings.WEEKLY_BASE_RENT,
        "addons": settings.ADDON_PRICES,
    })


@app.get("/admin", response_class=HTMLResponse)
async def admin_page(request: Request):
    """Admin dashboard."""
    return templates.TemplateResponse("admin/dashboard.html", {
        "request": request,
        "property_name": settings.PROPERTY_NAME,
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
