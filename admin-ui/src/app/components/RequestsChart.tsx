"use client";

import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
} from "recharts";

interface Props {
  data: Array<{ bucket: string; requests: number; errors: number; cache_hits: number }>;
}

export default function RequestsChart({ data }: Props) {
  const fmt = (b: string) => b.slice(11, 16);
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="gReq" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#6366f1" stopOpacity={0.4} />
            <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="gErr" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.4} />
            <stop offset="95%" stopColor="#f43f5e" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="bucket" tickFormatter={fmt} stroke="#475569" tick={{ fill: "#94a3b8", fontSize: 11 }} />
        <YAxis stroke="#475569" tick={{ fill: "#94a3b8", fontSize: 11 }} />
        <Tooltip
          contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 6 }}
          labelStyle={{ color: "#94a3b8" }}
        />
        <Legend />
        <Area type="monotone" dataKey="requests" stroke="#6366f1" fill="url(#gReq)" strokeWidth={2} />
        <Area type="monotone" dataKey="errors" stroke="#f43f5e" fill="url(#gErr)" strokeWidth={2} />
        <Area type="monotone" dataKey="cache_hits" stroke="#10b981" fill="none" strokeWidth={2} strokeDasharray="4 2" />
      </AreaChart>
    </ResponsiveContainer>
  );
}
