"use client";

import { useTrackingStore } from "../store/useTrackingStore";

export function GatewayPanel() {
  const gateways = useTrackingStore((s) => s.gateways);
  const online = gateways.filter((g) => g.status === "online").length;
  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-lg font-semibold">Gateways</h2>
        <div className="text-xs text-slate-400">
          {online}/{gateways.length} online
        </div>
      </div>
      <div className="space-y-2">
        {gateways.map((g) => (
          <div key={g.gateway_id} className="border border-slate-700 rounded p-2">
            <div className="flex items-center justify-between">
              <div className="text-sm font-medium">{g.gateway_id}</div>
              <div className={`text-xs ${g.status === "online" ? "text-emerald-300" : "text-rose-300"}`}>
                {g.status}
              </div>
            </div>
            <div className="text-xs text-slate-400">{g.zone}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

