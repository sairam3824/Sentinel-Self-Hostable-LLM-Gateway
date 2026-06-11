"use client";

interface MetricCardProps {
  label: string;
  value: string | number;
  sub?: string;
}

export default function MetricCard({ label, value, sub }: MetricCardProps) {
  return (
    <div style={{
      background: "#1e293b",
      borderRadius: 8,
      padding: "20px 24px",
      minWidth: 160,
      flex: "1 1 160px",
    }}>
      <div style={{ fontSize: 13, color: "#94a3b8", marginBottom: 6 }}>{label}</div>
      <div style={{ fontSize: 28, fontWeight: 700, color: "#f1f5f9" }}>{value}</div>
      {sub && <div style={{ fontSize: 12, color: "#64748b", marginTop: 4 }}>{sub}</div>}
    </div>
  );
}
