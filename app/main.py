"""Builds the FastAPI app.

Run locally:  uvicorn app.main:create_app --factory --reload
API docs:     http://localhost:8000/docs

`create_app` is a factory: tests call it with their own Settings (an
in-memory database, a known token), so nothing touches your real data.
"""

import logging
import os
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import DEFAULT_INGEST_TOKEN, Settings
from .db import Base, make_engine, make_session_factory
from .routes import router

logger = logging.getLogger("uvicorn.error")


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings()

    engine = make_engine(settings.database_url)
    # Week 1: create missing tables on startup. Schema migrations (Alembic)
    # arrive with the first change to an existing table; see docs/ROADMAP.md.
    Base.metadata.create_all(engine)

    if settings.ingest_token == DEFAULT_INGEST_TOKEN:
        logger.warning("INGEST_TOKEN is the default 'dev-token'. Set a real secret before deploying.")

    app = FastAPI(
        title="Signalroom",
        version="0.1.0",
        description="Turns alert storms into a short list of incidents.",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)

    # Lets the landing page (a different website) read public stats.
    origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"])

    app.include_router(router)
    return app
