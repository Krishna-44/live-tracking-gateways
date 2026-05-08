"use client";

import { useTrackingStore } from "../store/useTrackingStore";

export function AlertsPanel() {
  const alerts = useTrackingStore((s) => s.alerts);
  const ack = useTrackingStore((s) => s.ackAlert);
  return (
    <div>
      <h2 className="text-lg font-semibold mb-3">Alerts</h2>
      <div className="space-y-2">
        {alerts.map((a) => (
          <div
            key={a.id}
            className={`border rounded p-2 flex items-start justify-between gap-3 ${
              a.acknowledged ? "border-slate-800 opacity-60" : "border-slate-700"
            }`}
          >
            <div className="min-w-0">
              <div className="text-xs text-cyan-300">
                {a.severity.toUpperCase()} • {a.alert_type}
                {a.acknowledged ? <span className="ml-2 text-emerald-400">ACK</span> : null}
              </div>
              <div className="text-sm">{a.message}</div>
            </div>
            <button
              type="button"
              disabled={!!a.acknowledged}
              className="text-xs px-2 py-1 rounded border border-slate-600 hover:border-slate-400 disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
              onClick={() => ack(a.id)}
            >
              Ack
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

