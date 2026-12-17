"""Settings, read from environment variables (or a local .env file).

Every field reads the environment when a Settings object is created, so tests
can build their own Settings(...) with different values.
"""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

DEFAULT_INGEST_TOKEN = "dev-token"


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    # SQLite file for local development; a Postgres URL in production.
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./signalroom.db"))
    # Shared secret that alert sources send as "Authorization: Bearer <token>".
    ingest_token: str = field(default_factory=lambda: _env("INGEST_TOKEN", DEFAULT_INGEST_TOKEN))


def sqlalchemy_url(url: str) -> str:
    """Hosting providers hand out URLs like postgres://...; SQLAlchemy needs
    the driver named explicitly (postgresql+psycopg://...)."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url
