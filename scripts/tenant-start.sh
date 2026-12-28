#!/bin/bash
# Starts the stack that the tenant-outsider job calls, waits until it is ready, and writes the
# seed file with two teams, an athlete, and the identifiers that hang from them (APP-TENANT-002).
# Stop it with: docker compose -p skadi-tenant down -v
set -euo pipefail

cd "$(dirname "$0")/.."
# Its own ports and subnet, so it does not meet a running local stack (SKA-014).
: "${API_PORT:=18010}" "${MAILPIT_PORT:=18011}" "${SUBNET:=172.29.59.0/24}" "${WEB_ADDRESS:=172.29.59.10}"
export API_PORT MAILPIT_PORT SUBNET WEB_ADDRESS
docker compose -p skadi-tenant --env-file .env.example -f docker-compose.yml -f docker-compose.smoke.yml \
	up -d --wait --build --quiet-pull postgres migrate api worker mailpit
python3 api/scripts/tenant_seed.py --api "http://127.0.0.1:${API_PORT}" --mail "http://127.0.0.1:${MAILPIT_PORT}" \
	--out .cache/tenant-seeds.json
