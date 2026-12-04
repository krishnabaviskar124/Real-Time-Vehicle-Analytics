import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .config import DatabaseConfigError
from .db import (
    check_database_connection,
    fetch_analytics_summary,
    fetch_recent_events,
)

logger = logging.getLogger(__name__)

INFERENCE_STALE_SECONDS = 10.0

_inference_lock = threading.Lock()
_inference_state: dict[str, Any] = {
    "active": False,
    "fps": 0.0,
    "mode": "cpu-prototype",
    "publishing": False,
    "annotated_stream": "traffic_annotated",
    "last_heartbeat_monotonic": None,
    "last_heartbeat_at": None,
}


class InferenceHeartbeat(BaseModel):
    active: bool = True
    fps: float = Field(default=0.0, ge=0.0)
    mode: str = Field(default="cpu-prototype", min_length=1, max_length=64)
    publishing: bool = False
    annotated_stream: str = Field(default="traffic_annotated", min_length=1, max_length=128)


app = FastAPI(
    title="Real-Time Vehicle Analytics API",
    description="Backend API for vehicle detection and traffic analytics",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _execute_db_operation(operation: Callable[[], Any]) -> Any:
    """Run a database operation and translate database errors into clean HTTP responses."""
    try:
        return operation()
    except DatabaseConfigError as exc:
        logger.warning("Database configuration error: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except psycopg.OperationalError as exc:
        logger.error("PostgreSQL connection failure: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Database connection failed. Verify PostgreSQL is running and credentials are valid.",
        ) from exc
    except psycopg.Error as exc:
        logger.error("PostgreSQL query error: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="A database error occurred while processing the request.",
        ) from exc


def _build_inference_status_snapshot() -> dict[str, Any]:
    with _inference_lock:
        last_mono = _inference_state["last_heartbeat_monotonic"]
        is_fresh = (
            last_mono is not None
            and (time.monotonic() - last_mono) <= INFERENCE_STALE_SECONDS
        )
        is_active = bool(_inference_state["active"] and is_fresh)
        return {
            "active": is_active,
            "fps": _inference_state["fps"] if is_active else 0.0,
            "mode": _inference_state["mode"],
            "publishing": bool(_inference_state["publishing"] and is_active),
            "annotated_stream": _inference_state["annotated_stream"],
            "last_heartbeat_at": _inference_state["last_heartbeat_at"],
            "stale_after_seconds": INFERENCE_STALE_SECONDS,
        }


@app.get("/")
def home():
    return {
        "message": "Real-Time Vehicle Analytics API is running",
        "status": "success",
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "vehicle-analytics-backend",
    }


@app.get("/api/health/db")
def database_health_check():
    return _execute_db_operation(check_database_connection)


@app.post("/api/inference/heartbeat")
def post_inference_heartbeat(payload: InferenceHeartbeat):
    now_utc = datetime.now(timezone.utc).isoformat()
    with _inference_lock:
        _inference_state["active"] = payload.active
        _inference_state["fps"] = payload.fps
        _inference_state["mode"] = payload.mode
        _inference_state["publishing"] = payload.publishing
        _inference_state["annotated_stream"] = payload.annotated_stream
        _inference_state["last_heartbeat_monotonic"] = time.monotonic()
        _inference_state["last_heartbeat_at"] = now_utc

    return _build_inference_status_snapshot()


@app.get("/api/inference/status")
def get_inference_status():
    return _build_inference_status_snapshot()


@app.get("/api/events")
def get_vehicle_events(
    limit: int = Query(default=50, ge=1, le=500, description="Maximum number of recent events to return"),
    offset: int = Query(default=0, ge=0, description="Number of records to skip for pagination"),
    vehicle_type: str | None = Query(default=None, description="Optional filter by vehicle_type"),
    vehicle_color: str | None = Query(default=None, description="Optional filter by vehicle_color"),
    event_type: str | None = Query(default=None, description="Optional filter by event_type"),
    direction: str | None = Query(default=None, description="Optional filter by direction"),
):
    events = _execute_db_operation(
        lambda: fetch_recent_events(
            limit=limit,
            offset=offset,
            vehicle_type=vehicle_type,
            vehicle_color=vehicle_color,
            event_type=event_type,
            direction=direction,
        )
    )
    return {
        "count": len(events),
        "limit": limit,
        "offset": offset,
        "events": events,
    }


@app.get("/api/analytics/summary")
def get_analytics_summary():
    return _execute_db_operation(fetch_analytics_summary)
