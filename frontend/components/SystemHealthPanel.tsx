"use client";

import { useEffect, useState } from "react";

import { API_URL } from "../services/api";
import { useTrackingStore } from "../store/useTrackingStore";

export function SystemHealthPanel() {
  const live = useTrackingStore((s) => s.systemHealthLive);
  const [polled, setPolled] = useState<{ status: string; ws_clients: number } | null>(null);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const res = await fetch(`${API_URL}/system-health`);
        const json = await res.json();
        if (alive) setPolled(json);
      } catch {
        if (alive) setPolled(null);
      }
    };
    tick();
    const t = setInterval(tick, 5000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  const status = (live?.status as string | undefined) ?? polled?.status ?? "unknown";
  const ws = (live?.ws_clients as number | undefined) ?? polled?.ws_clients ?? "-";
  const cpu = live?.cpu != null ? `${live.cpu}%` : "—";
  const mem = live?.memory != null ? `${live.memory}%` : "—";
  const carts = live?.active_carts != null ? String(live.active_carts) : "—";

  return (
    <div>
      <h2 className="text-lg font-semibold mb-2">System health</h2>
      <div className="space-y-1 text-xs text-slate-400">
        <div>
          Status: <span className="text-slate-200">{status}</span> • WS: <span className="text-slate-200">{ws}</span>
        </div>
        <div>
          CPU: <span className="text-slate-200">{cpu}</span> • RAM: <span className="text-slate-200">{mem}</span>
        </div>
        <div>
          Active carts (telemetry): <span className="text-slate-200">{carts}</span>
        </div>
      </div>
    </div>
  );
}

