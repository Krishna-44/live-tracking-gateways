"use client";

import { useEffect } from "react";
import dynamic from "next/dynamic";
import { motion } from "framer-motion";

import { AnalyticsCards } from "../components/AnalyticsCards";
import { AlertsPanel } from "../components/AlertsPanel";
import { CameraPanel } from "../components/CameraPanel";
import { DetailSidebar } from "../components/DetailSidebar";
import { GateMonitor } from "../components/GateMonitor";
import { GatewayPanel } from "../components/GatewayPanel";
import { HeatmapPanel } from "../components/HeatmapPanel";
import { PlaybackPanel } from "../components/PlaybackPanel";
import { SystemHealthPanel } from "../components/SystemHealthPanel";
import { TruckPanel } from "../components/TruckPanel";
import { connectRealtime } from "../services/ws";
import { useTrackingStore } from "../store/useTrackingStore";

const FactoryMap = dynamic(
  () => import("../components/FactoryMap").then((m) => m.FactoryMap),
  { ssr: false }
);

export default function Page() {
  const { fetchInitial, fetchHeatmap } = useTrackingStore();
  useEffect(() => {
    fetchInitial();
    fetchHeatmap(60);
    const close = connectRealtime();
    return () => close();
  }, [fetchInitial, fetchHeatmap]);

  return (
    <motion.main
      className="p-4 grid grid-cols-12 gap-4 min-h-screen"
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
    >
      <section className="col-span-8 space-y-4">
        <div className="bg-panel rounded-xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="text-lg font-semibold">Factory Command Center</div>
            <div className="text-xs text-slate-400">Realtime RTLS • WebSocket</div>
          </div>
          <FactoryMap />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <DetailSidebar />
          <GateMonitor />
        </div>
      </section>
      <section className="col-span-4 space-y-4">
        <div className="bg-panel rounded-xl p-4">
          <AnalyticsCards />
        </div>
        <div className="bg-panel rounded-xl p-4">
          <HeatmapPanel />
        </div>
        <div className="bg-panel rounded-xl p-4">
          <PlaybackPanel />
        </div>
        <div className="bg-panel rounded-xl p-4 max-h-[40vh] overflow-auto">
          <AlertsPanel />
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div className="bg-panel rounded-xl p-4 max-h-[35vh] overflow-auto">
            <TruckPanel />
          </div>
          <div className="bg-panel rounded-xl p-4 max-h-[35vh] overflow-auto">
            <GatewayPanel />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div className="bg-panel rounded-xl p-4">
            <SystemHealthPanel />
          </div>
          <div className="bg-panel rounded-xl p-4">
            <CameraPanel />
          </div>
        </div>
      </section>
    </motion.main>
  );
}

