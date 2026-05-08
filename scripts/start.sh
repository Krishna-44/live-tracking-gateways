#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

ACTION="${1:-up}"
case "$ACTION" in
  up)
    docker compose up -d --build
    docker compose ps
    ;;
  logs)
    docker compose logs -f --tail=200 "${2:-}"
    ;;
  down)
    docker compose down
    ;;
  rebuild)
    docker compose up -d --build --force-recreate
    ;;
  *)
    echo "usage: $0 {up|logs [service]|down|rebuild}"
    exit 1
    ;;
esac
