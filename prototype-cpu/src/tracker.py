from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from .detector import Detection


@dataclass(frozen=True)
class TrackedVehicle:
    track_id: int
    bbox: tuple[float, float, float, float]
    class_name: str
    confidence: float
    hits: int
    time_since_update: int


def bbox_iou(box_a: np.ndarray | tuple[float, ...], box_b: np.ndarray | tuple[float, ...]) -> float:
    """Compute Intersection-over-Union between two [x1, y1, x2, y2] boxes."""
    x1 = max(float(box_a[0]), float(box_b[0]))
    y1 = max(float(box_a[1]), float(box_b[1]))
    x2 = min(float(box_a[2]), float(box_b[2]))
    y2 = min(float(box_a[3]), float(box_b[3]))

    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter_area = inter_w * inter_h

    area_a = max(0.0, (float(box_a[2]) - float(box_a[0])) * (float(box_a[3]) - float(box_a[1])))
    area_b = max(0.0, (float(box_b[2]) - float(box_b[0])) * (float(box_b[3]) - float(box_b[1])))
    union = area_a + area_b - inter_area
    return inter_area / union if union > 0.0 else 0.0


def _bbox_to_z(bbox: np.ndarray) -> np.ndarray:
    """Convert [x1, y1, x2, y2] to [cx, cy, scale_area, aspect_ratio]."""
    w = max(1.0, float(bbox[2] - bbox[0]))
    h = max(1.0, float(bbox[3] - bbox[1]))
    cx = float(bbox[0]) + w / 2.0
    cy = float(bbox[1]) + h / 2.0
    s = w * h
    r = w / h
    return np.array([[cx], [cy], [s], [r]], dtype=np.float64)


def _x_to_bbox(x: np.ndarray) -> np.ndarray:
    """Convert Kalman state [cx, cy, s, r, ...] back to [x1, y1, x2, y2]."""
    s = max(1.0, float(x[2, 0]))
    r = max(0.1, float(x[3, 0]))
    w = np.sqrt(s * r)
    h = s / w
    cx = float(x[0, 0])
    cy = float(x[1, 0])
    return np.array([cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0], dtype=np.float64)


class _KalmanBoxTrack:
    """Constant-velocity 7-state Kalman filter for a single tracked bounding box."""

    def __init__(self, track_id: int, det: Detection) -> None:
        self.track_id = track_id
        self.class_name = det.class_name
        self.confidence = det.confidence

        # State: [cx, cy, s, r, vx, vy, vs]
        self.x = np.zeros((7, 1), dtype=np.float64)
        self.x[:4] = _bbox_to_z(np.asarray(det.bbox, dtype=np.float64))

        self.F = np.eye(7, dtype=np.float64)
        self.F[0, 4] = 1.0
        self.F[1, 5] = 1.0
        self.F[2, 6] = 1.0

        self.H = np.zeros((4, 7), dtype=np.float64)
        self.H[:4, :4] = np.eye(4, dtype=np.float64)

        self.P = np.eye(7, dtype=np.float64) * 10.0
        self.P[4:, 4:] *= 100.0

        self.Q = np.eye(7, dtype=np.float64)
        self.Q[4:, 4:] *= 0.05
        self.Q[2, 2] *= 0.1
        self.Q[6, 6] *= 0.01

        self.R = np.eye(4, dtype=np.float64)
        self.R[2:, 2:] *= 10.0

        self.hits = 1
        self.hit_streak = 1
        self.age = 0
        self.time_since_update = 0

    def predict(self) -> np.ndarray:
        """Advance state by one frame and return predicted [x1, y1, x2, y2]."""
        if (self.x[6, 0] + self.x[2, 0]) <= 0.0:
            self.x[6, 0] = 0.0

        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        self.age += 1
        if self.time_since_update > 0:
            self.hit_streak = 0
        self.time_since_update += 1
        return _x_to_bbox(self.x)

    def update(self, det: Detection) -> None:
        """Update Kalman state with a matched detection."""
        self.time_since_update = 0
        self.hits += 1
        self.hit_streak += 1
        self.class_name = det.class_name
        self.confidence = det.confidence

        z = _bbox_to_z(np.asarray(det.bbox, dtype=np.float64))
        y = z - (self.H @ self.x)
        s = self.H @ self.P @ self.H.T + self.R
        k = self.P @ self.H.T @ np.linalg.inv(s)

        self.x = self.x + (k @ y)
        identity = np.eye(7, dtype=np.float64)
        self.P = (identity - k @ self.H) @ self.P

    def get_bbox(self) -> tuple[float, float, float, float]:
        box = _x_to_bbox(self.x)
        return (float(box[0]), float(box[1]), float(box[2]), float(box[3]))


class SortTracker:
    """Lightweight SORT-style tracker using Kalman prediction and Hungarian IoU matching."""

    def __init__(
        self,
        max_age: int = 8,
        min_hits: int = 2,
        iou_threshold: float = 0.30,
    ) -> None:
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_threshold = iou_threshold
        self._next_id = 1
        self._tracks: list[_KalmanBoxTrack] = []
        self._frame_count = 0

    def update(self, detections: list[Detection]) -> list[TrackedVehicle]:
        """Update tracks for the current frame and return confirmed active vehicles."""
        self._frame_count += 1

        predicted_boxes: list[np.ndarray] = []
        valid_tracks: list[_KalmanBoxTrack] = []
        for track in self._tracks:
            pred = track.predict()
            if not np.any(np.isnan(pred)):
                predicted_boxes.append(pred)
                valid_tracks.append(track)
        self._tracks = valid_tracks

        matched_pairs, unmatched_det_indices = self._associate(detections, predicted_boxes)

        for track_idx, det_idx in matched_pairs:
            self._tracks[track_idx].update(detections[det_idx])

        for det_idx in unmatched_det_indices:
            new_track = _KalmanBoxTrack(self._next_id, detections[det_idx])
            self._next_id += 1
            self._tracks.append(new_track)

        # Drop expired tracks
        self._tracks = [
            t for t in self._tracks if t.time_since_update <= self.max_age
        ]

        active: list[TrackedVehicle] = []
        for track in self._tracks:
            is_confirmed = (
                track.hits >= self.min_hits or self._frame_count <= self.min_hits
            )
            if is_confirmed and track.time_since_update <= 1:
                active.append(
                    TrackedVehicle(
                        track_id=track.track_id,
                        bbox=track.get_bbox(),
                        class_name=track.class_name,
                        confidence=track.confidence,
                        hits=track.hits,
                        time_since_update=track.time_since_update,
                    )
                )
        return active

    def _associate(
        self,
        detections: list[Detection],
        predicted_boxes: list[np.ndarray],
    ) -> tuple[list[tuple[int, int]], list[int]]:
        if not predicted_boxes or not detections:
            return [], list(range(len(detections)))

        iou_matrix = np.zeros((len(predicted_boxes), len(detections)), dtype=np.float64)
        for t_idx, pred_box in enumerate(predicted_boxes):
            for d_idx, det in enumerate(detections):
                iou_matrix[t_idx, d_idx] = bbox_iou(pred_box, det.bbox)

        row_indices, col_indices = linear_sum_assignment(-iou_matrix)

        matched: list[tuple[int, int]] = []
        matched_det_set: set[int] = set()
        for t_idx, d_idx in zip(row_indices, col_indices):
            if iou_matrix[t_idx, d_idx] >= self.iou_threshold:
                matched.append((int(t_idx), int(d_idx)))
                matched_det_set.add(int(d_idx))

        unmatched_dets = [
            idx for idx in range(len(detections)) if idx not in matched_det_set
        ]
        return matched, unmatched_dets
