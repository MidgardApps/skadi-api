# Run Skadi for other people

`docker-compose.prod.yml` runs Skadi on one machine behind a Cloudflare tunnel. No port is open to the
internet: the tunnel container calls Cloudflare, and Cloudflare ends the TLS connection of the visitor.
So Cloudflare can read normal traffic, including a login password. The content of a vault and its
passphrase never leave the device unencrypted.

`scripts/check-production.sh` runs this stack with a stand-in for the tunnel and checks the promises on
this page. The local gate calls it.

## Before the first start

- **Choose the host name once.** Passkeys, installed apps, vaults, pushes, and links in mails belong to it. The
  server behind the name can change at any time.
- **Machine:** Linux with Docker Engine and Compose, started at boot. The containers may use 1.8 GB, and
  use about 250 MB when idle. Only SSH is open in the firewall, and only for your own address.
- **Calendar:** run the production stack of [sports-scraper](https://github.com/pirlruc/sports-scraper) on
  the same machine first. It creates the network `sports_catalog`. With a calendar somewhere else, run
  `docker network create --internal sports_catalog` and set `SCRAPER_API_BASE_URL`.

## First start

1. Put `docker-compose.prod.yml`, `scripts/`, and `deploy/` in `~/skadi`. Copy `.env.prod.example` to `.env`
   with mode 600, and fill it in. Download `release.env` from the GitHub release. It pins the images.
2. In the Cloudflare dashboard, create a tunnel. Give it the public host name with the service
   `http://web:8080`. For this name turn on "Always Use HTTPS" and HSTS, and turn off everything that changes
   pages (Rocket Loader, Email Obfuscation, Web Analytics), because the content policy blocks it. Do not put
   an Access page in front: it breaks the installed app, the pushes, and the calendar links.
3. Write the token of the tunnel to `secrets/tunnel_token`:

   ```sh
   mkdir -m 700 -p secrets
   (umask 022 && cat > secrets/tunnel_token)   # paste the token, then Ctrl+D
   ```

4. Sign in to the registry once with a token that only has `read:packages`, then start:

   ```sh
   docker login ghcr.io -u <github user>
   export COMPOSE_ENV_FILES=.env,release.env
   docker compose -f docker-compose.prod.yml up -d --wait
   ```

5. Invite yourself, open the link in the mail, and create the team:

   ```sh
   docker compose -f docker-compose.prod.yml exec api python -m skadi.auth.console invite ana@example.org Ana
   ```

6. Set up the [off-site backup](#backup) before the first other person joins.

## Testers

- **Add:** invite the address from the team page. For somebody without a team, use the command above. Send them
  the [text for testers](tester-notice.md) first.
- **Remove:** take the person out of the team, then run `... skadi.auth.console disable ana@example.org`. It ends
  every session. `enable` undoes it. A person deletes the own account and its data in the app.

## Upgrade and rollback

1. Run `sh scripts/backup-offsite.sh`.
2. Keep the old `release.env` as `release.env.old`, and download the new one.
3. Run the `up` command of step 4. The `migrate` container updates the database first.

To go back, stop the stack, put the old `release.env` in place, and restore the backup from before the upgrade
([restore](#restore)). An older release cannot read a newer database.

## Move to another server

1. On the old server: `docker compose -f docker-compose.prod.yml stop cloudflared web worker api`, then make a
   backup. **Two running tunnels with one token would split the visitors between two databases.**
2. On the new server: do steps 1 and 4 with the `.env` of the backup and the same `secrets/tunnel_token`, but
   start only `postgres`. Restore the backup, then start everything.
3. Sign in with an old account. Nothing changes in Cloudflare or on the devices.
4. Remove the old stack when the new one has made its own backup.

## Backup

At most one day of data may be lost (RPO 24 hours), and a restore on a new machine may take 4 hours (RTO).
`scripts/backup-offsite.sh` dumps the database, copies its volume, adds `.env`, encrypts everything, and stores
it in a bucket. The machine can encrypt but not decrypt, and it cannot change a stored copy.

1. Create a private bucket with the S3 API. Lock its objects for 30 days, and delete them after 35. Create a
   key for this bucket alone.
2. On your own computer, create a key pair, and copy only the public half to `secrets/backup-public.asc` on
   the machine. Without the private half no backup opens, so keep it and its passphrase in two places.

   ```sh
   gpg --quick-generate-key "skadi backup" default default never
   gpg --armor --export "skadi backup" > backup-public.asc
   ```

3. Create a check in a service that writes to you when a daily call does not come, such as Healthchecks.io.
4. Copy `.env.backup.example` to `.env.backup` with mode 600, and fill it in. Run
   `COMPOSE="docker compose -f docker-compose.prod.yml" sh scripts/backup-offsite.sh` once.
5. Copy the two files of `deploy/` to `~/.config/systemd/user/`, then run
   `systemctl --user enable --now skadi-backup.timer` and `sudo loginctl enable-linger "$USER"`.

### Restore

Open the copy on your own computer, and send the folder `skadi` to the machine:

```sh
gpg --decrypt skadi-<time>.tar.gpg | tar -xf -
```

There, with only `postgres` running:

```sh
export COMPOSE="docker compose -f docker-compose.prod.yml"
$COMPOSE up -d --wait postgres
RESTORE_REPLACE=1 sh scripts/restore.sh skadi
$COMPOSE up -d --wait
```

Do it once before the first tester joins, and then every three months, with `RESTORE_DB=scratch` in place of
`RESTORE_REPLACE=1`, which touches nothing else. Write the date here:

| Date | Backup | Result |
|---|---|---|
