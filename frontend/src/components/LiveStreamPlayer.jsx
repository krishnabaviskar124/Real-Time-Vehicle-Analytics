import { useCallback, useEffect, useRef, useState } from "react";
import Hls from "hls.js";
import {
  ANNOTATED_HLS_STREAM_URL,
  HLS_STREAM_URL,
} from "../api/analyticsApi";

export default function LiveStreamPlayer({
  feedMode = "raw",
  onFeedModeChange,
  inferenceStatus = null,
  onStreamStatusChange,
}) {
  const videoRef = useRef(null);
  const [streamStatus, setStreamStatus] = useState("connecting");
  const [errorMessage, setErrorMessage] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  const activeStreamUrl =
    feedMode === "annotated" ? ANNOTATED_HLS_STREAM_URL : HLS_STREAM_URL;

  const updateStatus = useCallback(
    (nextStatus) => {
      setStreamStatus(nextStatus);
      if (onStreamStatusChange) {
        onStreamStatusChange(nextStatus);
      }
    },
    [onStreamStatusChange]
  );

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return undefined;

    let hls = null;
    updateStatus("connecting");
    setErrorMessage("");

    if (Hls.isSupported()) {
      hls = new Hls({ lowLatencyMode: true });
      hls.loadSource(activeStreamUrl);
      hls.attachMedia(video);

      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        updateStatus("live");
        video.play().catch(() => {
          // Browser autoplay may require user interaction if unmuted
        });
      });

      hls.on(Hls.Events.ERROR, (_event, data) => {
        if (data.fatal) {
          updateStatus("offline");
          setErrorMessage(
            feedMode === "annotated"
              ? "Annotated HLS stream (traffic_annotated) is offline. Ensure MediaMTX and prototype-cpu are running."
              : "Raw HLS stream (traffic) is offline or unreachable. Verify MediaMTX (:8888) and FFmpeg publisher are running."
          );
        }
      });
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = activeStreamUrl;
      const handleLoaded = () => updateStatus("live");
      const handleError = () => {
        updateStatus("offline");
        setErrorMessage("Unable to load HLS stream in this browser.");
      };
      video.addEventListener("loadedmetadata", handleLoaded);
      video.addEventListener("error", handleError);

      return () => {
        video.removeEventListener("loadedmetadata", handleLoaded);
        video.removeEventListener("error", handleError);
      };
    } else {
      updateStatus("offline");
      setErrorMessage("HLS playback is not supported in this browser.");
    }

    return () => {
      if (hls) {
        hls.destroy();
      }
    };
  }, [activeStreamUrl, feedMode, reloadKey, updateStatus]);

  const inferencePublishing = Boolean(
    inferenceStatus?.active && inferenceStatus?.publishing
  );

  return (
    <section className="panel stream-panel">
      <div className="panel-header">
        <div>
          <h2>Live Traffic Feed (HLS)</h2>
          <p className="stream-url">Source: {activeStreamUrl}</p>
        </div>

        <div className="stream-meta">
          <div className="feed-toggle" role="group" aria-label="Stream feed mode">
            <button
              type="button"
              className={`btn-toggle ${feedMode === "raw" ? "active" : ""}`}
              onClick={() => onFeedModeChange?.("raw")}
            >
              Raw Feed
            </button>
            <button
              type="button"
              className={`btn-toggle ${feedMode === "annotated" ? "active" : ""}`}
              onClick={() => onFeedModeChange?.("annotated")}
            >
              Annotated Feed
            </button>
          </div>

          <span
            className={`badge ${
              streamStatus === "live"
                ? "badge-ok"
                : streamStatus === "connecting"
                ? "badge-warn"
                : "badge-err"
            }`}
          >
            {streamStatus === "live"
              ? "Live"
              : streamStatus === "connecting"
              ? "Connecting..."
              : "Offline"}
          </span>

          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setReloadKey((prev) => prev + 1)}
          >
            Reconnect
          </button>
        </div>
      </div>

      <div className="video-wrapper">
        <video
          ref={videoRef}
          controls
          muted
          playsInline
          className="video-player"
        />
      </div>

      {feedMode === "raw" ? (
        <p className="notice-info">
          Viewing raw MediaMTX stream (<code>traffic</code>). Switch to{" "}
          <strong>Annotated Feed</strong> while <code>prototype-cpu</code> is
          running to view bounding boxes, track IDs, and the crossing line.
        </p>
      ) : inferencePublishing ? (
        <p className="notice-info">
          Viewing live annotated frames published to{" "}
          <code>traffic_annotated</code> by the CPU prototype (separate local
          pipeline, not NVIDIA DeepStream).
        </p>
      ) : (
        <p className="notice-info">
          <strong>Annotated Feed</strong> selected (<code>traffic_annotated</code>
          ). Start <code>prototype-cpu</code> to publish live bounding boxes and
          track IDs.
        </p>
      )}

      {errorMessage && <p className="notice-error">{errorMessage}</p>}
    </section>
  );
}
