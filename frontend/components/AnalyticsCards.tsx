"use client";

import {
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useTrackingStore } from "../store/useTrackingStore";

const CHART_KEYS = [
  "throughput",
  "active_carts",
  "confidence_avg",
  "signal_quality_avg",
] as const;

export function AnalyticsCards() {
  const analytics = useTrackingStore((s) => s.analytics);
  const history = useTrackingStore((s) => s.analyticsHistory);

  const chartData = history.map((row, i) => ({
    i,
    ...Object.fromEntries(CHART_KEYS.map((k) => [k, typeof row[k] === "number" ? row[k] : null])),
  }));

  return (
    <div>
      <h2 className="text-lg font-semibold mb-3">Analytics</h2>
      <div className="h-40 mb-4">
        {chartData.length > 1 ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <XAxis dataKey="i" hide />
              <YAxis hide domain={["auto", "auto"]} />
              <Tooltip
                contentStyle={{ background: "#0f172a", border: "1px solid #334155" }}
                labelStyle={{ color: "#94a3b8" }}
              />
              <Legend />
              <Line type="monotone" dataKey="throughput" stroke="#22d3ee" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="active_carts" stroke="#a78bfa" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="confidence_avg" stroke="#34d399" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="signal_quality_avg" stroke="#fbbf24" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="text-xs text-slate-500 h-full flex items-center justify-center">
            Collecting time series…
          </div>
        )}
      </div>
      <div className="grid grid-cols-2 gap-2 max-h-48 overflow-y-auto">
        {Object.entries(analytics).map(([k, v]) => (
          <div key={k} className="rounded bg-slate-900 border border-slate-700 p-3">
            <div className="text-xs text-slate-400 truncate">{k}</div>
            <div className="text-xl font-bold">{String(v)}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
