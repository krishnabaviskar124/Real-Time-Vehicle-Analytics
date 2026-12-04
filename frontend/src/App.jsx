import { useCallback, useEffect, useState } from "react";
import {
  fetchAnalyticsSummary,
  fetchApiHealth,
  fetchDbHealth,
  fetchInferenceStatus,
  fetchVehicleEvents,
} from "./api/analyticsApi";
import StatusHeader from "./components/StatusHeader";
import SummaryCards from "./components/SummaryCards";
import LiveStreamPlayer from "./components/LiveStreamPlayer";
import EventsTable from "./components/EventsTable";
import "./App.css";

const INITIAL_FILTERS = {
  limit: 25,
  offset: 0,
  vehicleType: "",
  vehicleColor: "",
  eventType: "",
  direction: "",
};

export default function App() {
  const [apiHealth, setApiHealth] = useState(null);
  const [dbHealth, setDbHealth] = useState(null);
  const [streamStatus, setStreamStatus] = useState("connecting");
  const [feedMode, setFeedMode] = useState("raw");
  const [inferenceStatus, setInferenceStatus] = useState(null);
  const [summary, setSummary] = useState(null);
  const [summaryError, setSummaryError] = useState("");
  const [events, setEvents] = useState([]);
  const [eventsError, setEventsError] = useState("");
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [isLoading, setIsLoading] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const loadDashboardData = useCallback(
    async (signal) => {
      setIsLoading(true);

      const [apiRes, dbRes, infRes, summaryRes, eventsRes] =
        await Promise.allSettled([
          fetchApiHealth(signal),
          fetchDbHealth(signal),
          fetchInferenceStatus(signal),
          fetchAnalyticsSummary(signal),
          fetchVehicleEvents(filters, signal),
        ]);

      if (signal?.aborted) return;

      setApiHealth(apiRes.status === "fulfilled" ? apiRes.value : null);
      setDbHealth(dbRes.status === "fulfilled" ? dbRes.value : null);
      setInferenceStatus(infRes.status === "fulfilled" ? infRes.value : null);

      if (summaryRes.status === "fulfilled") {
        setSummary(summaryRes.value);
        setSummaryError("");
      } else {
        setSummaryError(summaryRes.reason?.message || "Failed to fetch summary");
      }

      if (eventsRes.status === "fulfilled") {
        setEvents(eventsRes.value?.events || []);
        setEventsError("");
      } else {
        setEventsError(eventsRes.reason?.message || "Failed to fetch events");
      }

      setLastUpdated(new Date());
      setIsLoading(false);
    },
    [filters]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadDashboardData(controller.signal);
    return () => controller.abort();
  }, [loadDashboardData]);

  // Keep inference heartbeat indicator fresh even if table auto-refresh is off
  useEffect(() => {
    const intervalId = setInterval(async () => {
      try {
        const status = await fetchInferenceStatus();
        setInferenceStatus(status);
      } catch {
        setInferenceStatus(null);
      }
    }, 5000);
    return () => clearInterval(intervalId);
  }, []);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const intervalId = setInterval(() => {
      loadDashboardData();
    }, 5000);
    return () => clearInterval(intervalId);
  }, [autoRefresh, loadDashboardData]);

  const handleFilterChange = (field, value) => {
    setFilters((prev) => ({
      ...prev,
      [field]: value,
      offset: 0,
    }));
  };

  const handleClearFilters = () => {
    setFilters(INITIAL_FILTERS);
  };

  const handlePageChange = (newOffset) => {
    setFilters((prev) => ({
      ...prev,
      offset: newOffset,
    }));
  };

  return (
    <div className="dashboard-container">
      <StatusHeader
        apiHealth={apiHealth}
        dbHealth={dbHealth}
        streamStatus={streamStatus}
        inferenceStatus={inferenceStatus}
        lastUpdated={lastUpdated}
        isLoading={isLoading}
        autoRefresh={autoRefresh}
        onToggleAutoRefresh={setAutoRefresh}
        onRefresh={() => loadDashboardData()}
      />

      <main className="dashboard-main">
        <div className="workspace-grid">
          <LiveStreamPlayer
            feedMode={feedMode}
            onFeedModeChange={setFeedMode}
            inferenceStatus={inferenceStatus}
            onStreamStatusChange={setStreamStatus}
          />
          <SummaryCards
            summary={summary}
            events={events}
            error={summaryError}
          />
        </div>

        <EventsTable
          events={events}
          filters={filters}
          onFilterChange={handleFilterChange}
          onClearFilters={handleClearFilters}
          onPageChange={handlePageChange}
          isLoading={isLoading}
          error={eventsError}
        />
      </main>
    </div>
  );
}
