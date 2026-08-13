"""FastAPI application entrypoint for the Hermes AI agent platform backend.

Wires up CORS, the SQLite lifespan initialization, all API routers, and
optional static file serving for the frontend build.
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from auth import get_current_user
from config import APP_PORT, APP_TITLE, SESSION_SECRET_KEY
from database import init_db
from routers import agents as agents_router
from routers import auth as auth_router
from routers import chat as chat_router
from routers import config as config_router
from routers import conversations as conversations_router
from routers import automations as automations_router
from routers import skills as skills_router
from routers import dify_explore as dify_explore_router
from routers import models as models_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("hermes.backend")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database on startup."""
    logger.info("Initializing database...")
    await init_db()
    logger.info("Database ready.")
    yield
    logger.info("Shutting down.")


app = FastAPI(
    title=APP_TITLE,
    description="Agent platform backend integrating Hermes Agent and Dify agents.",
    version="1.0.0",
    lifespan=lifespan,
)

# Session support (required for login/logout cookies).
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET_KEY,
    max_age=60 * 60 * 24 * 7,  # 7 days
    same_site="lax",
    https_only=False,
)

# CORS: keep credentials enabled for session cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5175", "http://127.0.0.1:5175"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health():
    """Simple health-check endpoint."""
    return {"status": "ok", "service": APP_TITLE}


# Register API routers.
app.include_router(auth_router.router, prefix="/api", tags=["auth"])
app.include_router(config_router.router, prefix="/api", tags=["config"])
app.include_router(
    agents_router.router,
    prefix="/api/agents",
    tags=["agents"],
    dependencies=[Depends(get_current_user)],
)
app.include_router(
    conversations_router.router,
    prefix="/api/conversations",
    tags=["conversations"],
    dependencies=[Depends(get_current_user)],
)
app.include_router(
    chat_router.router,
    prefix="/api",
    tags=["chat"],
    dependencies=[Depends(get_current_user)],
)
app.include_router(
    automations_router.router,
    tags=["automations"],
)
app.include_router(
    skills_router.router,
    tags=["skills"],
)
app.include_router(
    dify_explore_router.router,
    tags=["dify-explore"],
)
app.include_router(
    models_router.router,
    prefix="/api",
    tags=["models"],
    dependencies=[Depends(get_current_user)],
)


# Optionally serve a built frontend from a ``static`` directory. API
# routes are registered first so they take precedence over the catch-all
# static mount.
_STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
if os.path.isdir(_STATIC_DIR):
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=APP_PORT, reload=True)
