import logging
import shutil
import subprocess
import threading
import time
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


class FFmpegRTSPPublisher:
    """Non-blocking latest-frame FFmpeg pipe publisher for annotated RTSP output."""

    def __init__(
        self,
        rtsp_url: str,
        target_fps: float = 12.0,
        reconnect_delay: float = 2.0,
    ) -> None:
        self.rtsp_url = rtsp_url
        self.target_fps = max(1.0, float(target_fps))
        self.reconnect_delay = max(0.5, float(reconnect_delay))

        self._ffmpeg_bin = shutil.which("ffmpeg")
        self._lock = threading.Lock()
        self._frame_ready = threading.Condition(self._lock)
        self._stop_event = threading.Event()

        self._latest_frame: Optional[np.ndarray] = None
        self._frame_seq: int = 0
        self._thread: Optional[threading.Thread] = None
        self._proc: Optional[subprocess.Popen] = None
        self._is_publishing: bool = False

    @property
    def available(self) -> bool:
        return self._ffmpeg_bin is not None

    @property
    def is_publishing(self) -> bool:
        return self._is_publishing

    def start(self) -> "FFmpegRTSPPublisher":
        """Start the background publisher thread if FFmpeg is installed."""
        if not self.available:
            logger.warning(
                "FFmpeg was not found in PATH; annotated RTSP publishing to '%s' is disabled.",
                self.rtsp_url,
            )
            return self

        if self._thread is not None and self._thread.is_alive():
            return self

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._publish_loop,
            name="rtsp-publisher",
            daemon=True,
        )
        self._thread.start()
        return self

    def push_frame(self, frame: np.ndarray) -> None:
        """Store only the newest annotated frame without blocking inference."""
        if not self.available or self._stop_event.is_set() or frame is None:
            return

        with self._frame_ready:
            self._latest_frame = frame.copy()
            self._frame_seq += 1
            self._frame_ready.notify_all()

    def stop(self, timeout: float = 3.0) -> None:
        """Stop the publisher thread and clean up any active FFmpeg subprocess."""
        self._stop_event.set()
        with self._frame_ready:
            self._frame_ready.notify_all()

        self._terminate_process()

        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None
        self._is_publishing = False

    def _spawn_ffmpeg(self, width: int, height: int) -> Optional[subprocess.Popen]:
        assert self._ffmpeg_bin is not None
        gop_size = max(6, int(round(self.target_fps)))
        cmd = [
            self._ffmpeg_bin,
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{width}x{height}",
            "-r",
            f"{self.target_fps:.2f}",
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-tune",
            "zerolatency",
            "-pix_fmt",
            "yuv420p",
            "-g",
            str(gop_size),
            "-f",
            "rtsp",
            "-rtsp_transport",
            "tcp",
            self.rtsp_url,
        ]
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info(
                "Started FFmpeg annotated RTSP publisher (%dx%d @ %.1f FPS) -> %s",
                width,
                height,
                self.target_fps,
                self.rtsp_url,
            )
            return proc
        except OSError as exc:
            logger.error("Failed to launch FFmpeg publisher: %s", exc)
            return None

    def _terminate_process(self) -> None:
        proc = self._proc
        self._proc = None
        self._is_publishing = False
        if proc is None:
            return

        try:
            if proc.stdin is not None and not proc.stdin.closed:
                proc.stdin.close()
        except OSError:
            pass

        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
            except OSError:
                pass

    def _publish_loop(self) -> None:
        frame_interval = 1.0 / self.target_fps
        last_sent_seq = 0
        current_dims: Optional[tuple[int, int]] = None

        while not self._stop_event.is_set():
            with self._frame_ready:
                while self._latest_frame is None and not self._stop_event.is_set():
                    self._frame_ready.wait(timeout=0.5)

                if self._stop_event.is_set():
                    break

                # Wait briefly for a newer frame, or repeat latest frame to keep HLS alive
                if self._frame_seq == last_sent_seq:
                    self._frame_ready.wait(timeout=frame_interval)

                if self._stop_event.is_set() or self._latest_frame is None:
                    break

                frame = self._latest_frame
                seq = self._frame_seq

            height, width = frame.shape[:2]
            if self._proc is None or self._proc.poll() is not None or current_dims != (width, height):
                self._terminate_process()
                self._proc = self._spawn_ffmpeg(width, height)
                current_dims = (width, height)
                if self._proc is None:
                    self._stop_event.wait(self.reconnect_delay)
                    continue

            assert self._proc is not None
            stdin = self._proc.stdin
            if stdin is None:
                self._terminate_process()
                self._stop_event.wait(self.reconnect_delay)
                continue

            try:
                stdin.write(np.ascontiguousarray(frame).tobytes())
                stdin.flush()
                last_sent_seq = seq
                self._is_publishing = True
            except (BrokenPipeError, OSError, ValueError) as exc:
                logger.warning(
                    "Annotated RTSP FFmpeg pipe interrupted (%s). Reconnecting in %.1fs...",
                    exc,
                    self.reconnect_delay,
                )
                self._terminate_process()
                self._stop_event.wait(self.reconnect_delay)

        self._terminate_process()
