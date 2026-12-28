#!/bin/sh
# INFRA-DR-008: backup.sh and restore.sh name the same stores, and every named volume of the Compose
# file is among them. A store that one script lacks fails the check.
set -eu

ROOT="$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

stores() {
	grep '^# stores:' "$1" | sed 's/^# stores://' | tr ' ' '\n' | grep . | sort
}

backup="$(stores scripts/backup.sh)"
restore="$(stores scripts/restore.sh)"
if [ "$backup" != "$restore" ]; then
	echo "backup.sh and restore.sh name different stores:" >&2
	echo "backup: $backup" >&2
	echo "restore: $restore" >&2
	exit 1
fi

# The production file refuses to load without these. Their values do not matter here.
export POSTGRES_PASSWORD=x SESSION_SECRET=x AUDIT_SECRET=x PUBLIC_URL=x SMTP_HOST=x MAIL_FROM=x
export SKADI_API_VERSION=x SKADI_API_DIGEST="sha256:$(printf '%064d' 0)"
for file in docker-compose.yml docker-compose.prod.yml; do
	volumes="$(docker compose --env-file .env.example -f "$file" config --volumes | sort)"
	test -n "$volumes"
	for name in $volumes; do
		echo "$backup" | grep -qx "volume:$name" || {
			echo "the volume $name of $file is not in the backup" >&2
			exit 1
		}
	done
done
echo "$backup" | grep -qx database || {
	echo "the backup does not name the database" >&2
	exit 1
}
echo "backup and restore name the same stores: $(echo "$backup" | tr '\n' ' ')"
