# Project Architecture — Real-Time Vehicle Analytics System

**Organization:** Elansol Technologies (Computer Vision Internship Assignment)

---

## 1. Current Implemented Architecture (Local Development & Verification)

Because the development laptop cannot run NVIDIA DeepStream (see [HARDWARE_LIMITATIONS.md](HARDWARE_LIMITATIONS.md)), the project implements and verifies the full streaming, persistence, API, and dashboard stack alongside a **separate CPU-based analytics prototype (`prototype-cpu/`)**:

```text
+---------------------------+      RTSP (:8554)       +---------------------------+
|  sample-videos/           | ----------------------> |  MediaMTX v1.22.0 (WSL2)  |
|  traffic.mp4              |   FFmpeg (H.264 TCP)    |  video-streaming/         |
+---------------------------+                         +-------------+-------------+
                                                                    |
                              +-------------------------------------+
                              | RTSP (:8554)                        | HLS (:8888)
                              v                                     v
+---------------------------------------------------+     +-----------------------+
|  Separate CPU Prototype (prototype-cpu/)          |     |  React Live Player    |
|  * Local dev alternative — NOT DeepStream *       |     |  LiveStreamPlayer.jsx |
|   1. RTSP Reader (OpenCV TCP, latest-frame buf)   |     |  (hls.js, 16:9 UI)    |
|   2. Detector (YOLOv8n ONNX 320x320, CPU)         |     +-----------------------+
|   3. Tracker (SORT: Kalman + Hungarian IoU)       |
|   4. Color Classifier (HSV central-crop heuristic)|
|   5. Line Crossing (tripwire geometry & direction)|
+-------------------------+-------------------------+
                          | Psycopg 3 Parameterized INSERT
                          v
+---------------------------------------------------+
|  PostgreSQL Database (Implemented & Verified)     |
|  DB: vehicle_analytics | Table: vehicle_events    |
+-------------------------+-------------------------+
                          | Psycopg 3 Parameterized SELECT
                          v
+---------------------------------------------------+
|  FastAPI Backend (backend/app/)                   |
|  GET /, /api/health, /api/health/db,              |
|      /api/events, /api/analytics/summary          |
+-------------------------+-------------------------+
                          | HTTP JSON (CORS :5173)
                          v
+---------------------------------------------------+
|  React + Vite Dashboard (frontend/)               |
|  StatusHeader, SummaryCards, LiveStreamPlayer,    |
|  EventsTable                                      |
+---------------------------------------------------+
```

---

## 2. Implemented Layers

### A. Video Ingestion Layer (WSL2 Ubuntu — Implemented & Verified)
- **MediaMTX (`video-streaming/mediamtx.yml`):** Runs the Linux `mediamtx` `v1.22.0` binary inside WSL2 Ubuntu 24.04.5 LTS, exposing RTSP on `:8554` and HLS on `:8888` for both `traffic` (raw input) and `traffic_annotated` (CPU prototype overlay output), with unused protocols disabled (`rtmp`, `webrtc`, `srt`, `moq`, `api`, `metrics`, `pprof`). *(Windows `mediamtx.exe` is blocked by Windows Application Control / Smart App Control.)*
- **FFmpeg Publisher (WSL2):** Streams `sample-videos/traffic.mp4` continuously (`-re -stream_loop -1`) encoded with `libx264` (`-preset ultrafast -tune zerolatency`) over TCP to `rtsp://127.0.0.1:8554/traffic`.
- **Verified Outputs:** `ffprobe` verified RTSP (`H.264, 768x432`), and `curl` verified HLS (`HTTP 200 OK`, valid `.m3u8` playlist, `H.264, 768x432, 12.5 FPS`). Visual VLC playback and Windows `publish-video.ps1` end-to-end execution remain untested.

### B. Separate CPU Analytics Prototype (`prototype-cpu/` — Implemented & Verified Locally)
> **Important Distinction:** `prototype-cpu/` is a standalone CPU-compatible development alternative for verifying real inference and database integration on this laptop. **It is NOT NVIDIA DeepStream.**

