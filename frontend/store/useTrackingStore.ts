import { create } from "zustand";

import { getJSON, postJSON } from "../services/api";

type Cart = {
  cart_id: string;
  x: number;
  y: number;
  current_zone?: string;
  confidence_score?: number;
  speed?: number;
  signal_quality?: number;
  gateway_assignment?: string;
  beacon_id?: string;
};
type Truck = {
  truck_id: string;
  x: number;
  y: number;
  current_status: string;
  plate_number: string;
  driver_name?: string;
  cargo_type?: string;
  assigned_zone?: string;
  trip_duration?: number;
  entry_time?: string | null;
  exit_time?: string | null;
};
type Gateway = {
  gateway_id: string;
  x: number;
  y: number;
  zone: string;
  status: string;
  packet_rate: number;
  signal_range?: number;
  signal_quality?: number;
};
type Alert = {
  id: number;
  severity: string;
  alert_type: string;
  message: string;
  acknowledged?: boolean;
};

type PlaybackPoint = { x: number; y: number; timestamp: string | null; zone?: string; status?: string };
type Heatmap = {
  bounds: { x0: number; y0: number; x1: number; y1: number };
  bins: { x: number; y: number };
  carts: number[][];
  trucks: number[][];
};

/** Time bucket + numeric metrics (`t` is ISO timestamp). */
type AnalyticsPoint = { t: string; [key: string]: string | number };

type GateEvent = {
  event: string;
  truck_id?: string;
  plate_number?: string;
  at?: string;
  trip_duration_s?: number;
};

type CameraDetection = {
  channel: string;
  zone?: string | null;
  tag_family?: string;
  tag_id?: number;
  cart_id?: string | null;
  x?: number;
  y?: number;
  confidence?: number;
  ts?: number;
};

type CameraInfo = {
  channel: string;
  zone: string;
  rtsp_configured: boolean;
  floor: [number, number, number, number];
};

type Store = {
  carts: Cart[];
  trucks: Truck[];
  gateways: Gateway[];
  alerts: Alert[];
  analytics: Record<string, number>;
  analyticsHistory: AnalyticsPoint[];
  heatmap: Heatmap | null;
  selected: { kind: "cart" | "truck"; id: string } | null;
  playback: PlaybackPoint[];
  playbackIndex: number;
  playbackPlaying: boolean;
  playbackSpeed: number;
  systemHealthLive: Record<string, unknown> | null;
  cameraFeed: Record<string, unknown> | null;
  cameraDetections: CameraDetection[];
  cameraList: CameraInfo[];
  activeCameraChannel: string | null;
  gateEvents: GateEvent[];
  fetchInitial: () => Promise<void>;
  upsertCart: (c: any) => void;
  upsertTruck: (t: any) => void;
  setSnapshot: (snap: any) => void;
  setGatewayHealth: (data: any) => void;
  mergeAlert: (a: any) => void;
  pushGateEvent: (e: GateEvent) => void;
  setSystemHealthLive: (h: Record<string, unknown> | null) => void;
  setCameraFeed: (c: Record<string, unknown> | null) => void;
  pushCameraDetection: (d: CameraDetection) => void;
  setCameraList: (l: CameraInfo[]) => void;
  setActiveCamera: (ch: string | null) => void;
  ackAlert: (id: number) => Promise<void>;
  setAnalytics: (a: Record<string, number>) => void;
  fetchHeatmap: (sinceMinutes?: number) => Promise<void>;
  selectAsset: (sel: Store["selected"]) => Promise<void>;
  setPlaybackIndex: (idx: number) => void;
  setPlaybackPlaying: (v: boolean) => void;
  setPlaybackSpeed: (v: number) => void;
  tickPlayback: () => void;
};

