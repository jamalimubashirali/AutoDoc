import { useEffect, useState } from "react";
import { Bot } from "lucide-react";
import { StatsOverview } from "./components/StatsOverview";
import { LiveActivityFeed } from "./components/LiveActivityFeed";
import { AuditTable } from "./components/AuditTable";
import type { AuditEntry, StatsData } from "./types";

const API_BASE = "http://localhost:8000/api";

function App() {
  const [stats, setStats] = useState<StatsData | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [liveEvents, setLiveEvents] = useState<AuditEntry[]>([]);
  const [connected, setConnected] = useState(false);

  // Initial load
  useEffect(() => {
    fetch(`${API_BASE}/stats`)
      .then((r) => r.json())
      .then(setStats)
      .catch(console.error);
    fetch(`${API_BASE}/audit?limit=20`)
      .then((r) => r.json())
      .then((logs) => {
        setAuditLogs(logs);
        setLiveEvents(logs.slice(0, 5)); // Seed live feed with recent logs
      })
      .catch(console.error);
  }, []);

  // SSE Connection
  useEffect(() => {
    const sse = new EventSource(`${API_BASE}/events`);

    sse.onopen = () => setConnected(true);
    sse.onerror = () => setConnected(false);

    sse.onmessage = (e) => {
      const newEvent: AuditEntry = JSON.parse(e.data);

      setLiveEvents((prev) => [newEvent, ...prev].slice(0, 50));
      setAuditLogs((prev) => {
        // Only add to audit logs if it's a completed cycle (has PR or error or explicitly no impact)
        if (
          newEvent.pr_url ||
          newEvent.error ||
          newEvent.doc_impact === false
        ) {
          return [newEvent, ...prev].slice(0, 50);
        }
        return prev;
      });

      // Refresh stats on new events
      fetch(`${API_BASE}/stats`)
        .then((r) => r.json())
        .then(setStats)
        .catch(console.error);
    };

    return () => sse.close();
  }, []);

  return (
    <div className="min-h-screen bg-slate-900 text-slate-200 selection:bg-emerald-500/30 font-sans p-6 lg:p-12">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <header className="flex justify-between items-center mb-10 pb-6 border-b border-slate-800">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-emerald-500/20 rounded-xl flex items-center justify-center border border-emerald-500/50 shadow-[0_0_15px_rgba(16,185,129,0.2)]">
              <Bot className="w-6 h-6 text-emerald-400" />
            </div>
            <div>
              <h1 className="text-2xl font-bold bg-gradient-to-r from-slate-100 to-slate-400 bg-clip-text text-transparent">
                AutoDoc Agent
              </h1>
              <p className="text-sm text-slate-500">
                Autonomous Documentation Intelligence
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-sm bg-slate-800/50 px-4 py-2 rounded-full border border-slate-700/50">
            <div
              className={`w-2 h-2 rounded-full ${connected ? "bg-emerald-500 animate-pulse" : "bg-rose-500"}`}
            />
            <span className={connected ? "text-slate-300" : "text-rose-400"}>
              {connected ? "Live Sync Active" : "Disconnected"}
            </span>
          </div>
        </header>

        {/* Dashboard Content */}
        <StatsOverview stats={stats} />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2">
            <AuditTable entries={auditLogs} />
          </div>
          <div>
            <LiveActivityFeed events={liveEvents} />
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
