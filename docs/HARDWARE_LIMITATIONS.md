# Hardware & Environment Limitations

## 1. Current Development Machine

| Component | Specification |
| --- | --- |
| Operating System | Windows 11 (with WSL2 Ubuntu 24.04.5 LTS) |
| Processor | Intel Core i5-8265U (4 cores / 8 logical processors) |
| System Memory | 12 GB RAM |
| GPU | NVIDIA GeForce MX110, 2 GB dedicated VRAM (Maxwell, Compute Capability `5.0`) |
| Windows GPU Driver | `457.49` |

---

## 2. NVIDIA DeepStream & WSL2 CUDA Compatibility Limitations

The assignment specifies **NVIDIA DeepStream** for primary vehicle detection, secondary color classification, `NvDCF` tracking, and `nvdsanalytics` line-crossing analytics. **NVIDIA DeepStream integration is NOT IMPLEMENTED, and DeepStream execution has NOT been verified on this laptop** for the following technical reasons:

1. **No Native Windows DeepStream SDK:**
   NVIDIA DeepStream officially supports **Linux (Ubuntu x86_64)** and **NVIDIA Jetson (Linux for Tegra)**. There is no native Windows 11 DeepStream SDK.
2. **Unsupported GPU Architecture (Maxwell CC `5.0`, 2 GB VRAM):**
   The **NVIDIA GeForce MX110** is based on the older **Maxwell** architecture (Compute Capability `5.0`, 2 GB dedicated VRAM) running Windows driver `457.49`. Current NVIDIA DeepStream releases and their underlying CUDA/TensorRT runtimes require newer GPU architectures (such as Turing, Ampere, Ada, or Jetson Orin/Xavier) and higher VRAM capacities. **A driver update will not make the GeForce MX110 compatible with current DeepStream releases.**
3. **WSL2 CUDA Availability During Testing:**
   During testing inside WSL2 Ubuntu 24.04.5 LTS, the `/dev/dxg` device node was present, **but NVIDIA CUDA libraries and `nvidia-smi` were not available inside WSL2**. As a result, GPU-accelerated CUDA, TensorRT, and DeepStream workloads cannot execute in WSL2 on this machine.
4. **Target Hardware Requirement:**
   Executing the required DeepStream pipeline (`nvinfer`, `nvtracker`, `nvdsanalytics`) requires a **supported Linux x86_64 machine with a compatible NVIDIA GPU** or an **NVIDIA Jetson** device.

---

## 3. Windows Security Behavior (Smart App Control)

- **Unsigned Executables & Native Addons Blocked:** Windows 11 Application Control / Smart App Control blocks unsigned local binaries such as `video-streaming/mediamtx.exe` and Rollup's unsigned native `.node` addon (`rollup.win32-x64-msvc.node`).
- **Policy:** Windows security features are kept enabled. Instead of disabling security:
  - **MediaMTX & FFmpeg** run via the official Linux `mediamtx` `v1.22.0` binary inside **WSL2 Ubuntu 24.04.5 LTS**.
  - **Vite (`frontend/`)** uses Rollup's official WebAssembly build (`@rollup/wasm-node`) via `package.json` `overrides`, and PowerShell uses `npm.cmd`.

---

## 4. Actual Component Status on This Machine

- **Implemented & Verified Locally:**
  - **MediaMTX RTSP (`:8554`) & HLS (`:8888`) + FFmpeg** in WSL2 Ubuntu (verified with `ffprobe` and `curl`).
  - **PostgreSQL (`vehicle_analytics.vehicle_events`)** and **FastAPI backend (`backend/`)** (all endpoints and live event storage verified).
  - **Separate CPU Prototype (`prototype-cpu/`)** using ONNX Runtime CPU (`YOLOv8n` ONNX), `SORT` tracking, HSV heuristic color classification, and line crossing (6/6 unit tests plus live RTSP and PostgreSQL insertion verified). This is a separate local development alternative and **not** equivalent to NVIDIA DeepStream.
- **Partially Verified:**
  - **React + Vite Dashboard (`frontend/`)**: Production build (`npm.cmd run build`) verified; live browser verification of the updated 16:9 HLS player is pending manual browser check.
- **Not Implemented / Not Executed / Untested:**
  - **NVIDIA DeepStream pipeline** (not implemented, not executed, unsupported on MX110).
  - **VLC Media Player RTSP playback** and **Windows `video-streaming/publish-video.ps1`** end-to-end execution (untested).