export const useTrackingStore = create<Store>((set, get) => ({
  carts: [],
  trucks: [],
  gateways: [],
  alerts: [],
  analytics: {},
  analyticsHistory: [],
  heatmap: null,
  selected: null,
  playback: [],
  playbackIndex: 0,
  playbackPlaying: false,
  playbackSpeed: 2,
  systemHealthLive: null,
  cameraFeed: null,
  cameraDetections: [],
  cameraList: [],
  activeCameraChannel: null,
  gateEvents: [],
  fetchInitial: async () => {
    const carts = await getJSON("/carts");
    const trucks = await getJSON("/trucks");
    const gateways = await getJSON("/gateways");
    const alerts = await getJSON("/alerts");
    const analytics = await getJSON("/analytics");
    let cameraList: CameraInfo[] = [];
    try {
      cameraList = (await getJSON("/camera/list")) as CameraInfo[];
    } catch {
      cameraList = [];
    }
    set({
      carts: carts.items || [],
      trucks: trucks.items || [],
      gateways: gateways || [],
      alerts: alerts.items || [],
      analytics,
      cameraList,
    });
  },
  upsertCart: (c) => {
    const carts = [...get().carts];
    const idx = carts.findIndex((x) => x.cart_id === c.cart_id);
    if (idx >= 0) carts[idx] = { ...carts[idx], ...c };
    else carts.push(c);
    set({ carts });
  },
  upsertTruck: (t) => {
    const trucks = [...get().trucks];
    const idx = trucks.findIndex((x) => x.truck_id === t.truck_id);
    if (idx >= 0) trucks[idx] = { ...trucks[idx], ...t };
    else trucks.push(t);
    set({ trucks });
  },
  setSnapshot: (snap) => {
    set({
      carts: Array.isArray(snap?.carts) ? snap.carts : [],
      trucks: Array.isArray(snap?.trucks) ? snap.trucks : [],
      gateways: Array.isArray(snap?.gateways) ? snap.gateways : get().gateways,
    });
  },
  setGatewayHealth: (data) => {
    const gws = data?.gateways;
    if (!Array.isArray(gws)) return;
    set({
      gateways: gws.map((g: any) => ({
        gateway_id: g.gateway_id,
        zone: g.zone,
        x: g.x,
        y: g.y,
        status: g.status,
        packet_rate: g.packet_rate ?? 0,
        signal_range: g.signal_range ?? 12,
        signal_quality: g.signal_quality,
      })),
    });
  },
  mergeAlert: (a) =>
    set((state) => {
      const alerts = [...state.alerts];
      const i = alerts.findIndex((x) => x.id === a.id);
      if (i >= 0) alerts[i] = { ...alerts[i], ...a };
      else alerts.unshift(a);
      return { alerts: alerts.slice(0, 100) };
    }),
  pushGateEvent: (e) => set({ gateEvents: [e, ...get().gateEvents].slice(0, 50) }),
  setSystemHealthLive: (h) => set({ systemHealthLive: h }),
  setCameraFeed: (c) => {
    const ch = (c && (c as any).channel) || null;
    set((s) => ({
      cameraFeed: c,
      activeCameraChannel: ch || s.activeCameraChannel,
    }));
  },
  pushCameraDetection: (d) =>
    set((s) => ({
      cameraDetections: [d, ...s.cameraDetections].slice(0, 60),
      activeCameraChannel: d.channel || s.activeCameraChannel,
    })),
  setCameraList: (l) => set({ cameraList: l }),
  setActiveCamera: (ch) => set({ activeCameraChannel: ch }),
  ackAlert: async (id) => {
    await postJSON(`/alerts/${id}/ack`);
  },
  setAnalytics: (analytics) =>
    set((state) => {
      const point: AnalyticsPoint = { t: new Date().toISOString(), ...analytics };
      return {
        analytics,
        analyticsHistory: [...state.analyticsHistory, point].slice(-120),
      };
    }),
  fetchHeatmap: async (sinceMinutes = 60) => {
    const hm = await getJSON(`/heatmap?since_minutes=${sinceMinutes}`);
    set({ heatmap: hm });
  },
  selectAsset: async (sel) => {
    set({ selected: sel, playback: [], playbackIndex: 0, playbackPlaying: false });
    if (!sel) return;
    const path =
      sel.kind === "cart"
        ? `/playback/carts/${encodeURIComponent(sel.id)}?since_minutes=120`
        : `/playback/trucks/${encodeURIComponent(sel.id)}?since_minutes=360`;
    const res = await getJSON(path);
    set({ playback: res.items || [], playbackIndex: 0 });
  },
  setPlaybackIndex: (idx) => set({ playbackIndex: idx }),
  setPlaybackPlaying: (v) => set({ playbackPlaying: v }),
  setPlaybackSpeed: (v) => set({ playbackSpeed: Math.max(1, Math.min(8, v)) }),
  tickPlayback: () => {
    const { playback, playbackIndex, playbackPlaying, playbackSpeed } = get();
    if (!playbackPlaying || playback.length === 0) return;
    const next = Math.min(playback.length - 1, playbackIndex + Math.ceil(playbackSpeed / 2));
    set({ playbackIndex: next });
    if (next >= playback.length - 1) set({ playbackPlaying: false });
  },
}));
