from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

# COCO class IDs for vehicles matching the verified yolov8n.onnx test
VEHICLE_CLASSES: dict[int, str] = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}


@dataclass(frozen=True)
class Detection:
    bbox: tuple[float, float, float, float]
    class_id: int
    class_name: str
    confidence: float


def letterbox_image(
    image: np.ndarray,
    target_size: tuple[int, int] = (320, 320),
    pad_color: tuple[int, int, int] = (114, 114, 114),
) -> tuple[np.ndarray, float, int, int]:
    """Resize image with aspect-ratio preservation and padding to target_size (w, h)."""
    orig_h, orig_w = image.shape[:2]
    target_w, target_h = target_size

    scale = min(target_w / orig_w, target_h / orig_h)
    new_w = int(round(orig_w * scale))
    new_h = int(round(orig_h * scale))

    resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

    pad_w = target_w - new_w
    pad_h = target_h - new_h
    pad_left = pad_w // 2
    pad_right = pad_w - pad_left
    pad_top = pad_h // 2
    pad_bottom = pad_h - pad_top

    padded = cv2.copyMakeBorder(
        resized,
        pad_top,
        pad_bottom,
        pad_left,
        pad_right,
        borderType=cv2.BORDER_CONSTANT,
        value=pad_color,
    )
    return padded, scale, pad_left, pad_top


def compute_iou_batch(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """Compute IoU between one [x1, y1, x2, y2] box and an array of boxes."""
    x1 = np.maximum(box[0], boxes[:, 0])
    y1 = np.maximum(box[1], boxes[:, 1])
    x2 = np.minimum(box[2], boxes[:, 2])
    y2 = np.minimum(box[3], boxes[:, 3])

    inter_w = np.maximum(0.0, x2 - x1)
    inter_h = np.maximum(0.0, y2 - y1)
    inter_area = inter_w * inter_h

    area_box = max(0.0, (box[2] - box[0]) * (box[3] - box[1]))
    area_boxes = np.maximum(0.0, (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]))
    union = area_box + area_boxes - inter_area

    return np.where(union > 0.0, inter_area / union, 0.0)


def class_aware_nms(
    boxes: np.ndarray,
    scores: np.ndarray,
    class_ids: np.ndarray,
    iou_threshold: float = 0.45,
) -> list[int]:
    """Perform Non-Maximum Suppression independently per class ID."""
    if len(boxes) == 0:
        return []

    kept_indices: list[int] = []
    for cls_id in np.unique(class_ids):
        cls_mask = np.where(class_ids == cls_id)[0]
        order = cls_mask[np.argsort(-scores[cls_mask])]

        while len(order) > 0:
            best_idx = int(order[0])
            kept_indices.append(best_idx)
            if len(order) == 1:
                break

            rest = order[1:]
            ious = compute_iou_batch(boxes[best_idx], boxes[rest])
            order = rest[ious <= iou_threshold]

    kept_indices.sort(key=lambda idx: float(scores[idx]), reverse=True)
    return kept_indices


def decode_yolov8_output(
    output: np.ndarray,
    orig_shape: tuple[int, int],
    scale: float,
    pad_left: int,
    pad_top: int,
    conf_threshold: float = 0.40,
    iou_threshold: float = 0.45,
) -> list[Detection]:
    """Decode YOLOv8 ONNX output [1, 84, N] into vehicle Detections in original frame coords."""
    if output.ndim != 3 or output.shape[0] != 1:
        raise ValueError(f"Expected output shape (1, 84, N), got {output.shape}")

    # Transpose [1, 84, 2100] -> [2100, 84]
    predictions = output[0].T if output.shape[1] == 84 else output[0]
    if predictions.shape[1] < 5:
        raise ValueError(f"Unexpected prediction width: {predictions.shape}")

    boxes_cxcywh = predictions[:, :4]
    class_scores = predictions[:, 4:]

    best_class_ids = np.argmax(class_scores, axis=1)
    best_scores = class_scores[np.arange(len(predictions)), best_class_ids]

    vehicle_mask = np.isin(best_class_ids, list(VEHICLE_CLASSES.keys()))
    keep_mask = (best_scores >= conf_threshold) & vehicle_mask
    if not np.any(keep_mask):
        return []

    filtered_boxes = boxes_cxcywh[keep_mask]
    filtered_scores = best_scores[keep_mask]
    filtered_classes = best_class_ids[keep_mask]

    cx = filtered_boxes[:, 0]
    cy = filtered_boxes[:, 1]
    w = filtered_boxes[:, 2]
    h = filtered_boxes[:, 3]

    x1 = (cx - w / 2.0 - pad_left) / scale
    y1 = (cy - h / 2.0 - pad_top) / scale
    x2 = (cx + w / 2.0 - pad_left) / scale
    y2 = (cy + h / 2.0 - pad_top) / scale

    orig_h, orig_w = orig_shape
    x1 = np.clip(x1, 0.0, float(orig_w))
    y1 = np.clip(y1, 0.0, float(orig_h))
    x2 = np.clip(x2, 0.0, float(orig_w))
    y2 = np.clip(y2, 0.0, float(orig_h))

    valid_size = (x2 > x1 + 1.0) & (y2 > y1 + 1.0)
    if not np.any(valid_size):
        return []

    xyxy = np.stack([x1[valid_size], y1[valid_size], x2[valid_size], y2[valid_size]], axis=1)
    scores = filtered_scores[valid_size]
    class_ids = filtered_classes[valid_size]

    kept = class_aware_nms(xyxy, scores, class_ids, iou_threshold=iou_threshold)

    detections: list[Detection] = []
    for idx in kept:
        cls_id = int(class_ids[idx])
        detections.append(
            Detection(
                bbox=(
                    float(xyxy[idx, 0]),
                    float(xyxy[idx, 1]),
                    float(xyxy[idx, 2]),
                    float(xyxy[idx, 3]),
                ),
                class_id=cls_id,
                class_name=VEHICLE_CLASSES[cls_id],
                confidence=float(scores[idx]),
            )
        )
    return detections


class VehicleDetector:
    """CPU-only ONNX Runtime YOLOv8 vehicle detector."""

    def __init__(
        self,
        model_path: str | Path,
        conf_threshold: float = 0.40,
        iou_threshold: float = 0.45,
        input_size: tuple[int, int] = (320, 320),
        intra_op_threads: int = 4,
    ) -> None:
        resolved = Path(model_path)
        if not resolved.is_file():
            raise FileNotFoundError(f"ONNX model file not found: {resolved}")

        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.input_size = input_size

        sess_options = ort.SessionOptions()
        sess_options.intra_op_num_threads = intra_op_threads
        sess_options.inter_op_num_threads = 1

        self.session = ort.InferenceSession(
            str(resolved),
            sess_options=sess_options,
            providers=["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run CPU ONNX inference on a BGR frame and return filtered vehicle detections."""
        orig_h, orig_w = frame.shape[:2]
        padded, scale, pad_left, pad_top = letterbox_image(frame, self.input_size)

        rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
        blob = (rgb.astype(np.float32) / 255.0).transpose(2, 0, 1)
        blob = np.ascontiguousarray(np.expand_dims(blob, axis=0))

        outputs = self.session.run([self.output_name], {self.input_name: blob})
        return decode_yolov8_output(
            outputs[0],
            orig_shape=(orig_h, orig_w),
            scale=scale,
            pad_left=pad_left,
            pad_top=pad_top,
            conf_threshold=self.conf_threshold,
            iou_threshold=self.iou_threshold,
        )
