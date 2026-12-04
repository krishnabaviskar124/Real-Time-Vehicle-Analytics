# Real-Time Vehicle Analytics System

**Internship Assignment — Elansol Technologies**

A modular computer vision and analytics system for ingesting live RTSP traffic video via **MediaMTX**, analyzing traffic streams, storing vehicle detection and line-crossing events in **PostgreSQL**, serving analytics through a **FastAPI** backend, and visualizing live video and event metrics in a **React + Vite** dashboard.

> **Important Hardware & Scope Notice:**
> The assignment specifies **NVIDIA DeepStream** (`nvinfer` YOLO detector, secondary color classifier, `NvDCF` tracker, and `nvdsanalytics` line crossing). Because the development laptop runs **Windows 11** with an **NVIDIA GeForce MX110 (2 GB Maxwell, Compute Capability 5.0)**, **NVIDIA DeepStream integration is NOT IMPLEMENTED and NOT VERIFIED**.
> A separate **CPU-based prototype (`prototype-cpu/`)** has been implemented for local development and end-to-end pipeline verification. **The CPU prototype is NOT NVIDIA DeepStream** and does not replace the required DeepStream target architecture. See [docs/HARDWARE_LIMITATIONS.md](docs/HARDWARE_LIMITATIONS.md).

---

## Implemented Architecture Overview

1. **Video Ingestion (`video-streaming/`):** MediaMTX `v1.22.0` (`linux_amd64` in WSL2 Ubuntu) receives H.264 video published by FFmpeg from `sample-videos/traffic.mp4` (`768x432`, `12.5 FPS`) and serves RTSP (`:8554`) and HLS (`:8888`) on the `traffic` path.
2. **Separate CPU Analytics Prototype (`prototype-cpu/`):** Local CPU development pipeline using ONNX Runtime (`YOLOv8n` ONNX `[1,3,320,320]` -> `[1,84,2100]`), a lightweight `SORT` tracker, HSV heuristic color classification, and virtual line-crossing detection, persisting events into PostgreSQL (`vehicle_events`).
3. **Database & Backend API (`backend/`):** PostgreSQL (`vehicle_analytics` database, `vehicle_events` table) queried via **FastAPI** and **Psycopg 3** with parameterized SQL queries and CORS enabled for `http://localhost:5173`.
4. **React Dashboard (`frontend/`):** **React + Vite** web interface (`http://localhost:5173`) displaying backend/database health, summary analytics cards, a 16:9 `hls.js` live stream player, and a filterable/paginated events table.

---

## Assignment Requirement Status

| Requirement / Component | Status | Verification & Notes |
| --- | --- | --- |
| **MediaMTX RTSP (`:8554`) & HLS (`:8888`)** | **Completed & Verified** | Tested in **WSL2 Ubuntu 24.04.5 LTS** with Linux `mediamtx` v1.22.0 (`ffprobe` -> `H.264, 768x432`; `curl` HLS -> `HTTP 200 OK, H.264, 768x432, 12.5 FPS`). Windows `mediamtx.exe` is blocked by Windows Application Control. |
| **FFmpeg Video Publishing** | **Completed & Verified (WSL2)** | Verified in WSL2 Ubuntu via `ffmpeg` TCP RTSP publishing (`sample-videos/traffic.mp4`). Windows PowerShell `publish-video.ps1` is syntax-checked only (not tested end-to-end). |
| **PostgreSQL (`vehicle_analytics.vehicle_events`)** | **Completed & Verified** | Live event insertion and backend queries verified. (DDL available in `database/schema.sql`.) |
| **FastAPI Backend & Swagger Docs** | **Completed & Verified** | All 5 endpoints (`/`, `/api/health`, `/api/health/db`, `/api/events`, `/api/analytics/summary`) and `/docs` verified. |
| **React + Vite Dashboard** | **Partially Completed (Build Verified)** | Implemented with `StatusHeader`, `SummaryCards`, `LiveStreamPlayer` (16:9 `hls.js`), and `EventsTable`; `npm.cmd run build` verified. Live browser rendering of the latest 16:9 player layout is ready for manual browser verification. |
| **Separate CPU Prototype (`prototype-cpu/`)** | **Completed & Verified (Local Alternative)** | `YOLOv8n` ONNX CPU detection, `SORT` tracking, HSV heuristic color classification, line crossing, live RTSP + PostgreSQL insertion, and 7/7 unit tests verified. **Not NVIDIA DeepStream.** |
| **NVIDIA DeepStream Pipeline** (`nvinfer`, SGIE color, `NvDCF`, `nvdsanalytics`) | **NOT IMPLEMENTED / NOT VERIFIED** | Blocked on this laptop by Windows 11 + NVIDIA GeForce MX110 incompatibility; requires a supported Linux NVIDIA GPU or Jetson host. |
| **GitHub Repository** | **Partially Completed** | Local `.git` initialized and `.gitignore` configured to exclude `.env`, `.venv/`, `node_modules/`, `runs/`, model weights, and archives; **0 commits / not yet pushed**. |

