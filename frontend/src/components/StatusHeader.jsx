const STREAM_BADGE_MAP = {
  live: { className: "badge-ok", label: "Live" },
  connecting: { className: "badge-warn", label: "Connecting" },
  offline: { className: "badge-err", label: "Offline" },
};

export default function StatusHeader({
  apiHealth,
  dbHealth,
  streamStatus,
  inferenceStatus,
  lastUpdated,
  isLoading,
  autoRefresh,
  onToggleAutoRefresh,
  onRefresh,
}) {
  const apiConnected = apiHealth?.status === "healthy";
  const dbConnected = dbHealth?.status === "connected";
  const streamMeta = STREAM_BADGE_MAP[streamStatus] || STREAM_BADGE_MAP.offline;
  const inferenceActive = Boolean(inferenceStatus?.active);
  const inferenceFps =
    typeof inferenceStatus?.fps === "number" && inferenceStatus.fps > 0
      ? ` (${inferenceStatus.fps.toFixed(1)} FPS)`
      : "";

  return (
    <header className="status-header">
      <div className="brand-block">
        <div className="eyebrow-row">
          <span className="eyebrow">Elansol Technologies &middot; CV Analytics</span>
          <span className="mode-pill">CPU Prototype Mode &middot; DeepStream Not Executed</span>
        </div>
        <h1>Real-Time Vehicle Analytics Dashboard</h1>
        <p className="subtitle">
          MediaMTX HLS Ingestion &middot; FastAPI &middot; PostgreSQL Event Persistence
        </p>
      </div>

      <div className="status-controls">
        <div className="status-badges">
          <span className={`badge ${apiConnected ? "badge-ok" : "badge-err"}`}>
            API: {apiConnected ? "Healthy" : "Unavailable"}
          </span>
          <span className={`badge ${dbConnected ? "badge-ok" : "badge-err"}`}>
            PostgreSQL: {dbConnected ? "Connected" : "Disconnected"}
          </span>
          <span className={`badge ${streamMeta.className}`}>
            Stream: {streamMeta.label}
          </span>
          <span className={`badge ${inferenceActive ? "badge-ok" : "badge-muted"}`}>
            Inference: {inferenceActive ? `Active${inferenceFps}` : "Inactive"}
          </span>
        </div>

        <div className="action-row">
          <label className="toggle-label">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => onToggleAutoRefresh(e.target.checked)}
            />
            Auto-refresh (5s)
          </label>
          <button
            type="button"
            className="btn"
            onClick={onRefresh}
            disabled={isLoading}
          >
            {isLoading ? "Refreshing..." : "Refresh Data"}
          </button>
          {lastUpdated && (
            <span className="timestamp">
              Updated {lastUpdated.toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
