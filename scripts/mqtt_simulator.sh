#!/usr/bin/env bash
set -euo pipefail
# Publishes a fake Minew-style BLE batch every second to test MQTT ingestion.
HOST="${MQTT_HOST:-localhost}"
PORT="${MQTT_PORT:-1883}"
TOPIC="${MQTT_TOPIC:-minew/SIM-GW-LOAD/data}"

if ! command -v mosquitto_pub >/dev/null 2>&1; then
  echo "mosquitto_pub not found; install mosquitto-clients (apt) or mosquitto (brew)." >&2
  exit 1
fi

n=0
while true; do
  n=$((n + 1))
  ts=$(date +%s)
  rssi=$(awk -v min=-92 -v max=-58 'BEGIN { srand(); printf "%d", min + (max-min)*rand() }')
  payload=$(cat <<JSON
{"gateway":"GW-LOAD","ts":${ts},"devices":[{"mac":"AA:BB:CC:DD:EE:01","rssi":${rssi},"battery":87,"seq":${n}}]}
JSON
)
  mosquitto_pub -h "$HOST" -p "$PORT" -t "$TOPIC" -m "$payload"
  sleep 1
done
