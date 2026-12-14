#!/usr/bin/env bash
# Wordt uitgevoerd door GitHub Actions (via SSH) na elke push naar main.
# Stopt meteen bij een fout, zodat de workflow in GitHub rood wordt.
set -euo pipefail

cd /opt/homelab

echo "== Nieuwste versie van de repository ophalen"
git pull --ff-only

echo "== Nieuwe image van de music-app downloaden"
docker compose -f stacks/music/docker-compose.yml pull

echo "== Alle diensten bijwerken"
for stack in traefik authelia info uptime-kuma syncthing immich music backrest; do
  echo "-- $stack"
  docker compose -f "stacks/$stack/docker-compose.yml" up -d
done

echo "== Oude images opruimen"
docker image prune -f

echo "== Klaar"
