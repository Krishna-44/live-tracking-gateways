import { useTrackingStore } from "../store/useTrackingStore";

export function connectRealtime() {
  let closedByUser = false;
  let ws: WebSocket | null = null;
  let ping: ReturnType<typeof setInterval> | null = null;
  let retryMs = 1000;

  const connect = () => {
    if (closedByUser) return;
    ws = new WebSocket("ws://localhost:8000/ws");
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      const store = useTrackingStore.getState();
      if (msg.type === "snapshot") store.setSnapshot(msg.data);
      if (msg.type === "cart_update") store.upsertCart(msg.data);
      if (msg.type === "truck_update") store.upsertTruck(msg.data);
      if (msg.type === "truck_gate") {
        const d = msg.data || {};
        store.pushGateEvent({
          event: d.event || "gate",
          truck_id: d.truck_id,
          plate_number: d.plate_number,
          at: d.at,
          trip_duration_s: d.trip_duration_s,
        });
      }
      if (msg.type === "alert") store.mergeAlert(msg.data);
      if (msg.type === "analytics") store.setAnalytics(msg.data);
      if (msg.type === "gateway_health") store.setGatewayHealth(msg.data);
      if (msg.type === "system_health") store.setSystemHealthLive(msg.data);
      if (msg.type === "camera_update") store.setCameraFeed(msg.data);
      if (msg.type === "camera_detection") store.pushCameraDetection(msg.data);
    };
    ws.onopen = () => {
      retryMs = 1000;
      if (ping) clearInterval(ping);
      ping = setInterval(() => ws && ws.readyState === 1 && ws.send("ping"), 5000);
    };
    ws.onclose = () => {
      if (ping) clearInterval(ping);
      ping = null;
      ws = null;
      if (!closedByUser) {
        const wait = retryMs;
        retryMs = Math.min(10000, Math.floor(retryMs * 1.6));
        setTimeout(connect, wait);
      }
    };
    ws.onerror = () => {
      // onclose will handle reconnect
    };
  };

  connect();
  return () => {
    closedByUser = true;
    if (ping) clearInterval(ping);
    if (ws) ws.close();
  };
}