**Untested items:** NVIDIA DeepStream execution, VLC Media Player RTSP playback (`rtsp://127.0.0.1:8554/traffic`), Windows `video-streaming/publish-video.ps1` end-to-end execution, and Git remote push.

---

## Project Structure

```text
Real-Time-Vehicle-Analytics/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py              # python-dotenv PostgreSQL configuration
│   │   ├── db.py                  # Psycopg 3 parameterized queries
│   │   └── main.py                # FastAPI routes and CORS middleware
│   ├── .env.example               # Placeholder DB credentials template
│   └── requirements.txt           # FastAPI, Uvicorn, Psycopg 3, python-dotenv
├── docs/
│   ├── HARDWARE_LIMITATIONS.md    # Windows 11 + MX110 DeepStream incompatibility
│   ├── PHASE1_SETUP.md            # Tested WSL2 MediaMTX + FFmpeg + ffprobe/curl guide
│   └── PROJECT_ARCHITECTURE.md    # System architecture overview
├── frontend/
│   ├── src/
│   │   ├── api/analyticsApi.js    # Reusable fetch client for FastAPI endpoints
│   │   ├── components/
│   │   │   ├── EventsTable.jsx    # Filterable & paginated vehicle_events table
│   │   │   ├── LiveStreamPlayer.jsx # 16:9 hls.js MediaMTX stream player
│   │   │   ├── StatusHeader.jsx   # API/DB health badges & 5s auto-refresh toggle
│   │   │   └── SummaryCards.jsx   # Total events, vehicle type & color counts
│   │   ├── App.css
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── .env.example               # VITE_API_BASE_URL & VITE_HLS_STREAM_URL
│   ├── index.html
│   ├── package.json
│   └── vite.config.js             # Vite dev server on port 5173
├── prototype-cpu/                 # Separate CPU local dev prototype (NOT DeepStream)
│   ├── models/                    # Local ONNX model weights (gitignored)
│   ├── src/
│   │   ├── color_classifier.py    # HSV heuristic color classification
│   │   ├── detector.py            # ONNX Runtime CPU YOLOv8n inference & NMS
│   │   ├── event_writer.py        # Psycopg 3 parameterized INSERT into vehicle_events
│   │   ├── line_crossing.py       # Virtual tripwire crossing & direction detection
│   │   ├── main.py                # End-to-end CPU pipeline entrypoint
│   │   ├── rtsp_publisher.py      # Non-blocking FFmpeg RTSP publisher (traffic_annotated)
│   │   ├── rtsp_reader.py         # Threaded TCP RTSP reader (latest-frame buffer)
│   │   └── tracker.py             # Lightweight SORT tracker (Kalman + Hungarian IoU)
│   ├── tests/
│   │   └── test_pipeline.py       # Unit tests for decoding, tracking, color & crossing
│   ├── .env.example               # RTSP, PostgreSQL, model & line-crossing placeholders
│   └── requirements.txt           # numpy, opencv-python-headless, onnxruntime, scipy, psycopg
├── sample-videos/                 # Local test video (traffic.mp4, gitignored)
├── video-streaming/
│   ├── mediamtx                   # Linux MediaMTX v1.22.0 binary (WSL2, gitignored)
│   ├── mediamtx.yml               # RTSP (:8554), HLS (:8888), path: traffic
│   └── publish-video.ps1          # Windows PowerShell FFmpeg script (untested end-to-end)
├── .gitignore
└── README.md
```

