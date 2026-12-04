import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load .env from backend/ first, then project root without overriding existing OS env vars
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(PROJECT_ROOT / ".env")


class DatabaseConfigError(RuntimeError):
    """Raised when required database configuration is missing or invalid."""


@dataclass(frozen=True)
class DatabaseSettings:
    host: str
    port: int
    name: str
    user: str
    password: str
    connect_timeout: int


def get_database_settings() -> DatabaseSettings:
    """Read PostgreSQL connection settings from environment variables."""
    raw_port = os.getenv("DB_PORT", "5432").strip()
    raw_timeout = os.getenv("DB_CONNECT_TIMEOUT", "5").strip()

    try:
        port = int(raw_port)
        if not (1 <= port <= 65535):
            raise ValueError
    except ValueError as exc:
        raise DatabaseConfigError("DB_PORT must be a valid integer between 1 and 65535.") from exc

    try:
        connect_timeout = int(raw_timeout)
        if connect_timeout < 1:
            raise ValueError
    except ValueError as exc:
        raise DatabaseConfigError("DB_CONNECT_TIMEOUT must be a positive integer.") from exc

    host = os.getenv("DB_HOST", "localhost").strip()
    name = os.getenv("DB_NAME", "vehicle_analytics").strip()
    user = os.getenv("DB_USER", "vehicle_admin").strip()
    password = os.getenv("DB_PASSWORD", "")

    if not host or not name or not user:
        raise DatabaseConfigError("DB_HOST, DB_NAME, and DB_USER must be non-empty.")

    return DatabaseSettings(
        host=host,
        port=port,
        name=name,
        user=user,
        password=password,
        connect_timeout=connect_timeout,
    )
