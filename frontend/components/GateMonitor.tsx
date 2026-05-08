"use client";

import { useTrackingStore } from "../store/useTrackingStore";

export function GateMonitor() {
  const events = useTrackingStore((s) => s.gateEvents);
  const inside = useTrackingStore((s) => s.trucks.filter((t) => t.current_status === "inside").length);
  const outside = useTrackingStore((s) => s.trucks.filter((t) => t.current_status === "outside").length);

  return (
    <div className="bg-panel rounded-xl p-4 border border-slate-800 h-full">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-lg font-semibold">Gate monitor</h2>
        <div className="text-xs text-slate-400">
          In: {inside} · Out: {outside}
        </div>
      </div>
      <div className="space-y-2 max-h-36 overflow-y-auto">
        {events.length === 0 ? (
          <div className="text-sm text-slate-500">Waiting for gate events…</div>
        ) : (
          events.slice(0, 12).map((e, i) => (
            <div key={i} className="text-xs border border-slate-800 rounded p-2">
              <span className="text-cyan-300 uppercase">{e.event}</span>
              {e.truck_id ? <span className="text-slate-300 ml-2">{e.truck_id}</span> : null}
              {e.plate_number ? <span className="text-slate-500 ml-2">{e.plate_number}</span> : null}
              {e.trip_duration_s != null ? (
                <span className="text-slate-500 ml-2">{Math.round(e.trip_duration_s)}s</span>
              ) : null}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
