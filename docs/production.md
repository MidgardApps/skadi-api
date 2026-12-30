# Run Skadi for other people

`docker-compose.prod.yml` runs Skadi on one machine behind a Cloudflare tunnel. No port is open to the
internet: the tunnel container calls Cloudflare, and Cloudflare ends the TLS connection of the visitor. The
tunnel starts only with `COMPOSE_PROFILES=internet` in `.env`, so an installation or an upgrade opens nothing.
So Cloudflare can read normal traffic, including a login password. The content of a vault and its
passphrase never leave the device unencrypted.

`scripts/check-production.sh` runs this stack with a stand-in for the tunnel and checks the promises on
this page. The local gate calls it.

## Before the first start

- **Choose the host name once.** Passkeys, installed apps, vaults, pushes, and links in mails belong to it. The
  server behind the name can change at any time.
- **Machine:** Linux with Docker Engine and Compose, started at boot. The containers may use 1.8 GB, and
  use about 250 MB when idle. Only SSH is open in the firewall, and only for your own address.
- **Calendar:** run the production stack of [sports-scraper](https://github.com/MidgardApps/sports-scraper) on
  the same machine first. It creates the network `sports_catalog`. With a calendar somewhere else, run
  `docker network create --internal sports_catalog` and set `SCRAPER_API_BASE_URL`.

## First start

1. Put `docker-compose.prod.yml`, `scripts/`, and `deploy/` in `~/skadi`. Copy `.env.prod.example` to `.env`
   with mode 600, and fill it in. Download `release.env` from the GitHub release. It pins the images.
2. In the Cloudflare dashboard, create a tunnel. Give it the public host name with the service
   `http://web:8080`. Do not put an Access page in front: it breaks the installed app, the pushes, and the
   calendar links.
   - **For the whole domain:** "Always Use HTTPS" and HSTS cannot be set for one name. Before you turn them on,
     check that every other name of the domain answers over HTTPS. A browser remembers HSTS for months.
   - **For this name:** turn off everything that changes pages (Rocket Loader, Email Obfuscation, Web
     Analytics), with a configuration rule, because the content policy blocks it.
   - **For the login:** a password check takes 64 MB, so add a
     [rate limiting rule](https://developers.cloudflare.com/waf/rate-limiting-rules/): block an address after 10
     requests in 10 seconds. The free plan has one rule for the whole domain, and it can match the path but not
     the host. So one rule covers Skadi and the login server of sports-scraper:
     `(http.request.uri.path in {"/api/firstfactor" "/api/v1/auth/login" "/api/v1/auth/login/code"})`.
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

   Every service is healthy now, and nobody outside reaches the app.
5. **Open the address:** put `COMPOSE_PROFILES=internet` in `.env`, and run the `up` command again. To close it,
   remove the line and run `docker compose -f docker-compose.prod.yml rm -sf cloudflared`.
6. Invite yourself, open the link in the mail, and create the team. A name after the address is optional:

   ```sh
   docker compose -f docker-compose.prod.yml exec api python -m skadi.auth.console invite ana@example.org
   ```

7. Turn on a second factor in the app, then make yourself an app admin. "Administração" in the menu shows accounts,
   invitations, the language model, and the state of the service:

   ```sh
   docker compose -f docker-compose.prod.yml exec api python -m skadi.auth.console make-admin ana@example.org
   ```

8. Set up the [off-site backup](#backup) and the [alarm](#learn-about-an-attack) before the first other person joins.

## On a machine in a separate network (DMZ)

The stack fits a small virtual machine, such as one in the DMZ of a Proxmox server.

- **In:** nothing. No service publishes a port. Allow SSH from your own network.
- **Out:** DNS, port 7844 (TCP and UDP) to Cloudflare for the tunnel, HTTPS (443) to the registry, the push services, and the backup, and the port of your mail server. Refuse everything that leads to your home network.
- **Between them:** a container with internet access can also reach the SSH port of the machine, and at a cloud provider the metadata service, which can hand out keys. The [firewall for containers](https://github.com/MidgardApps/sports-scraper/blob/main/deploy/container-firewall.sh) of sports-scraper closes both for every stack of the machine.
- **Users:** no container runs as root, and none can gain rights. The file system of each one is read-only.
- **Write access** is needed only here, so mount everything else read-only:

  | Path | Who writes | What |
  |---|---|---|
  | volume `skadi_pg` | user 70 | the database |
  | `/tmp` of the machine | your user | the backup of `scripts/backup-offsite.sh`, until it is sent |
  | `/tmp` in each container, `/var/run/postgresql` | the container | memory only, empty after a restart |

## Learn about an attack

One caller may send 1800 requests in a minute (`REQUESTS_PER_MINUTE`), and far fewer sign-ins and mails. A /64
network of IPv6 is one caller. The API logs each refusal with the name of the limit, and never an address.
Every hour, `scripts/watch-refusals.sh` counts these lines and sends the number, and nothing else, to a
monitoring service.

1. Create a check in a service that writes to you when an hourly call does not come, or when the address with
   `/fail` at the end is called, such as Healthchecks.io.
2. Copy `.env.watch.example` to `.env.watch` with mode 600, and fill it in. Run
   `COMPOSE="docker compose -f docker-compose.prod.yml" sh scripts/watch-refusals.sh` once.
3. Copy the two `skadi-watch` files of `deploy/` to `~/.config/systemd/user/`, then run
   `systemctl --user enable --now skadi-watch.timer`.

## Testers

- **Admins:** an admin of a team or a section needs a second factor: an authenticator app or a passkey. Until then the
  account has the rights of an athlete, and the app says so and links to "Perfil". This holds for the first
  account too. `ADMIN_SECOND_FACTOR=false` in `.env` turns the rule off, for example while a lost factor is
  replaced.
- **Add:** invite the address from the team page. For somebody without a team, use the command above. Send them
  the [text for testers](tester-notice.md) first. The team page says whether the mail left, failed, or expired.
- **New teams:** only somebody whom you allow creates a team. An account from the command above is allowed, and so
  is everybody who owned a team before 1.12.0. For anybody else, run `... skadi.auth.console allow-teams
  ana@example.org`. `deny-teams` takes it back, and the teams that exist stay.
- **Lost phone:** a recovery code replaces the code of the app once. Without one, talk to the person by a way that is
  not their mail, then run `... skadi.auth.console reset-factor ana@example.org`. It removes the second factor and
  ends every session.
- **Remove:** take the person out of the team, then block the account in "Administração", or run
  `... skadi.auth.console disable ana@example.org`. It ends every session. `enable` undoes it. A person deletes the own account and its data in the app.

## Results and the language model

Both are off after a new installation.

1. Put `RESULTS_FETCH=true` in `.env` and run the `up` command again. The worker then reads public lists after a race,
   and the page that an athlete gives.
2. Put `LLM_DEFAULT_API_KEY` in the same `.env`, which has mode 600. It turns on the cheapest Gemini model with 10 calls
   in a day. `LLM_DEFAULT_PROVIDER`, `LLM_DEFAULT_MODEL`, and `LLM_DEFAULT_DAILY_BUDGET` change that. Gemini counts its
   quota for each Google Cloud project, so a key of the same project shares it with sports-scraper.
3. "Administração", "Modelos" shows the model, and "Testar" asks one small question. A choice on that page comes before
   `.env`. It can bring its own key, which is stored encrypted, or use the one of `.env` for the same provider.

Set a limit of money at the provider too. A key belongs only in `.env` or on that page, never in a chat or an issue.

Without a model, lists with known column titles still work.

## Upgrade and rollback

1. Run `sh scripts/backup-offsite.sh`.
2. Keep the old `release.env` as `release.env.old`, and download the new one.
3. Run the `up` command of step 4. The `migrate` container updates the database first.

A release before 1.12.0 lets everybody with an account create a team.

**After the upgrade to 1.14.0:** each admin opens the own vault once, the admins compare their fingerprints again, and one
of them creates a new team key. From then on the team uses [protocol 2](../protocol/README.md#9-protocol-2-two-secrets).
Athletes who shared data are asked again. The mail server has to support TLS 1.3.

**After the upgrade to 1.17.0:** nothing has to be done. A section whose admins should open the data of their races gets
a key of its own on the page of its keys, after they compared their fingerprints. Athletes who shared data for these races are asked again.

To go back, stop the stack, put the old `release.env` in place, and restore the backup from before the upgrade
([restore](#restore)). An older release cannot read a newer database.
A release before 1.17.0 knows no passkeys: an account with only a passkey then signs in with its password alone, and
its admin rights stay closed until it sets up an authenticator app.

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
| 2026-12-29 | `skadi-20261229T163220Z` from the bucket | Opened and restored into a throwaway database. The data equals the server |
| 2026-12-30 | Two made on the machine before the upgrade to 1.14.1 | Both restored into a throwaway database, and the data equals the server. The first was also moved to 1.14.0 and restored again, as the way back |
| 2026-12-30 | Made on the machine before the upgrade to 1.15.0 | Restored into a throwaway database, and the row counts equal the server |
| 2026-12-30 | Made on the machine before the upgrades to 1.16.1 and to 1.17.1 | Each restored into a throwaway database, and the row counts equal the server. The new version was started on the copy first, and the upgrade changed no count |
