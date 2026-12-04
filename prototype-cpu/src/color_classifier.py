import cv2
import numpy as np

MIN_CROP_SIDE = 12


def classify_vehicle_color(
    frame: np.ndarray,
    bbox: tuple[float, float, float, float],
) -> str:
    """Classify dominant vehicle color from the central crop using HSV heuristics."""
    if frame is None or frame.size == 0 or frame.ndim != 3:
        return "unknown"

    frame_h, frame_w = frame.shape[:2]
    x1 = max(0, min(frame_w, int(round(bbox[0]))))
    y1 = max(0, min(frame_h, int(round(bbox[1]))))
    x2 = max(0, min(frame_w, int(round(bbox[2]))))
    y2 = max(0, min(frame_h, int(round(bbox[3]))))

    box_w = x2 - x1
    box_h = y2 - y1
    if box_w < MIN_CROP_SIDE or box_h < MIN_CROP_SIDE:
        return "unknown"

    # Focus on central 50% of the bounding box to avoid road/background edges
    margin_x = box_w // 4
    margin_y = box_h // 4
    crop = frame[y1 + margin_y : y2 - margin_y, x1 + margin_x : x2 - margin_x]
    if crop.size == 0 or crop.shape[0] < 4 or crop.shape[1] < 4:
        crop = frame[y1:y2, x1:x2]

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0]
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    total_pixels = float(hue.size)
    if total_pixels <= 0:
        return "unknown"

    # Evaluate chromatic colors first when saturation and brightness are sufficient
    chromatic = (sat >= 50) & (val >= 45)
    chromatic_counts = {
        "red": int(np.sum(chromatic & ((hue <= 10) | (hue >= 165)))),
        "yellow": int(np.sum(chromatic & (hue >= 11) & (hue <= 35))),
        "green": int(np.sum(chromatic & (hue >= 36) & (hue <= 85))),
        "blue": int(np.sum(chromatic & (hue >= 86) & (hue <= 130))),
    }

    best_color, best_color_pixels = max(
        chromatic_counts.items(),
        key=lambda item: item[1],
    )
    if (best_color_pixels / total_pixels) >= 0.15:
        return best_color

    # Fall back to achromatic labels (black / white / gray)
    achromatic_counts = {
        "black": int(np.sum(val < 55)),
        "white": int(np.sum((sat < 45) & (val > 180))),
        "gray": int(np.sum((sat < 50) & (val >= 55) & (val <= 180))),
    }
    dominant_achromatic, dominant_pixels = max(
        achromatic_counts.items(),
        key=lambda item: item[1],
    )
    if dominant_pixels == 0:
        return "unknown"

    return dominant_achromatic
