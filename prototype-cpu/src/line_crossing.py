from dataclasses import dataclass


@dataclass(frozen=True)
class CrossingEvent:
    vehicle_id: int
    vehicle_type: str
    direction: str
    confidence: float
    crossing_line: str
    bbox: tuple[float, float, float, float]


def _cross_product(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    cx: float,
    cy: float,
) -> float:
    """2D cross product of vectors AB and AC."""
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _on_segment(
    px: float,
    py: float,
    qx: float,
    qy: float,
    rx: float,
    ry: float,
) -> bool:
    """Return True if point Q lies on axis-aligned bounding box of segment PR."""
    return (
        min(px, rx) - 1e-6 <= qx <= max(px, rx) + 1e-6
        and min(py, ry) - 1e-6 <= qy <= max(py, ry) + 1e-6
    )


def segments_intersect(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> bool:
    """Return True if finite segment A1-A2 intersects finite segment B1-B2."""
    d1 = _cross_product(b1[0], b1[1], b2[0], b2[1], a1[0], a1[1])
    d2 = _cross_product(b1[0], b1[1], b2[0], b2[1], a2[0], a2[1])
    d3 = _cross_product(a1[0], a1[1], a2[0], a2[1], b1[0], b1[1])
    d4 = _cross_product(a1[0], a1[1], a2[0], a2[1], b2[0], b2[1])

    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    ):
        return True

    if abs(d1) <= 1e-6 and _on_segment(b1[0], b1[1], a1[0], a1[1], b2[0], b2[1]):
        return True
    if abs(d2) <= 1e-6 and _on_segment(b1[0], b1[1], a2[0], a2[1], b2[0], b2[1]):
        return True
    if abs(d3) <= 1e-6 and _on_segment(a1[0], a1[1], b1[0], b1[1], a2[0], a2[1]):
        return True
    if abs(d4) <= 1e-6 and _on_segment(a1[0], a1[1], b2[0], b2[1], a2[0], a2[1]):
        return True

    return False


class LineCrossingCounter:
    """Detects single-shot virtual tripwire crossings and travel direction per track."""

    def __init__(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        line_name: str = "lane_main",
    ) -> None:
        if x1 == x2 and y1 == y2:
            raise ValueError("Line endpoints must not be identical.")
        self.p1 = (float(x1), float(y1))
        self.p2 = (float(x2), float(y2))
        self.line_name = line_name

        self._previous_points: dict[int, tuple[float, float]] = {}
        self._crossed_ids: set[int] = set()

    @staticmethod
    def _anchor_point(bbox: tuple[float, float, float, float]) -> tuple[float, float]:
        # Bottom-center tracks road-plane contact cleanly across perspective
        cx = (float(bbox[0]) + float(bbox[2])) / 2.0
        cy = float(bbox[3])
        return (cx, cy)

    def update(self, tracked_vehicles: list) -> list[CrossingEvent]:
        """Check active tracked vehicles for line crossings since the previous frame."""
        events: list[CrossingEvent] = []
        active_ids: set[int] = set()

        for vehicle in tracked_vehicles:
            track_id = int(vehicle.track_id)
            active_ids.add(track_id)
            curr_pt = self._anchor_point(vehicle.bbox)
            prev_pt = self._previous_points.get(track_id)
            self._previous_points[track_id] = curr_pt

            if prev_pt is None or track_id in self._crossed_ids:
                continue

            if not segments_intersect(prev_pt, curr_pt, self.p1, self.p2):
                continue

            prev_side = _cross_product(
                self.p1[0], self.p1[1], self.p2[0], self.p2[1], prev_pt[0], prev_pt[1]
            )
            curr_side = _cross_product(
                self.p1[0], self.p1[1], self.p2[0], self.p2[1], curr_pt[0], curr_pt[1]
            )

            # Ignore grazing touches that start and end on the exact same side
            if prev_side == curr_side:
                continue

            direction = "inbound" if curr_side > prev_side else "outbound"
            self._crossed_ids.add(track_id)
            events.append(
                CrossingEvent(
                    vehicle_id=track_id,
                    vehicle_type=vehicle.class_name,
                    direction=direction,
                    confidence=float(vehicle.confidence),
                    crossing_line=self.line_name,
                    bbox=vehicle.bbox,
                )
            )

        # Keep previous positions clean for tracks that have left the scene
        stale_ids = [tid for tid in self._previous_points if tid not in active_ids]
        for tid in stale_ids:
            del self._previous_points[tid]

        return events
