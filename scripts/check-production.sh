#!/bin/sh
# Run docker-compose.prod.yml with the image of this checkout, with a stand-in for the tunnel and a
# test mail server, and check what docs/production.md promises: every image has a digest
# (DOCKER-COMPOSE-001), no port is published, the tunnel waits for its profile, the limits count the visitor and not a proxy (APP-HTTP-007), an account needs
# an invitation, an admin needs a second factor (APP-AUTH-002), and an off-site backup can be opened and restored (INFRA-DR-003).
#   IMAGE=skadi-api:local sh scripts/check-production.sh
set -eu

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
IMAGE="${IMAGE:-skadi-api:local}"
WORK="$ROOT/.cache/production"
MAILPIT="$(docker compose --env-file .env.example -f docker-compose.yml config --images | grep mailpit)"
RCLONE=rclone/rclone:1.74.1@sha256:eb8788b795f0009324e9572b0e2acb9b56885327c2746b07d67a9d3b893a6602

no_digest=sha256:0000000000000000000000000000000000000000000000000000000000000000
# Its own project, ranges, and network, so a real stack on this machine can stay up.
export COMPOSE_PROJECT_NAME=skadi-prod-check CATALOG_NETWORK=skadi-prod-check-catalog
export PROXY_SUBNET=10.213.78.64/28 WEB_ADDRESS=10.213.78.74 TUNNEL_SUBNET=10.213.78.80/28 TUNNEL_ADDRESS=10.213.78.90
export SKADI_API_VERSION=check SKADI_API_DIGEST="$no_digest"

rm -rf "$WORK"
mkdir -p "$WORK/bucket/backups" "$WORK/gnupg"
chmod 700 "$WORK/gnupg"
(
	umask 077
	sed -e 's/^\(POSTGRES_PASSWORD\)=.*/\1=check0123456789/' -e 's/^\(SESSION_SECRET\|AUDIT_SECRET\)=.*/\1=check-only-0123456789-0123456789-\1/' \
		-e 's/^\(PUBLIC_URL\)=.*/\1=https:\/\/skadi.example.org/' -e 's/^\(SMTP_HOST\)=.*/\1=mailpit/' \
		-e 's/^\(SMTP_PORT\)=.*/\1=1025/' .env.prod.example >"$WORK/env"
)
export COMPOSE_ENV_FILES="$WORK/env" ENV_FILE="$WORK/env"
echo not-a-token >"$WORK/token"
export TUNNEL_TOKEN_FILE="$WORK/token"
cat >"$WORK/override.yml" <<YML
x-test: &test
  image: $IMAGE
  environment:
    # The test mail server has no certificate, and nothing may call the scraper (APP-TEST-002).
    SMTP_TLS: "false"
    CATALOG_SYNC: "false"
services:
  migrate: *test
  api: *test
  worker: *test
  cloudflared:
    image: $IMAGE
    command: !override ["python", "-c", "import time; time.sleep(3600)"]
    healthcheck: !override
      test: ["CMD", "python", "-c", "pass"]
      interval: 5s
  calendar:
    image: $IMAGE
    command: ["python", "/calendar.py"]
    volumes: ["$ROOT/scripts/calendar-stub.py:/calendar.py:ro"]
    networks:
      catalog:
        aliases: [sports-api]
    mem_limit: 64m
  mailpit:
    image: $MAILPIT
    networks: [outside]
    mem_limit: 128m
YML

pinned="$(docker compose --profile internet -f docker-compose.prod.yml config --images)"
if echo "$pinned" | grep -v '@sha256:[0-9a-f]\{64\}$'; then
	echo "an image of docker-compose.prod.yml has no digest" >&2
	exit 1
fi

COMPOSE="docker compose -f docker-compose.prod.yml -f $WORK/override.yml"
export COMPOSE
helper=""
stub=""
cleanup() {
	$COMPOSE --profile internet down -v --remove-orphans >/dev/null 2>&1 || true
	docker rm -f skadi-prod-check-s3 >/dev/null 2>&1 || true
	docker network rm "$CATALOG_NETWORK" >/dev/null 2>&1 || true
	test -z "$stub" || kill "$stub" 2>/dev/null || true
	test -z "$helper" || kill "$helper" 2>/dev/null || true
}
trap cleanup EXIT
cleanup
docker network create --internal "$CATALOG_NETWORK" >/dev/null

