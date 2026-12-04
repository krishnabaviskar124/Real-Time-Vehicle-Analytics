# CPU-Based Vehicle Analytics Prototype (`prototype-cpu/`)

> **Important Architecture & Scope Notice:**
> `prototype-cpu/` is a **separate CPU-based local development alternative** built to test end-to-end RTSP ingestion, real model inference, tracking, color classification, line crossing, and PostgreSQL event persistence on this laptop (`Intel Core i5-8265U`, `12 GB RAM`, `NVIDIA GeForce MX110`).
> **It is NOT NVIDIA DeepStream.** **NVIDIA DeepStream integration is still NOT IMPLEMENTED and NOT EXECUTED** due to Windows 11 and MX110 (Maxwell CC `5.0`) hardware incompatibility (see [HARDWARE_LIMITATIONS.md](HARDWARE_LIMITATIONS.md)).

---

## 1. Prototype Architecture & Workflow

```text
MediaMTX RTSP (:8554/traffic)
        |
        v
[1] rtsp_reader.py       Threaded OpenCV FFmpeg TCP capture (latest-frame slot)
        |
        v
[2] detector.py          YOLOv8n ONNX (CPUExecutionProvider, 320x320, classes 2,3,5,7)
        |
        v
[3] tracker.py           SORT-style tracker (7-state Kalman + Hungarian IoU matching)
        |
        v
[4] line_crossing.py     Finite tripwire intersection + direction + ID deduplication
        |
        v
[5] color_classifier.py  HSV heuristic on central 50% crop of crossed vehicle
        |
        v
[6] event_writer.py      Psycopg 3 parameterized INSERT into vehicle_events
```

### Stage Details

1. **Threaded RTSP Ingestion (`prototype-cpu/src/rtsp_reader.py`):**
   - Connects to `RTSP_URL` (`rtsp://127.0.0.1:8554/traffic`) with `OPENCV_FFMPEG_CAPTURE_OPTIONS="rtsp_transport;tcp"` and `CAP_PROP_BUFFERSIZE=1`.
   - Uses a background capture thread and a single latest-frame slot (`read_latest()`) keyed by monotonic `frame_seq`, preventing stale frame buildup when CPU inference is slower than stream FPS, and reconnects automatically on stream drops.
2. **YOLOv8n ONNX CPU Detection (`prototype-cpu/src/detector.py`):**
   - Loads `prototype-cpu/models/yolov8n.onnx` exclusively on `onnxruntime` `CPUExecutionProvider` (`intra_op_num_threads=4`, `inter_op_num_threads=1`, no Ultralytics runtime dependency).
   - Applies aspect-ratio-preserving letterbox resizing to `[1, 3, 320, 320]` (`float32` RGB normalized `[0, 1]`).
   - Decodes raw ONNX output shape `[1, 84, 2100]`, selects the highest-scoring COCO class per anchor, filters to vehicle classes (`2: car`, `3: motorcycle`, `5: bus`, `7: truck`) above `CONF_THRESHOLD`, rescales boxes back to original frame coordinates (`768x432`), and runs class-aware NMS (`iou_threshold=0.45`).
3. **SORT-Style Tracking (`prototype-cpu/src/tracker.py`):**
   - Implements a 7-state constant-velocity Kalman filter (`[cx, cy, area, aspect_ratio, vx, vy, vs]`) in NumPy paired with `scipy.optimize.linear_sum_assignment` on IoU scores.
   - Confirms tracks after `min_hits=2`, bridges short detection gaps up to `max_age=8` frames, and expires stale tracks automatically.
4. **HSV Color Classification (`prototype-cpu/src/color_classifier.py`):**
   - Extracts the central 50% of a vehicle's bounding box (reducing asphalt/background bleed) and guards against tiny/invalid crops (`< 12x12` pixels -> `"unknown"`).
   - Evaluates BGR-to-HSV pixel thresholds into `red`, `yellow`, `green`, `blue`, `black`, `white`, `gray`, or `unknown`.
   - *(Note: This HSV heuristic is a lightweight CPU approximation, unlike a neural secondary classifier SGIE in DeepStream.)*
