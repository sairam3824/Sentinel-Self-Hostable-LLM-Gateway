"use client";

import { useEffect, useState } from "react";
import MetricCard from "./components/MetricCard";
import RequestsChart from "./components/RequestsChart";
import SpendChart from "./components/SpendChart";
import CacheChart from "./components/CacheChart";

const BASE = "/api/sentinel";

async function fetchJSON(path: string) {
  const r = await fetch(BASE + path);
  if (!r.ok) throw new Error(`${r.status} ${path}`);
  return r.json();
}

export default function Dashboard() {
  const [usage, setUsage] = useState<any>(null);
  const [ts, setTs] = useState<any[]>([]);
  const [hours, setHours] = useState(24);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      fetchJSON(`/admin/usage?hours=${hours}`),
      fetchJSON(`/admin/timeseries?hours=${hours}&bucket_minutes=15`),
    ])
      .then(([u, t]) => { setUsage(u); setTs(t); })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [hours]);

  const p50 = ts.length
    ? ts.map((d) => d.avg_latency_ms).sort((a, b) => a - b)[Math.floor(ts.length * 0.5)] ?? 0
    : 0;
  const p95 = ts.length
    ? ts.map((d) => d.avg_latency_ms).sort((a, b) => a - b)[Math.floor(ts.length * 0.95)] ?? 0
    : 0;

  return (
    <main style={{ maxWidth: 1200, margin: "0 auto", padding: "32px 24px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 32 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, fontWeight: 700, color: "#f1f5f9" }}>Sentinel</h1>
          <p style={{ margin: "4px 0 0", fontSize: 13, color: "#64748b" }}>LLM Gateway Dashboard</p>
        </div>
        <select
          value={hours}
          onChange={(e) => setHours(+e.target.value)}
          style={{ background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155", borderRadius: 6, padding: "6px 12px", fontSize: 13 }}
        >
          <option value={1}>Last 1h</option>
          <option value={6}>Last 6h</option>
          <option value={24}>Last 24h</option>
          <option value={168}>Last 7d</option>
        </select>
      </div>

      {error && (
        <div style={{ background: "#450a0a", border: "1px solid #b91c1c", borderRadius: 8, padding: "12px 16px", marginBottom: 24, color: "#fca5a5", fontSize: 13 }}>
          Could not reach Sentinel gateway: {error}
        </div>
      )}

      {loading ? (
        <div style={{ color: "#64748b", textAlign: "center", padding: 80 }}>Loading...</div>
      ) : usage && (
        <>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginBottom: 32 }}>
            <MetricCard label="Total Requests" value={usage.total_requests.toLocaleString()} sub={`last ${hours}h`} />
            <MetricCard label="Total Spend" value={`$${usage.total_cost_usd.toFixed(4)}`} sub="USD" />
            <MetricCard label="Cache Hit Rate" value={`${(usage.cache_hit_rate * 100).toFixed(1)}%`} />
            <MetricCard label="p50 Latency" value={`${Math.round(p50)}ms`} />
            <MetricCard label="p95 Latency" value={`${Math.round(p95)}ms`} />
          </div>

          <section style={{ marginBottom: 32 }}>
            <h2 style={{ fontSize: 15, fontWeight: 600, color: "#94a3b8", marginBottom: 12 }}>Requests over time</h2>
            <div style={{ background: "#1e293b", borderRadius: 8, padding: "16px 8px" }}>
              <RequestsChart data={ts} />
            </div>
          </section>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24, marginBottom: 32 }}>
            <section>
              <h2 style={{ fontSize: 15, fontWeight: 600, color: "#94a3b8", marginBottom: 12 }}>Spend by model</h2>
              <div style={{ background: "#1e293b", borderRadius: 8, padding: "16px 8px" }}>
                <SpendChart data={usage.breakdown} />
              </div>
            </section>
            <section>
              <h2 style={{ fontSize: 15, fontWeight: 600, color: "#94a3b8", marginBottom: 12 }}>Cache hit rate</h2>
              <div style={{ background: "#1e293b", borderRadius: 8, padding: "16px 8px" }}>
                <CacheChart data={ts} />
              </div>
            </section>
          </div>

          <section>
            <h2 style={{ fontSize: 15, fontWeight: 600, color: "#94a3b8", marginBottom: 12 }}>Usage breakdown</h2>
            <div style={{ background: "#1e293b", borderRadius: 8, overflow: "hidden" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr style={{ background: "#0f172a" }}>
                    {["Key", "Model", "Requests", "Prompt tokens", "Completion tokens", "Cost (USD)", "Cache hits", "Errors"].map((h) => (
                      <th key={h} style={{ padding: "10px 16px", textAlign: "left", color: "#64748b", fontWeight: 600, whiteSpace: "nowrap" }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {usage.breakdown.map((row: any, i: number) => (
                    <tr key={i} style={{ borderTop: "1px solid #0f172a" }}>
                      <td style={{ padding: "10px 16px", color: "#94a3b8" }}>{row.virtual_key_name}</td>
                      <td style={{ padding: "10px 16px", color: "#e2e8f0", fontFamily: "monospace" }}>{row.served_model}</td>
                      <td style={{ padding: "10px 16px" }}>{row.requests.toLocaleString()}</td>
                      <td style={{ padding: "10px 16px" }}>{(row.prompt_tokens ?? 0).toLocaleString()}</td>
                      <td style={{ padding: "10px 16px" }}>{(row.completion_tokens ?? 0).toLocaleString()}</td>
                      <td style={{ padding: "10px 16px", color: "#6366f1" }}>${(row.cost_usd ?? 0).toFixed(4)}</td>
                      <td style={{ padding: "10px 16px", color: "#10b981" }}>{row.cache_hits}</td>
                      <td style={{ padding: "10px 16px", color: row.errors > 0 ? "#f43f5e" : "#64748b" }}>{row.errors}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </main>
  );
}