echo "==> start without the tunnel"
$COMPOSE up --wait --quiet-pull
if $COMPOSE ps --all --services | grep -x cloudflared; then
	echo "the tunnel started without its profile" >&2
	exit 1
fi
echo "==> the API and the worker reach the calendar, and only the worker reaches the outside"
for service in api worker; do
	$COMPOSE exec -T "$service" python - "$service" <<'PY'
import socket
import sys
from uuid import uuid4

from skadi.catalog.client import http_fetch
from skadi.catalog.source import read_elevation
from skadi.config import load_settings

# The height profile of a race comes from the calendar while the page waits.
assert read_elevation(http_fetch(load_settings()), uuid4()).samples[0] == (0, 100)
try:
    socket.create_connection(("mailpit", 1025), 3).close()
    outside = True
except OSError:
    outside = False
assert outside == (sys.argv[1] == "worker"), sys.argv[1]
PY
done
echo "==> open the address"
export COMPOSE_PROFILES=internet
$COMPOSE up --wait --quiet-pull
published="$($COMPOSE ps --format '{{.Ports}}' | grep -e '->' || true)"
if [ -n "$published" ]; then
	echo "published ports: $published" >&2
	exit 1
fi

echo "==> the visitor behind the tunnel"
$COMPOSE exec -T cloudflared python - <<'PY'
import json
import urllib.error
import urllib.request


def ask(path, forwarded, body=None):
    headers = {"X-Forwarded-For": forwarded, "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body else None
    try:
        with urllib.request.urlopen(urllib.request.Request("http://web:8080" + path, data, headers)) as reply:
            return reply.status
    except urllib.error.HTTPError as error:
        return error.code


def login(forwarded, number):
    account = {"email": f"p{number}@example.org", "password": "three plain words here"}
    return ask("/api/v1/auth/login", forwarded, account)


assert ask("/", "198.51.100.7") == 200
# A redirect would name http, because the HTTPS of the visitor ends at Cloudflare.
assert ask("/api/v1/health/", "198.51.100.7") == 404
person = {"email": "a@example.org", "password": "three plain words here", "alias": "A"}
assert ask("/api/v1/auth/register", "198.51.100.7", person) == 403
found = [login("198.51.100.7", number) for number in range(31)]
assert found == [401] * 30 + [429], found
assert login("198.51.100.8", 1) == 401, "another visitor shares the limit"
assert login("203.0.113.9, 198.51.100.7", 2) == 429, "a forged entry got around the limit"
PY
$COMPOSE exec -T worker python - <<'PY'
import json
import urllib.error
import urllib.request

body = json.dumps({"email": "w@example.org", "password": "three plain words here"}).encode()
headers = {"X-Forwarded-For": "198.51.100.7", "Content-Type": "application/json"}
try:
    urllib.request.urlopen(urllib.request.Request("http://api:8000/api/v1/auth/login", body, headers))
except urllib.error.HTTPError as error:
    assert error.code == 401, "the API believed a service that is no proxy"
PY

echo "==> the refusals of the last hour reach the monitoring service"
python3 scripts/ping-stub.py 18032 >"$WORK/pings" &
stub=$!
printf 'WATCH_PING_URL=http://127.0.0.1:18032/check\nWATCH_MOST_PER_HOUR=1000\n' >"$WORK/watch"
sleep 1
WATCH_SETTINGS="$WORK/watch" sh scripts/watch-refusals.sh
sed -i 's/=1000$/=30/' "$WORK/watch"
WATCH_SETTINGS="$WORK/watch" sh scripts/watch-refusals.sh
kill "$stub"
# Above: 32 wrong passwords, and two sign-ins that the limit stopped.
printf '%s\n' '/check 34 refused sign-ins and blocked requests in the last hour' \
	'/check/fail 34 refused sign-ins and blocked requests in the last hour' | diff - "$WORK/pings"

echo "==> one caller cannot ask without end"
$COMPOSE exec -T cloudflared python - <<'PY'
import urllib.error
import urllib.request


def ask(caller):
    request = urllib.request.Request("http://web:8080/api/v1/health", headers={"X-Forwarded-For": caller})
    try:
        with urllib.request.urlopen(request) as reply:
            return reply.status
    except urllib.error.HTTPError as error:
        assert int(error.headers["Retry-After"]) <= 60
        return error.code


# The addresses of one IPv6 network are one caller.
found = [ask(f"2001:db8:1:2::{number + 1:x}") for number in range(1801)]
assert found == [200] * 1800 + [429], (found.count(200), found[-1])
assert ask("2001:db8:1:3::1") == 200, "another network shares the limit"
PY

echo "==> an invited account gets its mail"
$COMPOSE exec -T api python -m skadi.auth.console invite check@example.org
tries=0
until $COMPOSE exec -T mailpit wget -qO- http://127.0.0.1:8025/api/v1/messages | grep -q check@example.org; do
	tries=$((tries + 1))
	test "$tries" -le 20
	sleep 1
done

echo "==> an admin needs a second factor (APP-AUTH-002)"
link="$($COMPOSE exec -T mailpit wget -qO- http://127.0.0.1:8025/api/v1/message/latest |
	python3 -c 'import json, re, sys; print(re.search(r"#(\S+)", json.load(sys.stdin)["Text"]).group(1))')"
