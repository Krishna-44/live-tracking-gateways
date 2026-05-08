"use client";

import { useState } from "react";

import { useTrackingStore } from "../store/useTrackingStore";

export function HeatmapPanel() {
  const heatmap = useTrackingStore((s) => s.heatmap);
  const fetchHeatmap = useTrackingStore((s) => s.fetchHeatmap);
  const [since, setSince] = useState(60);

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-lg font-semibold">Heatmap</h2>
        <button
          className="text-xs px-2 py-1 rounded border border-slate-600 hover:border-slate-400"
          onClick={() => fetchHeatmap(since)}
        >
          Refresh
        </button>
      </div>
      <div className="flex items-center gap-2">
        <div className="text-xs text-slate-400">Window</div>
        <select
          className="bg-slate-900 border border-slate-700 rounded px-2 py-1 text-xs"
          value={since}
          onChange={(e) => setSince(Number(e.target.value))}
        >
          <option value={15}>15m</option>
          <option value={60}>1h</option>
          <option value={120}>2h</option>
          <option value={360}>6h</option>
        </select>
      </div>
      <div className="text-xs text-slate-500 mt-2">
        {heatmap ? `Bins: ${heatmap.bins.x}×${heatmap.bins.y}` : "Not loaded"}
      </div>
    </div>
  );
}

