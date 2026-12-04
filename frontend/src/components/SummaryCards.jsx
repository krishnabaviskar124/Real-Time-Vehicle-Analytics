const REQUIRED_VEHICLE_TYPES = ["car", "motorcycle", "bus", "truck"];

const COLOR_SWATCHES = {
  white: "#f8fafc",
  black: "#0f172a",
  gray: "#64748b",
  silver: "#cbd5e1",
  red: "#ef4444",
  blue: "#3b82f6",
  green: "#22c55e",
  yellow: "#eab308",
  unknown: "#475569",
};

function BarRow({ label, count, maxCount, swatch }) {
  const widthPct = maxCount > 0 ? Math.round((count / maxCount) * 100) : 0;

  return (
    <li className="metric-bar-item">
      <div className="metric-bar-top">
        <span className="metric-label">
          {swatch && (
            <span
              className="color-swatch"
              style={{ backgroundColor: swatch }}
              aria-hidden="true"
            />
          )}
          <span className="capitalize">{label}</span>
        </span>
        <strong className="tabular-num">{count}</strong>
      </div>
      <div className="bar-track">
        <div className="bar-fill" style={{ width: `${widthPct}%` }} />
      </div>
    </li>
  );
}

function buildRecentCounts(events, key) {
  const counts = {};
  (events || []).forEach((item) => {
    const raw = item?.[key];
    const label = raw && String(raw).trim() ? String(raw).trim() : "unknown";
    counts[label] = (counts[label] || 0) + 1;
  });
  return Object.entries(counts).sort((a, b) => b[1] - a[1]);
}

export default function SummaryCards({ summary, events, error }) {
  if (error) {
    return (
      <aside className="analytics-sidebar">
        <div className="card">
          <h2>Analytics Summary</h2>
          <p className="notice-error">Unable to load summary: {error}</p>
        </div>
      </aside>
    );
  }

  const totalEvents = summary?.total_events ?? 0;
  const rawTypeCounts = summary?.vehicle_type_counts ?? {};
  const rawColorCounts = summary?.vehicle_color_counts ?? {};

  // Always display the 4 required assignment vehicle classes plus any extra keys
  const extraTypes = Object.keys(rawTypeCounts).filter(
    (k) => !REQUIRED_VEHICLE_TYPES.includes(k)
  );
  const typeEntries = [...REQUIRED_VEHICLE_TYPES, ...extraTypes].map((type) => [
    type,
    rawTypeCounts[type] ?? 0,
  ]);
  const maxTypeCount = Math.max(1, ...typeEntries.map(([, c]) => c));

  const colorEntries = Object.entries(rawColorCounts);
  const maxColorCount = Math.max(1, ...colorEntries.map(([, c]) => c));

  const directionEntries = buildRecentCounts(events, "direction");
  const lineEntries = buildRecentCounts(events, "crossing_line");
  const maxDirCount = Math.max(1, ...directionEntries.map(([, c]) => c));

  return (
    <aside className="analytics-sidebar">
      <div className="card kpi-card">
        <span className="card-kicker">PostgreSQL Total</span>
        <p className="metric-value tabular-num">{totalEvents}</p>
        <span className="metric-caption">
          Recorded line-crossing events in <code>vehicle_events</code>
        </span>
      </div>

      <div className="card">
        <h3>Vehicle Type Breakdown</h3>
        <ul className="metric-bar-list">
          {typeEntries.map(([label, count]) => (
            <BarRow
              key={label}
              label={label}
              count={count}
              maxCount={maxTypeCount}
            />
          ))}
        </ul>
      </div>

      <div className="card">
        <h3>Vehicle Colour Analytics</h3>
        {colorEntries.length === 0 ? (
          <p className="empty-text">No colour detections recorded yet.</p>
        ) : (
          <ul className="metric-bar-list">
            {colorEntries.map(([label, count]) => (
              <BarRow
                key={label}
                label={label}
                count={count}
                maxCount={maxColorCount}
                swatch={COLOR_SWATCHES[label.toLowerCase()] || COLOR_SWATCHES.unknown}
              />
            ))}
          </ul>
        )}
      </div>

      <div className="card">
        <div className="card-header-inline">
          <h3>Line Crossing &amp; Direction</h3>
          <span className="metric-caption">
            From {events?.length ?? 0} loaded rows
          </span>
        </div>
        {directionEntries.length === 0 && lineEntries.length === 0 ? (
          <p className="empty-text">No line-crossing events loaded yet.</p>
        ) : (
          <div className="crossing-split">
            <div>
              <p className="mini-heading">Direction</p>
              <ul className="metric-bar-list">
                {directionEntries.map(([label, count]) => (
                  <BarRow
                    key={label}
                    label={label}
                    count={count}
                    maxCount={maxDirCount}
                  />
                ))}
              </ul>
            </div>
            <div>
              <p className="mini-heading">Crossing Lines</p>
              <ul className="compact-list">
                {lineEntries.map(([label, count]) => (
                  <li key={label} className="compact-item">
                    <span>{label}</span>
                    <strong className="tabular-num">{count}</strong>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
