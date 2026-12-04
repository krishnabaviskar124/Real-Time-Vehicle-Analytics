import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import psycopg
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

PROTOTYPE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = PROTOTYPE_DIR.parent

# Reuse backend/.env or root .env as fallback if prototype-cpu/.env is not created yet
load_dotenv(PROTOTYPE_DIR / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")
load_dotenv(PROJECT_ROOT / ".env")


class DatabaseConfigError(RuntimeError):
    """Raised when required PostgreSQL configuration is missing or invalid."""


@dataclass(frozen=True)
class DatabaseSettings:
    host: str
    port: int
    name: str
    user: str
    password: str
    connect_timeout: int


def load_db_settings() -> DatabaseSettings:
    """Load PostgreSQL connection settings from environment variables."""
    raw_port = os.getenv("DB_PORT", "5432").strip()
    raw_timeout = os.getenv("DB_CONNECT_TIMEOUT", "5").strip()

    try:
        port = int(raw_port)
        if not (1 <= port <= 65535):
            raise ValueError
    except ValueError as exc:
        raise DatabaseConfigError("DB_PORT must be an integer between 1 and 65535.") from exc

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

    if not host or not name or not user or not password:
        raise DatabaseConfigError(
            "DB_HOST, DB_NAME, DB_USER, and DB_PASSWORD must be configured in .env."
        )

    return DatabaseSettings(
        host=host,
        port=port,
        name=name,
        user=user,
        password=password,
        connect_timeout=connect_timeout,
    )


class PostgresEventWriter:
    """Inserts genuine vehicle line-crossing events into vehicle_analytics.vehicle_events."""

    def __init__(self, settings: Optional[DatabaseSettings] = None) -> None:
        self.settings = settings or load_db_settings()
        self._conn: Optional[psycopg.Connection] = None
        self._vehicle_id_is_int: Optional[bool] = None

    def connect(self) -> None:
        """Establish PostgreSQL connection and inspect vehicle_id column type."""
        if self._conn is not None and not self._conn.closed:
            return

        self._conn = psycopg.connect(
            host=self.settings.host,
            port=self.settings.port,
            dbname=self.settings.name,
            user=self.settings.user,
            password=self.settings.password,
            connect_timeout=self.settings.connect_timeout,
        )
        self._inspect_vehicle_id_type()
        logger.info(
            "Connected to PostgreSQL database '%s' on %s:%d",
            self.settings.name,
            self.settings.host,
            self.settings.port,
        )

    def _inspect_vehicle_id_type(self) -> None:
        if self._conn is None or self._vehicle_id_is_int is not None:
            return
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT data_type
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'vehicle_events'
                  AND column_name = 'vehicle_id';
                """
            )
            row = cur.fetchone()
        if row and row[0] in ("smallint", "integer", "bigint"):
            self._vehicle_id_is_int = True
        else:
            self._vehicle_id_is_int = False

    def write_crossing_event(
        self,
        vehicle_id: int,
        vehicle_type: str,
        vehicle_color: str,
        direction: str,
        confidence: float,
        crossing_line: str,
        event_type: str = "line_crossing",
        detected_at: Optional[datetime] = None,
    ) -> Optional[int]:
        """Insert one vehicle_events row using a parameterized query and return new ID."""
        timestamp = detected_at or datetime.now(timezone.utc)
        self.connect()
        assert self._conn is not None

        bound_vehicle_id: int | str = (
            int(vehicle_id) if self._vehicle_id_is_int else str(vehicle_id)
        )

        query = """
            INSERT INTO vehicle_events (
                vehicle_id,
                vehicle_type,
                vehicle_color,
                direction,
                event_type,
                confidence,
                crossing_line,
                detected_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id;
        """
        params = (
            bound_vehicle_id,
            vehicle_type,
            vehicle_color,
            direction,
            event_type,
            round(float(confidence), 4),
            crossing_line,
            timestamp,
        )

        try:
            with self._conn.cursor() as cur:
                cur.execute(query, params)
                row = cur.fetchone()
            self._conn.commit()
            return int(row[0]) if row else None
        except psycopg.OperationalError:
            # Attempt a single reconnect if the PostgreSQL connection dropped
            self.close()
            self.connect()
            assert self._conn is not None
            with self._conn.cursor() as cur:
                cur.execute(query, params)
                row = cur.fetchone()
            self._conn.commit()
            return int(row[0]) if row else None
        except psycopg.Error:
            if self._conn is not None and not self._conn.closed:
                self._conn.rollback()
            raise

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()
        self._conn = None
