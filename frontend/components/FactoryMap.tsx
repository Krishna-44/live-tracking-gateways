"use client";

import { Circle, Layer, Line, Rect, Stage, Text } from "react-konva";
import { Fragment, useMemo, useRef, useState } from "react";

import { useTrackingStore } from "../store/useTrackingStore";

const zones = [
  { name: "Loading", x: 10, y: 10, w: 180, h: 100 },
  { name: "Machine Line A", x: 200, y: 10, w: 180, h: 100 },
  { name: "Machine Line B", x: 390, y: 10, w: 180, h: 100 },
  { name: "Packing", x: 10, y: 120, w: 180, h: 100 },
  { name: "Warehouse", x: 200, y: 120, w: 180, h: 100 },
  { name: "Dispatch", x: 390, y: 120, w: 180, h: 100 },
];

const machineRects: Array<{ x1: number; y1: number; x2: number; y2: number }> = [
  { x1: 24, y1: 4, x2: 30, y2: 9 },
  { x1: 32, y1: 4, x2: 38, y2: 9 },
  { x1: 44, y1: 4, x2: 50, y2: 9 },
  { x1: 52, y1: 4, x2: 58, y2: 9 },
  { x1: 3, y1: 24, x2: 18, y2: 28 },
  { x1: 22, y1: 24, x2: 28, y2: 28 },
  { x1: 32, y1: 24, x2: 38, y2: 28 },
  { x1: 22, y1: 32, x2: 38, y2: 36 },
];

