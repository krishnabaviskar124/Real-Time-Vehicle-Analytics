import pathlib
import unittest
from unittest.mock import patch

from src.line_crossing import LineCrossingCounter, segments_intersect

try:
    import numpy as np
    from src.color_classifier import classify_vehicle_color
    from src.detector import Detection, VehicleDetector, decode_yolov8_output, letterbox_image
    from src.event_writer import PostgresEventWriter
    from src.main import annotate_frame
    from src.rtsp_publisher import FFmpegRTSPPublisher
    from src.rtsp_reader import RTSPReader
    from src.tracker import SortTracker

    HAS_CV_STACK = True
except ImportError:
    HAS_CV_STACK = False


class LineCrossingTests(unittest.TestCase):
    class _Vehicle:
        def __init__(self, track_id, bbox, class_name="car", confidence=0.9):
            self.track_id = track_id
            self.bbox = bbox
            self.class_name = class_name
            self.confidence = confidence

    def test_segments_intersect_basic(self):
        self.assertTrue(segments_intersect((10, 200), (10, 300), (0, 260), (768, 260)))
        self.assertFalse(segments_intersect((10, 200), (10, 240), (0, 260), (768, 260)))
        # Crossing x outside finite segment [100, 300]
        self.assertFalse(segments_intersect((50, 200), (50, 300), (100, 260), (300, 260)))

    def test_inbound_outbound_and_no_duplicates(self):
        counter = LineCrossingCounter(0, 260, 768, 260, line_name="lane_main")

        # Frame 1: two vehicles on opposite sides
        v1_f1 = self._Vehicle(1, (100, 200, 160, 250))  # bottom y = 250 (above line)
        v2_f1 = self._Vehicle(2, (300, 230, 360, 280))  # bottom y = 280 (below line)
        self.assertEqual(counter.update([v1_f1, v2_f1]), [])

        # Frame 2: v1 moves down across y=260 (inbound), v2 moves up across y=260 (outbound)
        v1_f2 = self._Vehicle(1, (100, 220, 160, 270))
        v2_f2 = self._Vehicle(2, (300, 200, 360, 250))
        events = counter.update([v1_f2, v2_f2])
        self.assertEqual(len(events), 2)
        by_id = {e.vehicle_id: e for e in events}
        self.assertEqual(by_id[1].direction, "inbound")
        self.assertEqual(by_id[2].direction, "outbound")
        self.assertEqual(by_id[1].crossing_line, "lane_main")

        # Frame 3: v1 bounces back across line -> must not emit duplicate crossing
        v1_f3 = self._Vehicle(1, (100, 200, 160, 250))
        self.assertEqual(counter.update([v1_f3]), [])


