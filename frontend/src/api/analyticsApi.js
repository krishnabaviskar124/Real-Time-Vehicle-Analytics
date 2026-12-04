const rawApiBase =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const API_BASE_URL = rawApiBase.replace(/\/+$/, "");
export const HLS_STREAM_URL =
  import.meta.env.VITE_HLS_STREAM_URL ||
  "http://127.0.0.1:8888/traffic/index.m3u8";
export const ANNOTATED_HLS_STREAM_URL =
  import.meta.env.VITE_ANNOTATED_HLS_STREAM_URL ||
  "http://127.0.0.1:8888/traffic_annotated/index.m3u8";

async function requestJson(path, queryParams = {}, signal) {
  const url = new URL(`${API_BASE_URL}${path}`);

  Object.entries(queryParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== "") {
      url.searchParams.set(key, String(value).trim());
    }
  });

  const response = await fetch(url.toString(), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });

  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json()
    : null;

  if (!response.ok) {
    const message =
      (data && data.detail) || `Request failed with status ${response.status}`;
    throw new Error(message);
  }

  return data;
}

export function fetchApiHealth(signal) {
  return requestJson("/api/health", {}, signal);
}

export function fetchDbHealth(signal) {
  return requestJson("/api/health/db", {}, signal);
}

export function fetchInferenceStatus(signal) {
  return requestJson("/api/inference/status", {}, signal);
}

export function fetchAnalyticsSummary(signal) {
  return requestJson("/api/analytics/summary", {}, signal);
}

export function fetchVehicleEvents(filters = {}, signal) {
  return requestJson(
    "/api/events",
    {
      limit: filters.limit ?? 50,
      offset: filters.offset ?? 0,
      vehicle_type: filters.vehicleType,
      vehicle_color: filters.vehicleColor,
      event_type: filters.eventType,
      direction: filters.direction,
    },
    signal
  );
}