- **`rtsp_reader.py`:** Threaded OpenCV FFmpeg TCP reader maintaining a single latest-frame buffer with reconnect handling.
- **`detector.py`:** ONNX Runtime (`CPUExecutionProvider`) running `models/yolov8n.onnx` (`[1, 3, 320, 320]` -> `[1, 84, 2100]`), letterbox resizing, class-aware NMS, and COCO vehicle filtering (`car=2`, `motorcycle=3`, `bus=5`, `truck=7`).
- **`tracker.py`:** Lightweight SORT-style tracker combining a 7-state constant-velocity Kalman filter with Hungarian IoU matching.
- **`color_classifier.py`:** HSV heuristic classifier on the central 50% vehicle crop (`white`, `black`, `gray`, `red`, `yellow`, `green`, `blue`, `unknown`).
- **`line_crossing.py`:** Finite segment intersection and cross-product direction (`inbound`/`outbound`) with per-`track_id` deduplication.
- **`event_writer.py`:** Psycopg 3 parameterized `INSERT` into `vehicle_analytics.vehicle_events`.
- **`rtsp_publisher.py`:** Non-blocking latest-frame FFmpeg RTSP publisher sending annotated frames to `rtsp://127.0.0.1:8554/traffic_annotated`.

### C. Database, Backend API & Dashboard (Implemented)
- **PostgreSQL:** `vehicle_analytics` database with `vehicle_events` table (`id`, `vehicle_id`, `vehicle_type`, `vehicle_color`, `direction`, `event_type`, `confidence`, `crossing_line`, `detected_at`, `created_at`).
- **FastAPI Backend (`backend/app/`):** Implemented and verified (`GET /`, `GET /api/health`, `GET /api/health/db`, `GET /api/events`, `GET /api/analytics/summary`, `POST /api/inference/heartbeat`, `GET /api/inference/status`, Swagger `/docs`).
- **React + Vite Dashboard (`frontend/`):** Implemented (`StatusHeader`, `SummaryCards`, `LiveStreamPlayer` via `hls.js` with Raw/Annotated stream toggle, `EventsTable`) and verified via `npm.cmd run build` (using `@rollup/wasm-node` for Windows Smart App Control compatibility).

---

## 3. Required NVIDIA DeepStream Target Architecture (NOT IMPLEMENTED / NOT EXECUTED)

The assignment specifies **NVIDIA DeepStream** as the target production analytics pipeline. **DeepStream is NOT IMPLEMENTED and NOT EXECUTED in this repository** due to local hardware constraints.

When deployed on a supported **Linux x86_64 NVIDIA GPU** or **NVIDIA Jetson** environment, the required DeepStream pipeline replaces `prototype-cpu/` while keeping the same MediaMTX RTSP input (`rtsp://127.0.0.1:8554/traffic`), PostgreSQL `vehicle_events` schema, FastAPI backend, and React dashboard:

1. **Stream Ingestion & Decode:** `uridecodebin` / `nvv4l2decoder` (hardware `NVDEC`) feeding `nvstreammux` with zero-copy GPU (`NVMM`) buffers.
2. **Primary Vehicle Detector (`nvinfer` PGIE):** TensorRT-accelerated YOLO detector identifying vehicle bounding boxes and classes (`car`, `motorcycle`, `bus`, `truck`).
3. **Multi-Object Tracker (`nvtracker`):** Hardware/GPU-integrated **NvDCF** (or assignment-compatible tracker) maintaining persistent object IDs across frames.
4. **Secondary Color Classifier (`nvinfer` SGIE):** Secondary neural classifier running on tracked primary vehicle crops (`process-mode=2`) to predict vehicle color.
5. **Line-Crossing Analytics (`nvdsanalytics`):** Virtual tripwire line-crossing configuration computing crossing events and direction metadata (`NvDsAnalyticsObjInfo`).
6. **Event Persistence Bridge:** DeepStream metadata probe writing structured line-crossing events into `vehicle_analytics.vehicle_events` without duplicate counting.
