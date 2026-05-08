"use client";

import { useEffect } from "react";

import { useTrackingStore } from "../store/useTrackingStore";

export function PlaybackPanel() {
  const selected = useTrackingStore((s) => s.selected);
  const playback = useTrackingStore((s) => s.playback);
  const idx = useTrackingStore((s) => s.playbackIndex);
  const playing = useTrackingStore((s) => s.playbackPlaying);
  const speed = useTrackingStore((s) => s.playbackSpeed);
  const setIdx = useTrackingStore((s) => s.setPlaybackIndex);
  const setPlaying = useTrackingStore((s) => s.setPlaybackPlaying);
  const setSpeed = useTrackingStore((s) => s.setPlaybackSpeed);
  const tickPlayback = useTrackingStore((s) => s.tickPlayback);

  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => tickPlayback(), 280);
    return () => clearInterval(t);
  }, [playing, tickPlayback, speed]);

  const label = !selected ? "None" : `${selected.kind.toUpperCase()} • ${selected.id}`;

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-lg font-semibold">Playback</h2>
        <div className="text-xs text-slate-400">{label}</div>
      </div>
      {!selected ? (
        <div className="text-sm text-slate-400">Select a cart or truck on the map.</div>
      ) : playback.length === 0 ? (
        <div className="text-sm text-slate-400">Loading history…</div>
      ) : (
        <>
          <div className="flex items-center gap-2 mb-2">
            <button
              type="button"
              className="text-xs px-2 py-1 rounded border border-slate-600 hover:border-slate-400"
              onClick={() => setPlaying(!playing)}
            >
              {playing ? "Pause" : "Play"}
            </button>
            <button
              type="button"
              className="text-xs px-2 py-1 rounded border border-slate-600 hover:border-slate-400"
              onClick={() => {
                setIdx(0);
                setPlaying(false);
              }}
            >
              Reset
            </button>
            <span className="text-xs text-slate-500">Speed</span>
            <select
              className="bg-slate-900 border border-slate-700 rounded px-2 py-1 text-xs"
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
            >
              <option value={1}>1×</option>
              <option value={2}>2×</option>
              <option value={4}>4×</option>
              <option value={8}>8×</option>
            </select>
          </div>
          <input
            type="range"
            min={0}
            max={Math.max(0, playback.length - 1)}
            value={idx}
            onChange={(e) => setIdx(Number(e.target.value))}
            className="w-full"
          />
          <div className="flex items-center justify-between text-xs text-slate-400 mt-1">
            <div>{idx + 1}</div>
            <div>{playback.length}</div>
          </div>
        </>
      )}
    </div>
  );
}
