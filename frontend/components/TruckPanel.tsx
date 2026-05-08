"use client";

import { useTrackingStore } from "../store/useTrackingStore";

export function TruckPanel() {
  const trucks = useTrackingStore((s) => s.trucks);
  const select = useTrackingStore((s) => s.selectAsset);
  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-lg font-semibold">Trucks</h2>
        <div className="text-xs text-slate-400">{trucks.length} total</div>
      </div>
      <div className="space-y-2">
        {trucks.slice(0, 12).map((t) => (
          <button
            key={t.truck_id}
            onClick={() => select({ kind: "truck", id: t.truck_id })}
            className="w-full text-left border border-slate-700 hover:border-slate-500 rounded p-2"
          >
            <div className="flex items-center justify-between">
              <div className="text-sm font-medium">{t.truck_id}</div>
              <div className="text-xs text-slate-400">{t.current_status}</div>
            </div>
            <div className="text-xs text-slate-300">{t.plate_number}</div>
            <div className="text-xs text-slate-500">{t.assigned_zone || "-"}</div>
          </button>
        ))}
      </div>
    </div>
  );
}

