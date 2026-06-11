"use client";

import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip } from "recharts";

interface Props {
  data: Array<{ bucket: string; requests: number; cache_hits: number }>;
}

export default function CacheChart({ data }: Props) {
  const withRate = data.map((d) => ({
    ...d,
    hit_rate: d.requests > 0 ? +(d.cache_hits / d.requests * 100).toFixed(1) : 0,
  }));
  const fmt = (b: string) => b.slice(11, 16);
  return (
    <ResponsiveContainer width="100%" height={200}>
      <LineChart data={withRate} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="bucket" tickFormatter={fmt} stroke="#475569" tick={{ fill: "#94a3b8", fontSize: 11 }} />
        <YAxis stroke="#475569" tick={{ fill: "#94a3b8", fontSize: 11 }} tickFormatter={(v) => `${v}%`} domain={[0, 100]} />
        <Tooltip
          formatter={(v: number) => [`${v}%`, "Cache hit rate"]}
          contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 6 }}
          labelStyle={{ color: "#94a3b8" }}
        />
        <Line type="monotone" dataKey="hit_rate" stroke="#10b981" strokeWidth={2} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}