@unittest.skipUnless(HAS_CV_STACK, "Requires numpy, opencv, and scipy from prototype-cpu/.venv")
class DetectorAndTrackerTests(unittest.TestCase):
    def test_decode_filters_non_vehicles_and_applies_class_aware_nms(self):
        # Simulate 768x432 letterboxed to 320x320:
        # scale = 320 / 768 = 0.416667, pad_left = 0, pad_top = (320 - 180) // 2 = 70
        dummy_frame = np.zeros((432, 768, 3), dtype=np.uint8)
        padded, scale, pad_left, pad_top = letterbox_image(dummy_frame, (320, 320))
        self.assertEqual(padded.shape, (320, 320, 3))

        output = np.zeros((1, 84, 2100), dtype=np.float32)

        # Anchor 0: car (class 2) at center (160, 160), size (80, 40), conf 0.90
        output[0, :4, 0] = [160.0, 160.0, 80.0, 40.0]
        output[0, 4 + 2, 0] = 0.90

        # Anchor 1: overlapping duplicate car (class 2), lower conf 0.70 -> suppressed by NMS
        output[0, :4, 1] = [162.0, 161.0, 78.0, 40.0]
        output[0, 4 + 2, 1] = 0.70

        # Anchor 2: overlapping truck (class 7) at same spot, conf 0.80 -> kept (class-aware NMS)
        output[0, :4, 2] = [160.0, 160.0, 80.0, 40.0]
        output[0, 4 + 7, 2] = 0.80

        # Anchor 3: person (class 0), high conf 0.95 -> filtered out
        output[0, :4, 3] = [50.0, 120.0, 30.0, 60.0]
        output[0, 4 + 0, 3] = 0.95

        # Anchor 4: low-confidence bus (class 5), conf 0.25 -> filtered out
        output[0, :4, 4] = [220.0, 150.0, 60.0, 40.0]
        output[0, 4 + 5, 4] = 0.25

        detections = decode_yolov8_output(
            output,
            orig_shape=(432, 768),
            scale=scale,
            pad_left=pad_left,
            pad_top=pad_top,
            conf_threshold=0.40,
            iou_threshold=0.45,
        )

        self.assertEqual(len(detections), 2)
        self.assertEqual({d.class_name for d in detections}, {"car", "truck"})
        # Center x=160 in 320px maps to 384 in 768px -> box width 80/0.416667 = 192 -> [288, 480]
        car_det = next(d for d in detections if d.class_name == "car")
        self.assertAlmostEqual(car_det.bbox[0], 288.0, delta=2.0)
        self.assertAlmostEqual(car_det.bbox[2], 480.0, delta=2.0)

    def test_sort_tracker_id_stability_gap_and_expiry(self):
        tracker = SortTracker(max_age=2, min_hits=2, iou_threshold=0.3)

        det_f1 = [Detection(bbox=(100.0, 100.0, 180.0, 160.0), class_id=2, class_name="car", confidence=0.85)]
        det_f2 = [Detection(bbox=(106.0, 102.0, 186.0, 162.0), class_id=2, class_name="car", confidence=0.88)]
        det_f4 = [Detection(bbox=(118.0, 106.0, 198.0, 166.0), class_id=2, class_name="car", confidence=0.90)]

        t1 = tracker.update(det_f1)
        t2 = tracker.update(det_f2)
        self.assertEqual(len(t1), 1)
        self.assertEqual(len(t2), 1)
        self.assertEqual(t1[0].track_id, t2[0].track_id)

        # Frame 3: missed detection (1-frame gap)
        t3 = tracker.update([])
        self.assertEqual(len(t3), 1)
        self.assertEqual(t3[0].track_id, t1[0].track_id)

        # Frame 4: re-detected -> preserves same track_id
        t4 = tracker.update(det_f4)
        self.assertEqual(len(t4), 1)
        self.assertEqual(t4[0].track_id, t1[0].track_id)

        # Frames 5..7: absent beyond max_age=2 -> expires; new detection needs min_hits=2 to confirm
        tracker.update([])
        tracker.update([])
        tracker.update([])
        self.assertEqual(tracker.update(det_f4), [])
        t_new = tracker.update(det_f4)
        self.assertEqual(len(t_new), 1)
        self.assertNotEqual(t_new[0].track_id, t1[0].track_id)

    def test_onnx_model_session_and_module_imports(self):
        model_path = pathlib.Path(__file__).resolve().parent.parent / "models" / "yolov8n.onnx"
        if not model_path.is_file():
            self.skipTest("yolov8n.onnx not present")

        detector = VehicleDetector(model_path=model_path, conf_threshold=0.40)
        blank = np.zeros((432, 768, 3), dtype=np.uint8)
        detections = detector.detect(blank)
        self.assertEqual(detections, [])
        self.assertIsNotNone(RTSPReader)
        self.assertIsNotNone(PostgresEventWriter)
        self.assertIsNotNone(annotate_frame)

    def test_color_classifier_labels_and_tiny_crop_guard(self):
        red_frame = np.zeros((200, 200, 3), dtype=np.uint8)
        red_frame[:, :] = (0, 0, 220)  # BGR red
        self.assertEqual(classify_vehicle_color(red_frame, (20, 20, 120, 120)), "red")

        white_frame = np.full((200, 200, 3), 240, dtype=np.uint8)
        self.assertEqual(classify_vehicle_color(white_frame, (20, 20, 120, 120)), "white")

        black_frame = np.full((200, 200, 3), 20, dtype=np.uint8)
        self.assertEqual(classify_vehicle_color(black_frame, (20, 20, 120, 120)), "black")

        # Very small crop must return unknown
        self.assertEqual(classify_vehicle_color(red_frame, (10, 10, 16, 16)), "unknown")

    def test_rtsp_publisher_handles_missing_ffmpeg_and_clean_stop(self):
        with patch("src.rtsp_publisher.shutil.which", return_value=None):
            pub = FFmpegRTSPPublisher("rtsp://127.0.0.1:8554/traffic_annotated")
            self.assertFalse(pub.available)
            pub.start()
            pub.push_frame(np.zeros((432, 768, 3), dtype=np.uint8))
            pub.stop()
            self.assertFalse(pub.is_publishing)


if __name__ == "__main__":
    unittest.main()
