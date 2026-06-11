"use client";

import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Cell,
} from "recharts";

interface BreakdownRow {
  virtual_key_name: string;
  served_model: string;
  cost_usd: number;
  requests: number;
}

interface Props {
  data: BreakdownRow[];
}

const COLORS = ["#6366f1", "#8b5cf6", "#a78bfa", "#c4b5fd", "#ddd6fe"];

export default function SpendChart({ data }: Props) {
  const byModel = Object.entries(
    data.reduce((acc: Record<string, number>, row) => {
      acc[row.served_model] = (acc[row.served_model] || 0) + row.cost_usd;
      return acc;
    }, {})
  ).map(([model, cost]) => ({ model, cost: +cost.toFixed(4) }))
    .sort((a, b) => b.cost - a.cost);

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={byModel} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="model" stroke="#475569" tick={{ fill: "#94a3b8", fontSize: 11 }} />
        <YAxis stroke="#475569" tick={{ fill: "#94a3b8", fontSize: 11 }} tickFormatter={(v) => `$${v}`} />
        <Tooltip
          formatter={(v: number) => [`$${v.toFixed(4)}`, "Cost"]}
          contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 6 }}
          labelStyle={{ color: "#94a3b8" }}
        />
        <Bar dataKey="cost" radius={[4, 4, 0, 0]}>
          {byModel.map((_, i) => (
            <Cell key={i} fill={COLORS[i % COLORS.length]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