---

## Environment Configuration (`.env.example`)

Never commit `.env` files or real credentials. All `.env` files are excluded by `.gitignore`. Copy each `.env.example` template and fill in your local values:

- **Backend ([backend/.env.example](backend/.env.example)):**
  ```powershell
  Copy-Item backend\.env.example backend\.env
  ```
  Sets `DB_HOST`, `DB_PORT`, `DB_NAME` (`vehicle_analytics`), `DB_USER` (`vehicle_admin`), `DB_PASSWORD`, and `DB_CONNECT_TIMEOUT`.

- **CPU Prototype ([prototype-cpu/.env.example](prototype-cpu/.env.example)):**
  ```powershell
  Copy-Item prototype-cpu\.env.example prototype-cpu\.env
  ```
  Sets `RTSP_URL` (`rtsp://127.0.0.1:8554/traffic`), `ANNOTATED_RTSP_URL` (`rtsp://127.0.0.1:8554/traffic_annotated`), `PUBLISH_ANNOTATED_RTSP`, `BACKEND_API_URL`, PostgreSQL variables, `MODEL_PATH` (`models/yolov8n.onnx`), `CONF_THRESHOLD`, and virtual line coordinates (`LINE_X1`, `LINE_Y1`, `LINE_X2`, `LINE_Y2`, `CROSSING_LINE`). *(If `prototype-cpu/.env` is omitted, it falls back to `backend/.env` for DB variables.)*

- **Frontend ([frontend/.env.example](frontend/.env.example)):**
  ```powershell
  Copy-Item frontend\.env.example frontend\.env
  ```
  Sets `VITE_API_BASE_URL=http://127.0.0.1:8000`, `VITE_HLS_STREAM_URL=http://127.0.0.1:8888/traffic/index.m3u8`, and `VITE_ANNOTATED_HLS_STREAM_URL=http://127.0.0.1:8888/traffic_annotated/index.m3u8`.

---

## Running the Services

> **Why MediaMTX runs in WSL2 Ubuntu instead of `mediamtx.exe`:**
> Windows 11 Application Control / Smart App Control blocks unsigned `video-streaming/mediamtx.exe` from launching. Rather than disabling Windows security, the tested setup runs the official **MediaMTX `v1.22.0` Linux AMD64** binary and **FFmpeg** inside **WSL2 Ubuntu 24.04.5 LTS**. See [docs/PHASE1_SETUP.md](docs/PHASE1_SETUP.md) for verification commands (`ffprobe` and `curl`).

Ensure **PostgreSQL** (`vehicle_analytics` database with `vehicle_events` table) is running, then launch the services in separate terminals:

### 1. Terminal 1 (WSL2 Ubuntu) — Start MediaMTX
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/video-streaming"
./mediamtx mediamtx.yml
```
Exposes RTSP on `:8554` and HLS on `:8888`.

### 2. Terminal 2 (WSL2 Ubuntu) — Publish Sample Video via FFmpeg
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/sample-videos"
ffmpeg -re -stream_loop -1 -i traffic.mp4 -an -c:v libx264 -preset ultrafast -tune zerolatency -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/traffic
```

