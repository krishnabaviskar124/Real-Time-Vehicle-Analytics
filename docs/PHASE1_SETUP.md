# Phase 1 Setup Guide — Video Ingestion Pipeline

This guide documents the **tested Phase 1 video ingestion setup** for the Real-Time Vehicle Analytics System (Elansol Technologies Internship Assignment): **MediaMTX** for RTSP/HLS ingestion and **FFmpeg** for continuous video publishing, feeding downstream **NVIDIA DeepStream** analytics, **PostgreSQL** event storage, and the **React.js** dashboard in later phases.

---

## 1. Environment & Why WSL2 + Ubuntu Is Used

- **Host OS:** Windows 11
- **WSL2 Environment:** Ubuntu 24.04.5 LTS
- **MediaMTX Binary:** MediaMTX `v1.22.0` (`linux_amd64`), stored at `video-streaming/mediamtx`
- **MediaMTX Config:** `video-streaming/mediamtx.yml` (RTSP `:8554`, HLS `:8888`, explicit `traffic` path; RTMP, WebRTC, SRT, MoQ, API, metrics, and pprof disabled)
- **Publisher:** FFmpeg installed inside Ubuntu (`sudo apt install ffmpeg`)
- **Sample Video:** `sample-videos/traffic.mp4`

> **Why Linux MediaMTX via WSL2 instead of `mediamtx.exe`?**
> The native Windows executable (`video-streaming/mediamtx.exe`) is unsigned and was blocked at launch by Windows 11 Application Control / Smart App Control (`An Application Control policy has blocked this file`). Rather than disabling Windows security features, Phase 1 runs the official **MediaMTX v1.22.0 Linux AMD64** binary and **FFmpeg** inside **Ubuntu 24.04.5 LTS on WSL2**, which keeps Windows security intact and mirrors the Linux environment expected by downstream DeepStream components.

---

## 2. Prerequisites & Placement

Inside an Ubuntu 24.04.5 LTS (WSL2) terminal:

1. **Verify FFmpeg and `curl` are installed:**
   ```bash
   sudo apt update && sudo apt install -y ffmpeg curl
   ffmpeg -version
   ffprobe -version
   ```
2. **Place the Linux MediaMTX binary (`v1.22.0`, `linux_amd64`):**
   Extract `mediamtx` into `video-streaming/mediamtx` and ensure it is executable:
   ```bash
   cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/video-streaming"
   chmod +x mediamtx
   ./mediamtx --version
   ```
   *(Do not overwrite `video-streaming/mediamtx.yml`.)*
3. **Verify the sample video exists:**
   ```bash
   ls -lh "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/sample-videos/traffic.mp4"
   ```

---

## 3. Terminal-by-Terminal Execution

Open **three Ubuntu (WSL2) terminals** to run and verify Phase 1 end-to-end.

### Terminal 1 — Start MediaMTX
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/video-streaming"
./mediamtx mediamtx.yml
```
**Expected result:**
- MediaMTX starts without errors and opens listeners on:
  - RTSP: `:8554`
  - HLS: `:8888`
- Keep Terminal 1 running.

---

### Terminal 2 — Publish `traffic.mp4` with FFmpeg
```bash
cd "/mnt/f/All Projects 3rd Sem/Real-Time-Vehicle-Analytics/sample-videos"
ffmpeg -re -stream_loop -1 -i traffic.mp4 -an -c:v libx264 -preset ultrafast -tune zerolatency -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/traffic
```
**What this command does:**
- `-re`: Reads `traffic.mp4` at its native frame rate (real-time simulation) without modifying the source file.
- `-stream_loop -1`: Loops the video continuously.
- `-an`: Omits audio so the stream stays focused on video analytics.
- `-c:v libx264 -preset ultrafast -tune zerolatency`: Encodes lightweight H.264 video for low-latency local ingestion.
- `-f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/traffic`: Publishes over TCP to the configured `traffic` path in MediaMTX.

**Expected result:**
- FFmpeg logs steady frame/bitrate progress (`frame=... fps=...`) and Terminal 1 logs the active publisher connection on path `traffic`.
- Keep Terminal 2 running during verification.

---

### Terminal 3 — Verify RTSP and HLS Streams

#### A. RTSP Verification (`ffprobe`)
Run `ffprobe` against the local RTSP stream:
```bash
ffprobe -v error -rtsp_transport tcp -show_entries stream=codec_name,width,height -of default=noprint_wrappers=1 rtsp://127.0.0.1:8554/traffic
```
**Actual tested result:**
- RTSP verification **succeeded** via `ffprobe`:
  - Codec: **H.264** (`h264`)
  - Resolution: **768x432**

#### B. HLS Verification (`curl` with cookie handling)
Run `curl` with redirect and cookie support against the MediaMTX HLS playlist endpoint:
```bash
curl -i -L -c /tmp/mediamtx-cookies.txt -b /tmp/mediamtx-cookies.txt http://127.0.0.1:8888/traffic/index.m3u8
```
**Actual tested result:**
- HLS verification **succeeded**:
  - Status: **HTTP 200 OK**
  - Response: Valid HLS playlist (`.m3u8` / media playlist with active segments)
  - Stream characteristics: **H.264, 768x432, 12.5 FPS**

> **Note on VLC Playback:** Visual playback in VLC Media Player (`rtsp://127.0.0.1:8554/traffic`) has **not** been tested yet. Phase 1 stream ingestion and delivery were verified using `ffprobe` (RTSP) and `curl` (HLS) inside WSL2.

---

## 4. Troubleshooting

| Symptom | Likely Cause | Fix |
| --- | --- | --- |
| `./mediamtx: Permission denied` in WSL2 | Missing executable permission | Run `chmod +x mediamtx` inside `video-streaming/` |
| Windows `mediamtx.exe` blocked by Application Control | Unsigned Windows binary blocked by Smart App Control | Use the Linux `mediamtx` binary inside WSL2 Ubuntu (do not disable Windows security) |
| `traffic.mp4: No such file or directory` | Wrong working directory or missing sample file | Run FFmpeg from `sample-videos/` and verify `sample-videos/traffic.mp4` exists |
| FFmpeg `Connection refused` on port `8554` | MediaMTX is not running | Start `./mediamtx mediamtx.yml` in Terminal 1 before running FFmpeg |
| HLS `curl` returns `404` or redirect/session issue | Stream not yet publishing or missing cookie flags | Ensure Terminal 2 is actively publishing to `traffic` and include `-L -c /tmp/mediamtx-cookies.txt -b /tmp/mediamtx-cookies.txt` |
| Port `8554` or `8888` already in use | Another process is bound to that port | Check active listeners (`ss -tulpn` in WSL or `netstat -ano` in Windows) and stop the conflicting process |