$COMPOSE exec -T -e "LINK=$link" cloudflared python - <<'PY'
import json
import os
import urllib.error
import urllib.request


def ask(path, body=None, token=""):
    headers = {"X-Forwarded-For": "198.51.100.9", "Content-Type": "application/json"}
    headers |= {"Authorization": f"Bearer {token}"} if token else {}
    data = json.dumps(body).encode() if body else None
    try:
        with urllib.request.urlopen(urllib.request.Request("http://web:8080/api/v1" + path, data, headers)) as reply:
            return json.loads(reply.read() or b"null")
    except urllib.error.HTTPError as error:
        return json.load(error)


phrase = "three plain words here"
assert ask("/auth/verify", {"token": os.environ["LINK"], "password": phrase}) is None
account = {"email": "check@example.org", "password": phrase, "client": "mobile", "device": "check"}
token = ask("/auth/login", account)["tokens"]["access_token"]
place = {"name": "Check", "home_label": "Porto", "home_lat": 41.15, "home_lon": -8.61}
team = ask("/teams", place, token)
assert (team["role"], team["second_factor_needed"]) == ("athlete", True), team
found = ask(f"/teams/{team['id']}/invitations", token=token)
assert found["code"] == "second_factor_needed", found
PY

echo "==> off-site backup and restore"
docker run -d --name skadi-prod-check-s3 --user "$(id -u):$(id -g)" -p 127.0.0.1:18030:8080 -v "$WORK/bucket:/data" \
	"$RCLONE" serve s3 --addr :8080 --auth-key check-id,check-secret /data >/dev/null
python3 -m http.server 18031 --bind 127.0.0.1 --directory "$WORK/bucket" >"$WORK/ping.log" 2>&1 &
helper=$!
gpg --homedir "$WORK/gnupg" --batch --quiet --passphrase '' --quick-generate-key backup@example.org default default never
gpg --homedir "$WORK/gnupg" --batch --armor --export backup@example.org >"$WORK/public.asc"
cat >"$WORK/backup.env" <<ENV
BACKUP_S3_URL=http://127.0.0.1:18030/backups/skadi
BACKUP_S3_REGION=auto
BACKUP_S3_KEY_ID=check-id
BACKUP_S3_SECRET=check-secret
BACKUP_PUBLIC_KEY=$WORK/public.asc
BACKUP_PING_URL=http://127.0.0.1:18031/?done
ENV
BACKUP_SETTINGS="$WORK/backup.env" sh scripts/backup-offsite.sh
grep -q 'GET /?done' "$WORK/ping.log"
sed 's/^BACKUP_S3_SECRET=.*/BACKUP_S3_SECRET=wrong/' "$WORK/backup.env" >"$WORK/wrong.env"
if BACKUP_SETTINGS="$WORK/wrong.env" sh scripts/backup-offsite.sh; then
	echo "a backup that was not stored counts as a success" >&2
	exit 1
fi
test "$(grep -c 'GET /?done' "$WORK/ping.log")" = 1
stored="$(find "$WORK/bucket/backups/skadi" -name '*.tar.gpg')"
gpg --homedir "$WORK/gnupg" --batch --quiet --decrypt "$stored" | tar -C "$WORK" -xf -
RESTORE_DB=scratch sh scripts/restore.sh "$WORK/skadi"
$COMPOSE exec -T postgres psql -U skadi -d scratch -Atc 'select email from users' | grep -qx check@example.org
cmp "$WORK/skadi/env" "$WORK/env"

docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | grep skadi-prod-check
echo "check-production passed"
