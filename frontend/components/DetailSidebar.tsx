"use client";

import { useTrackingStore } from "../store/useTrackingStore";

export function DetailSidebar() {
  const selected = useTrackingStore((s) => s.selected);
  const carts = useTrackingStore((s) => s.carts);
  const trucks = useTrackingStore((s) => s.trucks);

  if (!selected) {
    return (
      <div className="bg-panel rounded-xl p-4 border border-slate-800">
        <h2 className="text-lg font-semibold mb-2">Asset details</h2>
        <p className="text-sm text-slate-400">Click a cart (circle) or truck (square) on the map.</p>
      </div>
    );
  }

  if (selected.kind === "cart") {
    const c = carts.find((x) => x.cart_id === selected.id);
    if (!c) return null;
    return (
      <div className="bg-panel rounded-xl p-4 border border-slate-800">
        <h2 className="text-lg font-semibold mb-2">Cart</h2>
        <dl className="text-sm space-y-1">
          <div className="flex justify-between gap-2">
            <dt className="text-slate-500">ID</dt>
            <dd>{c.cart_id}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-slate-500">Beacon</dt>
            <dd>{c.beacon_id ?? "—"}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-slate-500">Zone</dt>
            <dd>{c.current_zone ?? "—"}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-slate-500">Position</dt>
            <dd>
              {c.x?.toFixed(2)}, {c.y?.toFixed(2)}
            </dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-slate-500">Speed</dt>
            <dd>{c.speed?.toFixed(2) ?? "—"}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-slate-500">Confidence</dt>
            <dd>{c.confidence_score?.toFixed(3) ?? "—"}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-slate-500">Gateway</dt>
            <dd>{c.gateway_assignment ?? "—"}</dd>
          </div>
        </dl>
      </div>
    );
  }

  const t = trucks.find((x) => x.truck_id === selected.id);
  if (!t) return null;
  return (
    <div className="bg-panel rounded-xl p-4 border border-slate-800">
      <h2 className="text-lg font-semibold mb-2">Truck</h2>
      <dl className="text-sm space-y-1">
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">ID</dt>
          <dd>{t.truck_id}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Plate</dt>
          <dd>{t.plate_number}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Driver</dt>
          <dd className="truncate max-w-[140px]">{t.driver_name ?? "—"}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Cargo</dt>
          <dd className="truncate max-w-[140px]">{t.cargo_type ?? "—"}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Status</dt>
          <dd>{t.current_status}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Zone</dt>
          <dd>{t.assigned_zone ?? "—"}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Trip (s)</dt>
          <dd>{t.trip_duration?.toFixed(0) ?? "—"}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Entry</dt>
          <dd className="text-xs">{t.entry_time ?? "—"}</dd>
        </div>
        <div className="flex justify-between gap-2">
          <dt className="text-slate-500">Exit</dt>
          <dd className="text-xs">{t.exit_time ?? "—"}</dd>
        </div>
      </dl>
    </div>
  );
}
