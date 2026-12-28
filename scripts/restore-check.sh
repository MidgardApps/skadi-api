#!/bin/sh
# The steps of commondevops common-restore-check (INFRA-DR-005, INFRA-DR-008), in the ops workflow
# and in the local gate. It backs up a seeded stack, restores the dump into the database of a second
# one, and the base backup into the volume of a third one.
#   sh scripts/restore-check.sh backup-list|restore-list|source|backup|scratch|restore|counts|cleanup
# The workflow gives BACKUP_DIR, DR_PASSWORD, and STACK (source or scratch).
set -eu

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

WORK="$ROOT/.cache/restore-check"
PASSWORD="${DR_PASSWORD:-unused}"
mkdir -p "$WORK"

# Each stack has its own project, ports, and subnet, so none meets a running local stack.
use_stack() {
	case "$1" in
	source) export SUBNET=172.29.60.0/24 WEB_ADDRESS=172.29.60.10 API_PORT=18020 MAILPIT_PORT=18021 ;;
	scratch) export SUBNET=172.29.61.0/24 WEB_ADDRESS=172.29.61.10 API_PORT=18022 MAILPIT_PORT=18023 ;;
	volume) export SUBNET=172.29.62.0/24 WEB_ADDRESS=172.29.62.10 API_PORT=18024 MAILPIT_PORT=18025 ;;
	*)
		echo "restore-check: unknown stack: $1" >&2
		exit 64
		;;
	esac
	export ENV_FILE="$WORK/$1.env"
	export COMPOSE="docker compose -p skadi-dr-$1 --env-file $WORK/stack.env -f docker-compose.yml -f docker-compose.smoke.yml"
}

# The settings of the test stacks, with the password of this run. It is in a file, not an argument.
write_env() {
	(
		umask 077
		grep -v '^POSTGRES_PASSWORD=' .env.example >"$1"
		printf 'POSTGRES_PASSWORD=%s\n' "$PASSWORD" >>"$1"
	)
}

stores_of() {
	grep '^# stores:' "$1" | sed 's/^# stores: *//' | tr ' ' '\n'
}

# The rows of every table of a stack, as {"public.users": 3}.
tables() {
	use_stack "$1"
	$COMPOSE exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -q -v ON_ERROR_STOP=1' <<'SQL'
SELECT coalesce(json_object_agg(n.nspname || '.' || c.relname,
	(xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I.%I', n.nspname, c.relname), false, true, '')))[1]::text::int), '{}')
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind = 'r' AND n.nspname = 'public';
SQL
}

# The names of the settings in an env file, and never a value.
settings() {
	if [ -f "$1" ]; then
		sed -n 's/^\([A-Z_]*\)=.*/"\1": 1/p' "$1" | paste -sd, - | sed 's/^/{/; s/$/}/'
	else
		echo '{}'
	fi
}

counts() {
	second=volume
	if [ "$1" = source ]; then
		second=source
	fi
	printf '{"database": %s, "volume:skadi_pg": %s, "secrets:.env": %s}\n' \
		"$(tables "$1")" "$(tables "$second")" "$(settings "$WORK/$1.env")"
}

cleanup() {
	for name in source scratch volume; do
		use_stack "$name"
		test -f "$WORK/stack.env" || write_env "$WORK/stack.env"
		$COMPOSE down -v --remove-orphans >/dev/null 2>&1 || true
	done
	rm -f "$WORK"/*.env
}

case "${1:-}" in
backup-list)
	# Every volume of the Compose file is in the backup.
	sh scripts/check-backup-restore.sh >&2
	stores_of scripts/backup.sh
	;;
restore-list) stores_of scripts/restore.sh ;;
source)
	write_env "$WORK/stack.env"
	write_env "$WORK/source.env"
	use_stack source
	$COMPOSE up --wait --build --quiet-pull postgres migrate api worker mailpit
	python3 api/scripts/tenant_seed.py --api "http://127.0.0.1:$API_PORT" --mail "http://127.0.0.1:$MAILPIT_PORT" \
		--out "$WORK/seeds.json"
	# The worker writes heartbeats and jobs, so it stops before the rows are counted.
	$COMPOSE stop api worker
	;;
backup)
	use_stack source
	sh scripts/backup.sh "$BACKUP_DIR"
	;;
scratch)
	use_stack scratch
	$COMPOSE up --wait --quiet-pull postgres
	;;
restore)
	use_stack scratch
	sh scripts/restore.sh "$BACKUP_DIR"
	# A second restore over its rows is refused, unless it is asked to replace them.
	if sh scripts/restore.sh "$BACKUP_DIR"; then
		echo "restore-check: restore.sh replaced rows without RESTORE_REPLACE" >&2
		exit 1
	fi
	RESTORE_REPLACE=1 sh scripts/restore.sh "$BACKUP_DIR"
	image="$($COMPOSE config --images postgres | head -n 1)"
	docker volume create --label com.docker.compose.project=skadi-dr-volume \
		--label com.docker.compose.volume=skadi_pg skadi-dr-volume_skadi_pg >/dev/null
	RESTORE_REPLACE=1 RESTORE_VOLUME=skadi-dr-volume_skadi_pg RESTORE_IMAGE="$image" sh scripts/restore.sh "$BACKUP_DIR"
	use_stack volume
	$COMPOSE up --wait --quiet-pull postgres
	;;
counts) counts "${STACK:?}" ;;
cleanup) cleanup ;;
*)
	echo "usage: restore-check.sh backup-list|restore-list|source|backup|scratch|restore|counts|cleanup" >&2
	exit 64
	;;
esac