export function FactoryMap() {
  const carts = useTrackingStore((s) => s.carts);
  const trucks = useTrackingStore((s) => s.trucks);
  const gateways = useTrackingStore((s) => s.gateways);
  const heatmap = useTrackingStore((s) => s.heatmap);
  const selected = useTrackingStore((s) => s.selected);
  const playback = useTrackingStore((s) => s.playback);
  const playbackIndex = useTrackingStore((s) => s.playbackIndex);
  const selectAsset = useTrackingStore((s) => s.selectAsset);
  const cameraDetections = useTrackingStore((s) => s.cameraDetections);

  const cameraHighlightedCarts = useMemo(() => {
    const now = Date.now() / 1000;
    const ids = new Set<string>();
    for (const d of cameraDetections) {
      if (!d.cart_id || !d.ts) continue;
      if (now - d.ts < 8) ids.add(d.cart_id);
    }
    return ids;
  }, [cameraDetections]);

  const [stageScale, setStageScale] = useState(1);
  const [stagePos, setStagePos] = useState({ x: 0, y: 0 });
  const containerRef = useRef<HTMLDivElement | null>(null);

  const sx = 10;
  const sy = 6.5;

  const playbackPoints = useMemo(() => {
    const pts = playback.slice(0, Math.max(0, playbackIndex + 1));
    const flat: number[] = [];
    for (const p of pts) flat.push(p.x * sx, p.y * sy);
    return flat;
  }, [playback, playbackIndex]);

  const heatRects = useMemo(() => {
    if (!heatmap) return [];
    const grid = heatmap.carts;
    const bx = heatmap.bins.x;
    const by = heatmap.bins.y;
    const cellW = (heatmap.bounds.x1 - heatmap.bounds.x0) / bx;
    const cellH = (heatmap.bounds.y1 - heatmap.bounds.y0) / by;
    let maxV = 1;
    for (const row of grid) for (const v of row) maxV = Math.max(maxV, v);
    const rects: { x: number; y: number; a: number }[] = [];
    for (let yi = 0; yi < by; yi++) {
      for (let xi = 0; xi < bx; xi++) {
        const v = grid[yi]?.[xi] ?? 0;
        if (v <= 0) continue;
        const a = Math.min(0.55, (v / maxV) * 0.55);
        rects.push({ x: (heatmap.bounds.x0 + xi * cellW) * sx, y: (heatmap.bounds.y0 + yi * cellH) * sy, a });
      }
    }
    return rects;
  }, [heatmap]);

  return (
    <div ref={containerRef} className="relative">
      <div className="absolute right-2 top-2 z-10 flex gap-2">
        <button
          className="text-xs px-2 py-1 rounded border border-slate-600 hover:border-slate-400 bg-slate-950/60"
          onClick={() => {
            const el = containerRef.current;
            if (!el) return;
            if (document.fullscreenElement) document.exitFullscreen();
            else el.requestFullscreen?.();
          }}
        >
          Fullscreen
        </button>
        <button
          className="text-xs px-2 py-1 rounded border border-slate-600 hover:border-slate-400 bg-slate-950/60"
          onClick={() => {
            setStageScale(1);
            setStagePos({ x: 0, y: 0 });
          }}
        >
          Reset
        </button>
      </div>
      <Stage
        width={620}
        height={260}
        draggable
        scaleX={stageScale}
        scaleY={stageScale}
        x={stagePos.x}
        y={stagePos.y}
        onDragEnd={(e) => setStagePos({ x: e.target.x(), y: e.target.y() })}
        onWheel={(e) => {
          e.evt.preventDefault();
          const delta = e.evt.deltaY;
          const next = Math.max(0.6, Math.min(2.4, stageScale * (delta > 0 ? 0.9 : 1.1)));
          setStageScale(next);
        }}
      >
        <Layer>
        {heatRects.map((r, idx) => (
          <Rect key={idx} x={r.x} y={r.y} width={sx} height={sy} fill={`rgba(34,211,238,${r.a})`} />
        ))}
        {zones.map((z) => (
          <Fragment key={z.name}>
            <Rect x={z.x} y={z.y} width={z.w} height={z.h} stroke="#334155" strokeWidth={2} />
            <Text text={z.name} x={z.x + 6} y={z.y + 6} fill="#94a3b8" fontSize={12} />
          </Fragment>
        ))}
        {machineRects.map((m, idx) => (
          <Rect
            key={`machine-${idx}`}
            x={m.x1 * sx}
            y={m.y1 * sy}
            width={(m.x2 - m.x1) * sx}
            height={(m.y2 - m.y1) * sy}
            fill="rgba(248,113,113,0.18)"
            stroke="rgba(248,113,113,0.55)"
            strokeWidth={1}
          />
        ))}
        {gateways.map((g) => {
          const range = (g.signal_range ?? 12) * ((sx + sy) / 2) * 0.38;
          const online = g.status === "online";
          return (
            <Fragment key={g.gateway_id}>
              <Circle
                x={g.x * sx}
                y={g.y * sy}
                radius={range}
                fill={online ? "rgba(52,211,153,0.1)" : "rgba(248,113,113,0.07)"}
                stroke={online ? "rgba(52,211,153,0.35)" : "rgba(248,113,113,0.25)"}
                strokeWidth={1}
              />
              <Circle x={g.x * sx} y={g.y * sy} radius={4} fill={online ? "#34d399" : "#f87171"} />
            </Fragment>
          );
        })}
        {carts.map((c) => {
          const camHit = cameraHighlightedCarts.has(c.cart_id);
          return (
            <Fragment key={c.cart_id}>
              {camHit ? (
                <Circle
                  x={c.x * sx}
                  y={c.y * sy}
                  radius={11}
                  stroke="#34d399"
                  strokeWidth={2}
                  opacity={0.85}
                  listening={false}
                />
              ) : null}
              <Circle
                x={c.x * sx}
                y={c.y * sy}
                radius={6}
                fill={selected?.kind === "cart" && selected.id === c.cart_id ? "#fbbf24" : "#22d3ee"}
                onClick={() => selectAsset({ kind: "cart", id: c.cart_id })}
              />
            </Fragment>
          );
        })}
        {trucks.map((t) => (
          <Rect
            key={t.truck_id}
            x={t.x * sx - 6}
            y={t.y * sy - 6}
            width={12}
            height={12}
            fill={selected?.kind === "truck" && selected.id === t.truck_id ? "#fbbf24" : t.current_status === "inside" ? "#a78bfa" : "#64748b"}
            onClick={() => selectAsset({ kind: "truck", id: t.truck_id })}
          />
        ))}
        {playbackPoints.length >= 4 ? (
          <Line points={playbackPoints} stroke="#fbbf24" strokeWidth={2} opacity={0.85} />
        ) : null}
        </Layer>
      </Stage>
      <div className="pointer-events-none absolute bottom-2 left-2 z-10 rounded border border-slate-700 bg-slate-950/85 p-0.5 shadow-lg">
        <Stage width={136} height={58}>
          <Layer scaleX={0.22} scaleY={0.22}>
            {zones.map((z) => (
              <Rect key={`m-${z.name}`} x={z.x} y={z.y} width={z.w} height={z.h} stroke="#475569" strokeWidth={3} />
            ))}
            {gateways.map((g) => (
              <Circle key={`m-${g.gateway_id}`} x={g.x * sx} y={g.y * sy} radius={5} fill="#34d399" opacity={0.9} />
            ))}
            {carts.map((c) => (
              <Circle key={`m-${c.cart_id}`} x={c.x * sx} y={c.y * sy} radius={8} fill="#22d3ee" />
            ))}
            {trucks.map((t) => (
              <Rect
                key={`m-${t.truck_id}`}
                x={t.x * sx - 10}
                y={t.y * sy - 10}
                width={20}
                height={20}
                fill={t.current_status === "inside" ? "#a78bfa" : "#64748b"}
              />
            ))}
          </Layer>
        </Stage>
        <div className="px-1 pb-1 text-[10px] text-slate-500">Overview</div>
      </div>
    </div>
  );
}

