import logging
import os
import threading
import time
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class RTSPReader:
    """Threaded OpenCV video reader that keeps only the latest decoded frame."""

    def __init__(
        self,
        source: str,
        reconnect_delay: float = 2.0,
        use_tcp: bool = True,
    ) -> None:
        self.source = source
        self.reconnect_delay = reconnect_delay
        self.use_tcp = use_tcp
        self._is_rtsp = source.lower().startswith(("rtsp://", "rtsps://"))

        self._lock = threading.Lock()
        self._frame_ready = threading.Condition(self._lock)
        self._stop_event = threading.Event()

        self._latest_frame: Optional[np.ndarray] = None
        self._frame_seq: int = 0
        self._thread: Optional[threading.Thread] = None

    def start(self) -> "RTSPReader":
        """Start the background capture thread."""
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._capture_loop,
            name="rtsp-reader",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self, timeout: float = 3.0) -> None:
        """Signal the capture thread to stop and wait for clean exit."""
        self._stop_event.set()
        with self._frame_ready:
            self._frame_ready.notify_all()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None

    def read_latest(
        self,
        last_seq: int = 0,
        timeout: float = 1.0,
    ) -> tuple[bool, int, Optional[np.ndarray]]:
        """Wait briefly for a newer frame than last_seq and return a copy."""
        deadline = time.monotonic() + timeout
        with self._frame_ready:
            while (
                self._frame_seq <= last_seq
                and not self._stop_event.is_set()
            ):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False, self._frame_seq, None
                self._frame_ready.wait(timeout=remaining)

            if self._latest_frame is None:
                return False, self._frame_seq, None

            return True, self._frame_seq, self._latest_frame.copy()

    def _open_capture(self) -> cv2.VideoCapture:
        if self._is_rtsp and self.use_tcp:
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
            cap = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG)
        else:
            cap = cv2.VideoCapture(self.source)

        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _capture_loop(self) -> None:
        while not self._stop_event.is_set():
            cap = self._open_capture()
            if not cap.isOpened():
                logger.warning(
                    "Unable to open stream '%s'. Retrying in %.1fs...",
                    self.source,
                    self.reconnect_delay,
                )
                cap.release()
                self._stop_event.wait(self.reconnect_delay)
                continue

            logger.info("Connected to video source: %s", self.source)
            try:
                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        logger.warning(
                            "Stream read failed for '%s'. Reconnecting in %.1fs...",
                            self.source,
                            self.reconnect_delay,
                        )
                        break

                    with self._frame_ready:
                        self._latest_frame = frame
                        self._frame_seq += 1
                        self._frame_ready.notify_all()
            finally:
                cap.release()

            if not self._stop_event.is_set():
                self._stop_event.wait(self.reconnect_delay)
