#!/usr/bin/env bash
# Runs on every Codespace start: boots the full Compose stack so the site is on port 3000.
set -euo pipefail

# docker-in-docker's daemon can take a few seconds to come up.
for _ in $(seq 1 30); do
  docker info >/dev/null 2>&1 && break
  sleep 2
done

docker compose up -d --build
echo "Stack starting; web on port 3000, api on port 8000 (see the Ports tab)."