5. **Line-Crossing & Deduplication (`prototype-cpu/src/line_crossing.py`):**
   - Uses `LINE_X1`, `LINE_Y1`, `LINE_X2`, `LINE_Y2`, and `CROSSING_LINE` from `.env`.
   - Tracks each vehicle's bottom-center road-plane anchor point across frames, detects finite 2D segment intersection (`segments_intersect`), assigns `inbound` or `outbound` from the cross-product side transition, and stores crossed `track_id` values in `_crossed_ids` to prevent duplicate events.
6. **PostgreSQL Persistence (`prototype-cpu/src/event_writer.py`):**
   - Loads DB settings via `python-dotenv` (`prototype-cpu/.env`, falling back to `backend/.env` or root `.env` without hardcoding credentials).
   - Inspects `information_schema.columns` once on connect so `vehicle_id` binds cleanly to the existing schema (`VARCHAR(100)`), and runs parameterized `INSERT INTO vehicle_events (...) VALUES (%s, ...) RETURNING id` with rollback and single-reconnect recovery.
7. **Pipeline Runner & Annotated Publisher (`prototype-cpu/src/main.py`, `prototype-cpu/src/rtsp_publisher.py`):**
   - Draws the crossing line, bounding boxes, `track_id`, `vehicle_type`, `confidence`, `vehicle_color`, and `FPS` onto frames (`annotate_frame()`).
   - Streams annotated frames via a non-blocking latest-frame FFmpeg pipe (`FFmpegRTSPPublisher`) to `rtsp://127.0.0.1:8554/traffic_annotated` (HLS `:8888/traffic_annotated/index.m3u8`), and sends periodic heartbeats to `POST /api/inference/heartbeat` while actively processing frames (disable with `--no-publish` / `--no-heartbeat`).
   - Logs periodic FPS and crossing events, handles `SIGINT`/`SIGTERM` gracefully, and stays headless-safe for `opencv-python-headless`.

---

## 2. Setup & Dependencies

All dependencies are pinned in [../prototype-cpu/requirements.txt](../prototype-cpu/requirements.txt) and installed in `prototype-cpu/.venv` inside WSL2 Ubuntu 24.04.5 LTS:

```text
numpy==2.5.5
opencv-python-headless==5.1.0.95
onnxruntime==1.32.0
scipy==1.18.1
psycopg[binary]==3.3.9
python-dotenv==1.2.4
```

Configure environment variables from [../prototype-cpu/.env.example](../prototype-cpu/.env.example):

```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/prototype-cpu"
cp .env.example .env
# Edit .env and set DB_PASSWORD (never commit .env)
```

*(If `prototype-cpu/.env` is omitted, `event_writer.py` falls back to `backend/.env` for PostgreSQL credentials and uses `.env.example` defaults for RTSP, model, and line coordinates.)*

---

## 3. Verified Commands

Run inside **WSL2 Ubuntu 24.04.5 LTS**:

### A. Unit Tests (Verified: 6/6 Passing)
Covers `[1, 84, 2100]` YOLO decoding, vehicle class filtering (`2, 3, 5, 7`), class-aware NMS, `SortTracker` ID stability/gap/expiry, HSV color classification + tiny-crop guard, `LineCrossingCounter` direction/deduplication, and loading `models/yolov8n.onnx`:

```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/prototype-cpu"
.venv/bin/python -B -m unittest discover -s tests -v
```

### B. Offline Dry-Run Smoke Test (Verified, No DB Writes or RTSP Publish)
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/prototype-cpu"
.venv/bin/python -B -m src.main --source ../sample-videos/traffic.mp4 --no-db --no-publish --no-heartbeat --conf 0.15 --max-frames 5
```

### C. Live RTSP Processing + PostgreSQL Event Insertion (Verified)
Ensure PostgreSQL (`vehicle_analytics`), MediaMTX (`./mediamtx mediamtx.yml`), and the FFmpeg RTSP publisher are running first (see [PHASE1_SETUP.md](PHASE1_SETUP.md)):

```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/prototype-cpu"
.venv/bin/python -m src.main --conf 0.15
```

Optional preview snapshot without GUI windows:
```bash
.venv/bin/python -m src.main --conf 0.15 --save-preview /tmp/preview.jpg
```
