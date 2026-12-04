function formatTimestamp(value) {
  if (!value) return "-";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString();
}

export default function EventsTable({
  events,
  filters,
  onFilterChange,
  onClearFilters,
  onPageChange,
  isLoading,
  error,
}) {
  const limit = filters.limit ?? 25;
  const offset = filters.offset ?? 0;
  const hasActiveFilters = Boolean(
    filters.vehicleType ||
      filters.vehicleColor ||
      filters.eventType ||
      filters.direction
  );

  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <h2>Recent Detection Events</h2>
          <p className="metric-caption">
            Ordered by <code>detected_at</code> descending &middot; Showing{" "}
            {events.length} rows
          </p>
        </div>

        {hasActiveFilters && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onClearFilters}
          >
            Clear Filters
          </button>
        )}
      </div>

      <div className="filters-row">
        <select
          aria-label="Filter by vehicle type"
          value={filters.vehicleType}
          onChange={(e) => onFilterChange("vehicleType", e.target.value)}
        >
          <option value="">All vehicle types</option>
          <option value="car">Car</option>
          <option value="motorcycle">Motorcycle</option>
          <option value="bus">Bus</option>
          <option value="truck">Truck</option>
        </select>
        <input
          type="text"
          placeholder="Color (e.g. white, red)"
          value={filters.vehicleColor}
          onChange={(e) => onFilterChange("vehicleColor", e.target.value)}
        />
        <input
          type="text"
          placeholder="Event type (e.g. line_crossing)"
          value={filters.eventType}
          onChange={(e) => onFilterChange("eventType", e.target.value)}
        />
        <input
          type="text"
          placeholder="Direction (inbound / outbound)"
          value={filters.direction}
          onChange={(e) => onFilterChange("direction", e.target.value)}
        />
      </div>

      {error ? (
        <p className="notice-error">Unable to load events: {error}</p>
      ) : isLoading && events.length === 0 ? (
        <p className="empty-text">Loading vehicle events...</p>
      ) : events.length === 0 ? (
        <p className="empty-text">
          No vehicle detection events matched the current query. Real events will
          appear here as detections are written to PostgreSQL.
        </p>
      ) : (
        <div className="table-scroll">
          <table className="events-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Track ID</th>
                <th>Vehicle Type</th>
                <th>Colour</th>
                <th>Direction</th>
                <th>Event Type</th>
                <th>Confidence</th>
                <th>Crossing Line</th>
                <th>Detected At</th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id}>
                  <td className="tabular-num">{event.id}</td>
                  <td className="tabular-num">{event.vehicle_id ?? "-"}</td>
                  <td className="capitalize">{event.vehicle_type ?? "-"}</td>
                  <td className="capitalize">{event.vehicle_color ?? "-"}</td>
                  <td>
                    {event.direction ? (
                      <span className="pill-tag capitalize">
                        {event.direction}
                      </span>
                    ) : (
                      "-"
                    )}
                  </td>
                  <td>{event.event_type ?? "-"}</td>
                  <td className="tabular-num">
                    {typeof event.confidence === "number"
                      ? `${(event.confidence * 100).toFixed(1)}%`
                      : "-"}
                  </td>
                  <td>{event.crossing_line ?? "-"}</td>
                  <td className="tabular-num">
                    {formatTimestamp(event.detected_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="pagination-row">
        <button
          type="button"
          className="btn btn-secondary"
          disabled={offset === 0 || isLoading}
          onClick={() => onPageChange(Math.max(0, offset - limit))}
        >
          Previous
        </button>
        <span className="metric-caption tabular-num">
          Offset: {offset} &middot; Page size: {limit}
        </span>
        <button
          type="button"
          className="btn btn-secondary"
          disabled={events.length < limit || isLoading}
          onClick={() => onPageChange(offset + limit)}
        >
          Next
        </button>
      </div>
    </section>
  );
}