### 3. Terminal 3 (WSL2 Ubuntu) — Run Separate CPU Prototype *(Optional Local Analytics)*
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/prototype-cpu"
.venv/bin/python -m src.main --conf 0.15
```
To run unit tests for decoding, class filtering, SORT tracking, color classification, and line crossing:
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/prototype-cpu"
.venv/bin/python -B -m unittest discover -s tests -v
```

### 4. Terminal 4 (WSL2 Ubuntu) — Start FastAPI Backend
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/backend"
../.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
API base URL: `http://127.0.0.1:8000` | Swagger UI: `http://127.0.0.1:8000/docs`

### 5. Terminal 5 (Windows PowerShell) — Start React + Vite Dashboard
```powershell
cd "F:\All Projects 3rd Sem\Real-Time-Vehicle-Analytics\frontend"
npm.cmd install
npm.cmd run dev
```
Dashboard URL: `http://localhost:5173`
Production build:
```powershell
npm.cmd run build
```

> **Windows PowerShell & Smart App Control Notes for Frontend:**
> - Use `npm.cmd` instead of `npm` in Windows PowerShell if execution policy blocks `npm.ps1`.
> - `frontend/package.json` includes `"overrides": { "rollup": "npm:@rollup/wasm-node@^4.69.3" }` so Vite uses Rollup's official WebAssembly build instead of Rollup's unsigned native `.node` binary (`rollup.win32-x64-msvc.node`), which Windows Smart App Control blocks (`ERR_DLOPEN_FAILED`).

---

## Backend API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Service banner and status (`"success"`) |
| `GET` | `/api/health` | FastAPI backend health check |
| `GET` | `/api/health/db` | Verifies PostgreSQL connection and `vehicle_events` table presence |
| `GET` | `/api/events` | Returns recent `vehicle_events` ordered by `detected_at DESC, id DESC` (supports `limit`, `offset`, `vehicle_type`, `vehicle_color`, `event_type`, `direction`) |
| `GET` | `/api/analytics/summary` | Returns `total_events`, `vehicle_type_counts`, and `vehicle_color_counts` |
| `POST` | `/api/inference/heartbeat` | Receives active/FPS/publishing heartbeat from `prototype-cpu` |
| `GET` | `/api/inference/status` | Returns live inference status (automatically inactive if heartbeat > 10s stale) |

---

## React Dashboard Features

- **Status Header (`StatusHeader.jsx`):** Live FastAPI, PostgreSQL, HLS stream, and Inference status badges (`CPU Prototype Mode · DeepStream Not Executed`), manual refresh button, and 5-second auto-refresh toggle.
- **Analytics Summary (`SummaryCards.jsx`):** Total recorded vehicle events, breakdowns for `car`, `motorcycle`, `bus`, `truck`, vehicle colour analytics, and line-crossing/direction analytics.
- **Live Traffic Feed (`LiveStreamPlayer.jsx`):** Responsive 16:9 (`object-fit: contain`) `hls.js` player with **Raw Feed (`traffic`) / Annotated Feed (`traffic_annotated`)** toggle, `Live`/`Connecting`/`Offline` indicator, and **Reconnect** control.
- **Events Table (`EventsTable.jsx`):** Paginated table displaying `id`, `vehicle_id`, `vehicle_type`, `vehicle_color`, `direction`, `event_type`, `confidence`, `crossing_line`, and `detected_at` with live filter inputs and honest empty states when no records exist.

---

## Further Documentation

- [docs/PHASE1_SETUP.md](docs/PHASE1_SETUP.md) — Detailed WSL2 MediaMTX, FFmpeg, `ffprobe`, and `curl` HLS verification steps
- [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md) — System architecture diagram and component responsibilities
- [docs/HARDWARE_LIMITATIONS.md](docs/HARDWARE_LIMITATIONS.md) — NVIDIA GeForce MX110 and DeepStream compatibility details
