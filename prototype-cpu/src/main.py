import argparse
import json
import logging
import os
import signal
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from dotenv import load_dotenv

from .color_classifier import classify_vehicle_color
from .detector import VehicleDetector
from .event_writer import DatabaseConfigError, PostgresEventWriter
from .line_crossing import LineCrossingCounter
from .rtsp_publisher import FFmpegRTSPPublisher
from .rtsp_reader import RTSPReader
from .tracker import SortTracker, TrackedVehicle

PROTOTYPE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = PROTOTYPE_DIR.parent

load_dotenv(PROTOTYPE_DIR / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")
load_dotenv(PROJECT_ROOT / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("prototype-cpu")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CPU-based vehicle detection, tracking, and line-crossing prototype."
    )
    parser.add_argument(
        "--source",
        default=os.getenv("RTSP_URL", "rtsp://127.0.0.1:8554/traffic"),
        help="RTSP URL or local video path (default from RTSP_URL env).",
    )
    parser.add_argument(
        "--annotated-url",
        default=os.getenv(
            "ANNOTATED_RTSP_URL", "rtsp://127.0.0.1:8554/traffic_annotated"
        ),
        help="Target RTSP URL for publishing annotated frames.",
    )
    parser.add_argument(
        "--no-publish",
        action="store_true",
        help="Disable publishing annotated frames to MediaMTX.",
    )
    parser.add_argument(
        "--backend-url",
        default=os.getenv("BACKEND_API_URL", "http://127.0.0.1:8000"),
        help="FastAPI backend base URL for inference heartbeat.",
    )
    parser.add_argument(
        "--no-heartbeat",
        action="store_true",
        help="Disable sending inference heartbeats to FastAPI.",
    )
    parser.add_argument(
        "--model",
        default=os.getenv("MODEL_PATH", "models/yolov8n.onnx"),
        help="Path to ONNX detection model relative to prototype-cpu/ or absolute.",
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=float(os.getenv("CONF_THRESHOLD", "0.40")),
        help="Minimum detection confidence threshold (default: 0.40).",
    )
    parser.add_argument(
        "--no-db",
        action="store_true",
        help="Run detection and tracking without writing events to PostgreSQL.",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Attempt to open an OpenCV window (requires GUI OpenCV build).",
    )
    parser.add_argument(
        "--save-preview",
        default=os.getenv("PREVIEW_PATH", ""),
        help="Optional file path to periodically write the latest annotated JPEG frame.",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Optional limit on processed frames (0 runs continuously).",
    )
    return parser.parse_args()


def _resolve_model_path(raw_path: str) -> Path:
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return PROTOTYPE_DIR / candidate


def annotate_frame(
    frame: np.ndarray,
    tracked: list[TrackedVehicle],
    colors_by_id: dict[int, str],
    counter: LineCrossingCounter,
    fps: float,
    total_crossings: int,
) -> np.ndarray:
    """Draw crossing line, bounding boxes, IDs, class, confidence, color, and FPS."""
    canvas = frame.copy()

    p1 = (int(counter.p1[0]), int(counter.p1[1]))
    p2 = (int(counter.p2[0]), int(counter.p2[1]))
    cv2.line(canvas, p1, p2, (0, 215, 255), 2)
    cv2.putText(
        canvas,
        f"Line: {counter.line_name} ({total_crossings})",
        (max(8, p1[0] + 6), max(20, p1[1] - 8)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 215, 255),
        2,
    )

    for vehicle in tracked:
        x1, y1, x2, y2 = [int(round(v)) for v in vehicle.bbox]
        color_label = colors_by_id.get(vehicle.track_id, "unknown")
        label = (
            f"ID:{vehicle.track_id} {vehicle.class_name} "
            f"{vehicle.confidence:.2f} [{color_label}]"
        )
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (50, 220, 100), 2)
        cv2.putText(
            canvas,
            label,
            (x1, max(18, y1 - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (50, 220, 100),
            2,
        )

    cv2.putText(
        canvas,
        f"CPU Prototype | FPS: {fps:.1f}",
        (12, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2,
    )
    return canvas


def _write_preview_atomic(path: Path, frame: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp.jpg")
    if cv2.imwrite(str(tmp_path), frame):
        tmp_path.replace(path)


def _send_heartbeat(
    backend_url: str,
    active: bool,
    fps: float,
    publishing: bool,
    annotated_stream: str,
) -> bool:
    """Send a short-timeout inference heartbeat to FastAPI without blocking."""
    endpoint = f"{backend_url.rstrip('/')}/api/inference/heartbeat"
    payload = json.dumps(
        {
            "active": active,
            "fps": round(float(fps), 2),
            "mode": "cpu-prototype",
            "publishing": publishing,
            "annotated_stream": annotated_stream,
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=1.0) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def run_pipeline() -> int:
    args = parse_args()

    line_x1 = int(os.getenv("LINE_X1", "0"))
    line_y1 = int(os.getenv("LINE_Y1", "260"))
    line_x2 = int(os.getenv("LINE_X2", "768"))
    line_y2 = int(os.getenv("LINE_Y2", "260"))
    line_name = os.getenv("CROSSING_LINE", "lane_main").strip() or "lane_main"
    publish_enabled = _env_bool("PUBLISH_ANNOTATED_RTSP", True) and not args.no_publish
    target_fps = float(os.getenv("ANNOTATED_TARGET_FPS", "12.0"))

    model_path = _resolve_model_path(args.model)
    logger.info("Initializing CPU vehicle detector from %s", model_path)
    detector = VehicleDetector(model_path=model_path, conf_threshold=args.conf)
    tracker = SortTracker(max_age=8, min_hits=2, iou_threshold=0.30)
    counter = LineCrossingCounter(
        x1=line_x1,
        y1=line_y1,
        x2=line_x2,
        y2=line_y2,
        line_name=line_name,
    )

    writer: Optional[PostgresEventWriter] = None
    if not args.no_db:
        try:
            writer = PostgresEventWriter()
            writer.connect()
        except DatabaseConfigError as exc:
            logger.error("Database configuration error: %s", exc)
            return 1
        except Exception as exc:
            logger.error("Unable to connect to PostgreSQL: %s", exc)
            return 1

    stop_requested = False

    def _handle_signal(signum: int, _frame: object) -> None:
        nonlocal stop_requested
        logger.info("Received signal %s; shutting down gracefully...", signum)
        stop_requested = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    reader = RTSPReader(source=args.source).start()
    publisher: Optional[FFmpegRTSPPublisher] = None
    if publish_enabled and args.annotated_url:
        publisher = FFmpegRTSPPublisher(
            rtsp_url=args.annotated_url,
            target_fps=target_fps,
        ).start()

    preview_path = Path(args.save_preview) if args.save_preview else None
    show_window = args.show
    annotated_stream_name = args.annotated_url.rstrip("/").split("/")[-1] or "traffic_annotated"

    last_seq = 0
    processed_frames = 0
    total_crossings = 0
    fps = 0.0
    fps_window_start = time.monotonic()
    fps_window_frames = 0
    last_heartbeat_sent = 0.0
    heartbeat_sent_once = False
    colors_by_id: dict[int, str] = {}

    try:
        while not stop_requested:
            ok, seq, frame = reader.read_latest(last_seq=last_seq, timeout=1.0)
            if not ok or frame is None:
                continue

            last_seq = seq
            processed_frames += 1
            fps_window_frames += 1

            detections = detector.detect(frame)
            tracked = tracker.update(detections)

            for vehicle in tracked:
                if (
                    vehicle.track_id not in colors_by_id
                    or colors_by_id[vehicle.track_id] == "unknown"
                ):
                    colors_by_id[vehicle.track_id] = classify_vehicle_color(
                        frame, vehicle.bbox
                    )

            crossings = counter.update(tracked)
            for event in crossings:
                vehicle_color = classify_vehicle_color(frame, event.bbox)
                colors_by_id[event.vehicle_id] = vehicle_color
                total_crossings += 1

                logger.info(
                    "Crossing detected: id=%d type=%s color=%s dir=%s conf=%.2f line=%s",
                    event.vehicle_id,
                    event.vehicle_type,
                    vehicle_color,
                    event.direction,
                    event.confidence,
                    event.crossing_line,
                )

                if writer is not None:
                    try:
                        row_id = writer.write_crossing_event(
                            vehicle_id=event.vehicle_id,
                            vehicle_type=event.vehicle_type,
                            vehicle_color=vehicle_color,
                            direction=event.direction,
                            confidence=event.confidence,
                            crossing_line=event.crossing_line,
                        )
                        logger.info("Persisted vehicle_events row id=%s", row_id)
                    except Exception as exc:
                        logger.error("Failed to insert crossing event: %s", exc)

            now = time.monotonic()
            elapsed = now - fps_window_start
            if elapsed >= 2.0:
                fps = fps_window_frames / elapsed
                fps_window_start = now
                fps_window_frames = 0
                logger.info(
                    "Pipeline status | FPS: %.1f | Active tracks: %d | Crossings: %d | Publishing: %s",
                    fps,
                    len(tracked),
                    total_crossings,
                    bool(publisher and publisher.is_publishing),
                )

            if publisher is not None or show_window or preview_path is not None:
                annotated = annotate_frame(
                    frame, tracked, colors_by_id, counter, fps, total_crossings
                )
                if publisher is not None:
                    publisher.push_frame(annotated)
                if preview_path is not None:
                    _write_preview_atomic(preview_path, annotated)
                if show_window:
                    try:
                        cv2.imshow("Real-Time Vehicle Analytics (CPU Prototype)", annotated)
                        if (cv2.waitKey(1) & 0xFF) == ord("q"):
                            stop_requested = True
                    except cv2.error as exc:
                        logger.warning(
                            "OpenCV GUI window unavailable (%s). Running headless; "
                            "use --save-preview or React HLS dashboard to inspect frames.",
                            exc,
                        )
                        show_window = False

            if not args.no_heartbeat and (now - last_heartbeat_sent) >= 2.0:
                publishing_active = bool(publisher and publisher.is_publishing)
                if _send_heartbeat(
                    backend_url=args.backend_url,
                    active=True,
                    fps=fps,
                    publishing=publishing_active,
                    annotated_stream=annotated_stream_name,
                ):
                    heartbeat_sent_once = True
                last_heartbeat_sent = now

            if args.max_frames > 0 and processed_frames >= args.max_frames:
                logger.info("Reached max-frames limit (%d).", args.max_frames)
                break
    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    finally:
        if not args.no_heartbeat and heartbeat_sent_once:
            _send_heartbeat(
                backend_url=args.backend_url,
                active=False,
                fps=0.0,
                publishing=False,
                annotated_stream=annotated_stream_name,
            )
        if publisher is not None:
            publisher.stop()
        reader.stop()
        if writer is not None:
            writer.close()
        try:
            cv2.destroyAllWindows()
        except cv2.error:
            pass
        logger.info("CPU prototype pipeline stopped cleanly.")

    return 0


if __name__ == "__main__":
    sys.exit(run_pipeline())
