"use client";

import { useEffect, useMemo, useState } from "react";

import { API_URL } from "../services/api";
import { useTrackingStore } from "../store/useTrackingStore";

export function CameraPanel() {
  const feed = useTrackingStore((s) => s.cameraFeed);
  const detections = useTrackingStore((s) => s.cameraDetections);
  const cameraList = useTrackingStore((s) => s.cameraList);
  const active = useTrackingStore((s) => s.activeCameraChannel);
  const setActive = useTrackingStore((s) => s.setActiveCamera);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const t = setInterval(() => setTick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);

  const channels = useMemo(() => {
    if (cameraList.length > 0) return cameraList.map((c) => c.channel);
    const fromDetections = detections.map((d) => d.channel);
    const fromFeed = feed?.channel ? [String(feed.channel)] : [];
    return Array.from(new Set([...fromDetections, ...fromFeed])).filter(Boolean);
  }, [cameraList, detections, feed]);

  const channel = active || channels[0] || null;
  const lastDetection = detections.find((d) => d.channel === channel);
  const snapshotUrl = channel ? `${API_URL}/camera/${encodeURIComponent(channel)}/snapshot?t=${tick}` : null;

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-lg font-semibold">Cameras</h2>
        <select
          value={channel ?? ""}
          onChange={(e) => setActive(e.target.value || null)}
          className="bg-slate-900 border border-slate-700 rounded px-2 py-1 text-xs"
        >
          {channels.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
          {channels.length === 0 ? <option value="">no cameras</option> : null}
        </select>
      </div>

      <div className="relative aspect-video w-full overflow-hidden rounded border border-slate-700 bg-slate-950">
        {snapshotUrl ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            key={channel ?? undefined}
            src={snapshotUrl}
            alt={`Live ${channel ?? "camera"} feed`}
            className="h-full w-full object-cover opacity-90"
            onError={(e) => {
              (e.currentTarget as HTMLImageElement).style.display = "none";
            }}
          />
        ) : null}
        <div className="absolute inset-0 grid place-items-center text-[11px] text-slate-500">
          {snapshotUrl ? "" : "Standby — RTSP not configured"}
        </div>
        {lastDetection ? (
          <div className="absolute left-2 top-2 rounded bg-emerald-500/15 border border-emerald-500/40 px-2 py-1 text-[10px] text-emerald-200">
            {lastDetection.tag_family ?? "tag"} #{lastDetection.tag_id ?? "?"} ·{" "}
            {lastDetection.cart_id ?? "unmapped"}
          </div>
        ) : null}
        {feed ? (
          <div className="absolute right-2 top-2 rounded bg-slate-950/80 border border-slate-700 px-2 py-1 text-[10px] text-slate-300">
            {String(feed.status ?? "—")}
          </div>
        ) : null}
      </div>

      <div className="mt-2 max-h-24 overflow-y-auto space-y-1">
        {detections.slice(0, 6).map((d, i) => (
          <div key={`${d.channel}-${i}`} className="text-[11px] text-slate-400 flex items-center gap-2">
            <span className="text-cyan-300">{d.channel}</span>
            <span>{d.tag_family ?? "tag"} #{d.tag_id}</span>
            <span className="text-slate-500">
              ({d.x?.toFixed(1)}, {d.y?.toFixed(1)})
            </span>
            <span className="text-slate-500">conf {d.confidence?.toFixed(2)}</span>
          </div>
        ))}
        {detections.length === 0 ? (
          <div className="text-[11px] text-slate-500">No detections yet — fusion idle.</div>
        ) : null}
      </div>
    </div>
  );
}
