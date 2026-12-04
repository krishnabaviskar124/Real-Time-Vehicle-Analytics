<#
.SYNOPSIS
    Publishes a local traffic video file to the local MediaMTX RTSP server in a continuous loop.
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Resolve paths relative to this script (video-streaming/) so spaces in parent folders are handled safely
$RelativeVideoPath = Join-Path $PSScriptRoot "..\sample-videos\traffic.mp4"
$VideoPath = [System.IO.Path]::GetFullPath($RelativeVideoPath)
$RtspUrl = "rtsp://127.0.0.1:8554/traffic"

# 1. Verify FFmpeg is installed and available on PATH
$FfmpegCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $FfmpegCmd) {
    Write-Host "[ERROR] FFmpeg was not found in your system PATH." -ForegroundColor Red
    Write-Host "Install FFmpeg and add its 'bin' folder to PATH, then try again."
    Write-Host "See docs\PHASE1_SETUP.md for installation instructions."
    exit 1
}

# 2. Verify the source video exists (original file is only read, never modified)
if (-not (Test-Path -LiteralPath $VideoPath -PathType Leaf)) {
    Write-Host "[ERROR] Source video not found at: $VideoPath" -ForegroundColor Red
    Write-Host "Place a sample traffic MP4 file at 'sample-videos\traffic.mp4' and run this script again."
    exit 1
}

Write-Host "Starting RTSP stream publisher..." -ForegroundColor Cyan
Write-Host "  Source : $VideoPath"
Write-Host "  Target : $RtspUrl"
Write-Host "Press Ctrl+C to stop streaming." -ForegroundColor Yellow
Write-Host ""

# 3. Stream in real time (-re) with infinite loop (-stream_loop -1) using lightweight H.264
$FfmpegArgs = @(
    "-re",
    "-stream_loop", "-1",
    "-i", $VideoPath,
    "-c:v", "libx264",
    "-preset", "veryfast",
    "-tune", "zerolatency",
    "-pix_fmt", "yuv420p",
    "-an",
    "-f", "rtsp",
    "-rtsp_transport", "tcp",
    $RtspUrl
)

& $FfmpegCmd.Source @FfmpegArgs
$ExitCode = $LASTEXITCODE

if ($ExitCode -ne 0) {
    Write-Host ""
    Write-Host "[ERROR] FFmpeg exited with code $ExitCode." -ForegroundColor Red
    Write-Host "Verify that MediaMTX is running on 127.0.0.1:8554 before running this script."
    exit $ExitCode
}
