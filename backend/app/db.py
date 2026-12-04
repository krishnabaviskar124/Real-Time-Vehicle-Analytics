from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from .config import DatabaseConfigError, get_database_settings

ALLOWED_EVENT_FILTERS = ("vehicle_type", "vehicle_color", "event_type", "direction")
ALLOWED_SUMMARY_COLUMNS = ("vehicle_type", "vehicle_color")


@contextmanager
def get_db_connection() -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """Open and yield a Psycopg 3 PostgreSQL connection with dict rows."""
    settings = get_database_settings()
    if not settings.password:
        raise DatabaseConfigError(
            "Database password is not configured. Set DB_PASSWORD in your .env file."
        )

    conn = psycopg.connect(
        host=settings.host,
        port=settings.port,
        dbname=settings.name,
        user=settings.user,
        password=settings.password,
        connect_timeout=settings.connect_timeout,
        row_factory=dict_row,
    )
    try:
        yield conn
    finally:
        conn.close()


def check_database_connection() -> dict[str, Any]:
    """Verify PostgreSQL connectivity and confirm the vehicle_events table exists."""
    settings = get_database_settings()
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    1 AS connected,
                    current_database() AS database_name,
                    to_regclass('public.vehicle_events') IS NOT NULL AS vehicle_events_table;
                """
            )
            row = cur.fetchone()

    return {
        "status": "connected",
        "database": row["database_name"] if row else settings.name,
        "vehicle_events_table": bool(row["vehicle_events_table"]) if row else False,
    }


def fetch_recent_events(
    limit: int = 50,
    offset: int = 0,
    vehicle_type: str | None = None,
    vehicle_color: str | None = None,
    event_type: str | None = None,
    direction: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve recent rows from vehicle_events ordered by detected_at descending."""
    raw_filters = {
        "vehicle_type": vehicle_type,
        "vehicle_color": vehicle_color,
        "event_type": event_type,
        "direction": direction,
    }

    conditions: list[sql.SQL] = []
    params: list[Any] = []

    for column in ALLOWED_EVENT_FILTERS:
        value = raw_filters[column]
        if value is not None and value.strip():
            conditions.append(
                sql.SQL("LOWER({col}::text) = LOWER(%s)").format(col=sql.Identifier(column))
            )
            params.append(value.strip())

    where_clause = (
        sql.SQL("WHERE ") + sql.SQL(" AND ").join(conditions)
        if conditions
        else sql.SQL("")
    )

    query = sql.SQL(
        """
        SELECT
            id,
            vehicle_id,
            vehicle_type,
            vehicle_color,
            direction,
            event_type,
            confidence,
            crossing_line,
            detected_at,
            created_at
        FROM vehicle_events
        {where_clause}
        ORDER BY detected_at DESC, id DESC
        LIMIT %s OFFSET %s;
        """
    ).format(where_clause=where_clause)
    params.extend([limit, offset])

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()

    for row in rows:
        if isinstance(row.get("confidence"), Decimal):
            row["confidence"] = float(row["confidence"])

    return rows


def _fetch_grouped_counts(cur: psycopg.Cursor[dict[str, Any]], column: str) -> dict[str, int]:
    """Count rows grouped by a validated categorical column in vehicle_events."""
    if column not in ALLOWED_SUMMARY_COLUMNS:
        raise ValueError(f"Unsupported summary column: {column}")

    col_ident = sql.Identifier(column)
    query = sql.SQL(
        """
        SELECT
            COALESCE(NULLIF(TRIM({col}::text), ''), 'unknown') AS label,
            COUNT(*) AS count
        FROM vehicle_events
        GROUP BY COALESCE(NULLIF(TRIM({col}::text), ''), 'unknown')
        ORDER BY count DESC, label ASC;
        """
    ).format(col=col_ident)

    cur.execute(query)
    return {row["label"]: int(row["count"]) for row in cur.fetchall()}


def fetch_analytics_summary() -> dict[str, Any]:
    """Return total events and grouped counts by vehicle_type and vehicle_color."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total_events FROM vehicle_events;")
            total_row = cur.fetchone()
            total_events = int(total_row["total_events"]) if total_row else 0

            vehicle_type_counts = _fetch_grouped_counts(cur, "vehicle_type")
            vehicle_color_counts = _fetch_grouped_counts(cur, "vehicle_color")

    return {
        "total_events": total_events,
        "vehicle_type_counts": vehicle_type_counts,
        "vehicle_color_counts": vehicle_color_counts,
    }
