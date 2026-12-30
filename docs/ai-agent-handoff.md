# AI Agent Handoff

Living snapshot for the next agent. The backlog is [issues.yml](issues.yml). Guardrails are the
`docs/guardrails` submodule.

## Delivery status

| Item | Status |
|------|--------|
| `SKA-001` Bootstrap | Done |
| `SKA-002` Protocol | Done. [protocol/README.md](../protocol/README.md), schemas, and vectors |
| `SKA-003` Accounts and teams | Done. `api/src/skadi/auth/`, `api/src/skadi/teams/` |
| `SKA-004` Catalog | Done. `catalog/` copies sports-scraper every 15 minutes and reviews the full list daily |
| `SKA-005` Vault | Done. `vault/` stores ciphertext, public keys, and the signed log |
| `SKA-007` Season | Done. `season/`, with prices in cents |
| `SKA-006` Score and history | Done. `scoring/` gives parts from 0 to 1, and a client multiplies by weights. `history/` |
| `SKA-008` Social | Done. `social/`: votes, ratings, trips |
| `SKA-009` Notices | Done. `notices/`: app, mail, Web Push without content, calendar feed |
| `SKA-010` Results | Done. `results/`: matched rows only, names to look for, statistics |
| `SKA-011` Review fixes of 1.0.0 | Done in 1.1.0 |
| `SKA-012` Merged races | Done in 1.1.0. `catalog/merge*.py` |
| `SKA-013` Protocol 1.1 | Done. T2: `vault/handover.py` signs a new audit key with the old one, and `GET /me/audit` lists `handovers` |
| `SKA-014` Feed resume cursor | Done. `watermarks.cursor`. Scraper 1.9.0 and older refuse the cursor alone, and the read then goes by time |
| `SKA-015` Dependabot git registry | Done. `.github/dependabot.yml` |
| `SKA-019` First test deployment | It runs and is open. T2 stays open until a passkey, a push, and the installed app were tried on a phone |
| `SKA-020` Owner, sections, shown profile | Done. `teams/access.py` (`Lead`, `Owner`, `Access.require`), `teams/section_routes.py`, `teams/profile_routes.py`, `teams/photo.py` |
| `SKA-022` League | Done. `league/` (`ranking.py` has the one query of the boards, `race.py` the checks of a race) |
| `SKA-023` Circuits and refunds | Done. `circuits/`, `refunds/` (`keep.py` deletes the documents, `close.py` has the order of the states), protocol 1.2 |
| `SKA-021` Results from public lists | Code done in 1.5.0. `lists/` (sites, download, layout, match). On at the test server since 2026-12-30 (`RESULTS_FETCH=true`). `SKA-021-T3` stays open until a race shows its results without an import |
| `SKA-024` Optional name, address by choice | Code done in 1.8.0. `auth/labels.py`, `teams/address_routes.py`. T3 waits for a second person to read `tester-notice.md` |
| `SKA-025` Fixes of the list reader | Done in 1.8.0. `result_refusals` keeps a rejected match away |
| `SKA-026` Link of the own result | Done in 1.8.0 |
| `SKA-027` Stored ranking | Done in 1.8.0. `scoring/stored.py` |
| `SKA-028` AGPL and the closed tunnel | Done in 1.8.0 |
| `SKA-029` Move to MidgardApps | Done in 1.8.1 and 1.8.2. The images are private packages of the organisation |
| `SKA-030` Hardening before the address opens | Done in 1.9.0. `flood.py` (all requests), `auth/throttle.py` (`one_caller`), `scripts/watch-refusals.sh` |
| `SKA-031` Second factor | Done in 1.10.0 and 1.11.0. `auth/factor*.py`, `auth/recovery.py`, `auth/challenges.py`, `teams/access.py` (`make_access`). `docker-compose.prod.yml` turns `ADMIN_SECOND_FACTOR` on, and `scripts/check-production.sh` proves it. The code default stays off |
| `SKA-032` Attack test | Done in 1.10.0. Two scanners and hand-written attacks against a local copy; three findings, each an internal error without a leak, fixed (`tests/test_value_limits.py`, `on_unstorable` in `errors.py`, `tests/test_same_instant.py`). A route that looks for its row before it creates one takes `lock_team` or `lock_athlete` first |
| `SKA-033` Who creates a team, state of invitations | Done in 1.12.0, with the screens in 1.12.1. `auth/accounts.py` (`may_create_teams`), `teams/invitations.py` (`states`). The state comes from the job of the mail, which `queue.prune` keeps as long as an invitation lives (14 days): change both together |
| `SKA-034` Roles of a section | Done in 1.13.0. `teams/access.py` (`belongs`, `require_place`), `scoring/saved.py` and `scoring/paged.py` (team or section), `social/again.py`, `season/part.py` (who ran a race) |
| `SKA-035` Both times of a run, calendar in production | Done in 1.13.0. `league/keep.py` (`_older` replaces a run of an older app), `scripts/calendar-stub.py` |
| `SKA-036` App admins, new devices, common passwords | Done in 1.14.0. `admin/` (`access.py` has the only check), `auth/devices.py`, `auth/common.py`. The screens come with skadi-web 1.12.0 |
| `SKA-037` Own model, page of an athlete | Done in 1.14.0. Since 1.15.0 the environment can name a default model (`LLM_DEFAULT_*`), and the choice of an app admin comes first. `llm/` (`choice.py` has the key and the budget, `layouts.py` the answers), `results/pages.py`, `lists/addresses.py` (public addresses only) |
| `SKA-038` Protocol 2 | Done in 1.14.0. `Sealed.kem_ciphertext` marks it, because another `version` would break API v1. `tests/vectors_2.py`, `tests/devices_2.py` |
| `SKA-042` Simpler criteria and terms, statistics of a section | Done in 1.16.0, with the screens in 1.16.1 |
| `SKA-039` Key of a section | Done in 1.17.0. `vault/target.py` says whose key is right, `vault/ending.py` ends keys and asks again (`follow` after a race changed section), `vault/section_key_routes.py`, protocol section 10 |
| `SKA-040` One race for two sections | Done in 1.17.0. `season/choice.py` (which entry), `season/changes.py`, `season/settled.py` (a section goes, two races join) |
| `SKA-043` Passkey as second factor | Done in 1.17.0. `auth/passkeys.py`, `auth/webauthn.py` (the only user of `fido2`), `auth/factor.py` (`methods`, `prove`) |
| `SKA-016` Mutation run | Done. The run of 2026-12-29 on `main` passed all 18 parts and the gate: 83.62 % (floor 70). The longest part took 2 hours of the allowed 4 |
| `SKA-018` Findings of the 1.1.0 review | Done in 1.2.0. `auth/accounts.py`, `catalog/merge.py`, `paging.py` |

## Commands / CI

`sh scripts/check-ci-local.sh` runs every gate. Only its last line, `check-ci-local passed`, means
success. The test database is on port 54331 (`api/docker-compose.test.yml`).

Pinned reusable workflows: `commondevops` v6.33.0, `containerdevops` 6.27.0, `pydevops` 4.1.0.

Jobs and where they run:

- `ci.yml`: `python-quality` with `vulture_deptry_gate` and `hypothesis_profile: ci`.
- `ops.yml`: docs, `common-policy`, `common-migration`, pins, scaffold, threshold drift, suppressions.
  The migration job upgrades a database seeded with rows from the last tag, then replays the new
  migrations down and up. Its steps are `scripts/migration-step.sh`; the rows come from
  `api/scripts/migration_rows.py`, which reads the schema, so a new table needs no change.
- `images.yml`: lint, build, scan, Compose smoke with header checks, `common-image-guard`, and `required`.
  `release.yml` calls it on a tag, so one run publishes and signs the image and writes the digests
  into the release. The `release: published` trigger is not used.
- `release.yml`: `common-version-preflight` first (`pyproject.toml`, `__init__.py`, `openapi.json`,
  and the changelog heading must equal the tag). Change the version in all four.
- `mutation-python.yml`: weekly, floor from the guardrails profile. A new function needs a part: `tests/test_mutation_parts.py` checks it.

- `ops.yml` also calls `common-tenant-outsider` (APP-TENANT-002). `scripts/tenant-start.sh` starts the
  stack and `api/scripts/tenant_seed.py` writes `.cache/tenant-seeds.json` through the public routes.
  Open and unproven routes, each with a reason, are the inputs of the job in `ops.yml`; the local gate
  runs the job through `scripts/run-ops-local.sh` on ports 18010 and 18011 and its own subnet. A new route needs a seed or a reason. Cases that need two identities in one
  request are in `tests/test_isolation.py`.
- Backup: `scripts/backup.sh DIR` and `scripts/restore.sh DIR` (`RESTORE_DB=name` restores into a scratch
  database). `scripts/check-backup-restore.sh` fails when a store of Compose is not in them, and the
  `backup` job (`scripts/restore-check.sh`) restores all three stores and compares the rows.

The local gate runs `scripts/run-ops-local.sh` for `ops.yml` and `release.yml`, and prints
`skipped: <job> (reason)` for each job that only GitHub can run.

## Conventions

- One-line docstrings. Routes receive `Db` and `App` from `skadi/deps.py`.
- Errors are `ApiError(status, code, title)`. Clients use the code, people read the Portuguese title.
- A route that an admin of a section may use takes `Lead` and then calls `access.require(entry.section_id)`.
  Personal data and the team key stay with `Admin`. A new team route also needs a row in `tests/test_roles.py`, which
  calls every route as stranger, athlete, admin of a section, and admin of the team.
- Scores and criteria are for those who decide about a race. An athlete gets 403, never a hint.
- `priority` and `quality` stay in version 1 of the API, ignored and always 0. `Interest.priority` too. The preset `mixed` stays legal and is stored as `own`.
- `users.alias` always holds something. Without a chosen name it is a label from `auth/labels.py`, and
  `alias_chosen` says so. Never put the address of a member in an answer without `address_consent`.
- A table that changes a score belongs in the fingerprint of `scoring/stored.py` (`_seen`).
- Logs use an allow list in `skadi/logging.py`. Add a field only when it can never hold personal data.
- A team route takes `Member` or `Admin` from `skadi/teams/access.py`. Outsiders get 404.
  `tests/test_isolation.py` reads the OpenAPI file and calls every team route as an outsider.
- Work that can fail or wait is a job: add it to `HANDLERS` in `jobs/worker.py`.
- `uv run pytest -n 8` gives each process its own database and is four times faster.
- Run `scripts/export_openapi.py` after a route changes.
- Lock order (K6): `lock_team`, races (a merge only), athletes by id (`lock_athlete`, `lock_athletes`),
  the envelopes of each athlete (`lock_envelopes`), then data requests. `tests/locks.py` records the
  statements, and `tests/test_lock_order.py` fails on a request that breaks the order.
- A list that can grow takes `Paging` from `skadi/paging.py`: `limit` 1 to 500 and an opaque `cursor`.
- Test helpers are top-level modules (`from kit import ...`), never named like a stdlib or installed
  module. `tests/` is not a package.
- Never add an inline suppression comment for ruff, pylint, or mypy. Reshape the code (a `BeforeValidator`
  function instead of a decorated method, for example, keeps vulture quiet).
- Generate a migration in `api/` with `alembic revision --autogenerate --rev-id 000N`.
- Code that decrypts lives only in `api/tests/reference.py`. Never add it to the service.
- A released vector file never changes. A new format gets a new file.

## Known pitfalls

- The repository moved to `MidgardApps`; the shared workflows stay with `pirlruc`. Their CI images are private packages, so
  the calls of `python-quality` and `common-supply-chain` pass `container_username` and the secret `GHCR_READ_TOKEN`,
  which exists for Actions and for Dependabot.
- An image name takes lower case only, and `github.repository_owner` is `MidgardApps`. Write `ghcr.io/midgardapps/...`,
  pass `github_owner: midgardapps` to `container-publish`, and let the `*-handoff` job of `images.yml` push the image for the scan, until [containerdevops 406](https://github.com/pirlruc/containerdevops/issues/406) is fixed. The ruleset of `main` requires the `*-scan` checks by name.
- Check a signature with `gh attestation verify oci://ghcr.io/midgardapps/skadi-api:<version> --repo MidgardApps/skadi-api
  --signer-repo pirlruc/containerdevops`. The shared publish workflow signs, so its repository is the signer.
- The web app needs the released contract of this API, and the production stack here pins a released web app. So a
  feature takes three releases: this API, skadi-web, then a patch here with the new web image. 1.7.1 is such a patch.
- `.grype.yaml` ignores two notices without an Alpine fix, for exact package versions, until 2027-01-13 (SKA-041).
  Remove it with its deviation when Alpine has the fixes.
- Jobs that are due at the same instant run in no fixed order. A test must not expect the last mail to be a certain
  one if two can wait: call `town.work()` before the second cause, or search for the subject.
- The hosted typecheck, radon, and pylint runs include the tests, so a long test module can fail the
  maintainability gate. Split tests by subject. The average of all files is 60.1 and the limit 60.0 (2026-12-30), so
  a new module has to be better than the average. The hosted check leaves `scripts/` out of the average, and so does
  `scripts/check-quality-density.py`. A dense module without one comment about a reason scores about 10 points lower.
- Every service in Compose needs a health check. The hosted Compose version refuses to wait for one
  without it, while 5.8 accepts it.
- BuildKit of Docker 28, which CI uses, gives a folder made by `COPY --chmod` the mode 0755. So the
  Dockerfile copies the folder above `/tmp`. Newer versions hide the mistake.
- `ops` checks read the private guardrails repository with the Actions secret `GUARDRAILS_READ_TOKEN`.
  Dependabot runs cannot see it, so they use the Dependabot secret `DEPENDABOT_GITHUB_TOKEN`.
- The repository needs access to the private CI images. It is set.
- The local gate uses the ports of a running stack. Set `WEB_PORT`, `API_PORT`, and `MAILPIT_PORT` to
  other values when one runs on the same computer.
- Compose takes the web app from its released image. To test an unreleased one, build it and set
  `SKADI_WEB_IMAGE`.
- The OpenAPI comparison and the migration check run from the pinned `commondevops`. The local gate
  fetches that commit into `.cache/commondevops`.
- dockle reads a module named `settings.py` as a credential file, so the settings module is `skadi/config.py`. Do not
  add `dockle_accept_files`.
- In the mutation run a survivor runs every test that reaches it, and mutmut starts with the fast mutants, so an
  early pace says little. The run tests four mutants at once, each with a database of its own
  (`tests/databases.py`). The slowest part took 102 minutes on four local processors. Try one part with
  `cd api && uv run mutmut run --max-children 4 'skadi.tokens.*'`.
- The tests hash passwords with little work (`service_hash` in `tests/conftest.py`). That fixture gives a hash
  with the real parameters to the test that checks them.
- mutmut runs the tests from a copy in `api/mutants/`. A test that reads a file next to it needs that file in `[tool.mutmut] also_copy`, or every shard fails at the first run (openapi.json, then the Dockerfile, on 2026-12-23; SKA-016). A local run leaves `api/mutants/`, which mypy then reads as a duplicate module: delete it before the gate. The source in that copy also holds the mutants (`..._mutmut_3`), so a test that reads the source must read `api/src` of the repository. `main` passed every check and the mutation run still failed, so start one part locally after a change of such a test.
- The licence gate of python-quality matches every installed package, also this one. So `ci.yml` installs only the
  dependencies and adds `src` as a path. The deny list keeps AGPL-3.0, because SC-LIC-005 asks for the org list.
- A test that moves the schema takes the fixture `migrations`. It closes the pool, because a statement prepared
  before the type `citext` was made again fails in a later test.
- Docker on the development machine (2026-12-23): Docker Desktop for Linux stops the engine whenever its window process crashes, which happened six times in one day. The host engine (`DOCKER_CONTEXT=default`) is stable, but its containers resolve names through the home router and the Trivy container of the pinned containerdevops script cannot download its database. Until containerdevops#384 lands (SKA-016-T2), set `"dns"` in `/etc/docker/daemon.json` or use Docker Desktop.
- The local gate runs the tools of `api/uv.lock`; CI runs the ci-python image, whose versions can differ.

- The smoke file puts `web` behind a profile, so the gate no longer calls the web app.
- Docker Desktop can stop its daemon during a long run. Wait about 40 seconds and bring the test
  database back with `docker compose -f api/docker-compose.test.yml up --wait -d`.
- Protocol 1.1 lives in `protocol/README.md` section 7 and `api/tests/vectors_1_1.py`. Regenerate the
  file with `cd api && PYTHONPATH=tests uv run python tests/vectors_1_1.py`. The handover of the
  audit key (7.8) is in `vault/handover.py`; the web app has to follow it before anybody changes the key.
- The catalog sync goes on from `watermarks.cursor`. The daily review empties it and sets the time back by a
  day, because a calendar restored from a backup counts again from an older number.
- `scripts/check-production.sh` runs `docker-compose.prod.yml` with a stand-in at the address of the tunnel.
  A new service there needs a fixed place in one of its networks, and never a port.
- The API may talk to the calendar (`catalog`) and to nothing outside. A call to the internet is a job of the worker.
  `scripts/check-production.sh` proves both.
- The vectors of protocol 2 need fixed ML-KEM values, and the Python library takes no fixed randomness. So
  `tests/kem_v2.json` holds values that `@noble/post-quantum` made, and Python checks them.
- A name server can answer twice with different addresses. `lists/addresses.py` asks once and connects to the address
  that it checked. Never open an address that a person gave with another client.
- The second factor of an account has a lock of its own (`factor_keys.hold`), before any row of a method. The row of the
  account would clash with the lock of a team, which some requests take after the proof.
- The number of a section key goes on after the key was removed (`removed_at`). Otherwise an answer for the old key 1
  would pass for the new one.
- Two entries of one race are made at the same instant in the tests, so compare them as sets.
- An older release cannot read a newer database, so the way back from an upgrade is the backup.
- `scripts/watch-refusals.sh` counts lines of the log by their event name (`login_refused`, `attempts_blocked`,
  `requests_blocked`). `scripts/check-production.sh` checks the count against a running stack.
- The browser tests of skadi-web send up to 1600 requests in a minute from one address, so their stack sets
  `REQUESTS_PER_MINUTE` to 0. With 600, most of them failed (2026-12-29).
- An admin without a second factor has `role == "athlete"` in `Access`, and `locked` says why. So a new route that
  shows more to admins needs no check of its own. `tests/test_factor_admins.py` finds every admin route by itself.
- Every integer of a request needs a lower and an upper limit (`fields.Counted`, `MAX_NUMBER`), or the database
  answers a large one with an error.
- `RequestLimit` counts in the memory of the process. With a second API process, each one would count alone.
- Behind a proxy, set `TRUSTED_PROXY_NETWORKS`. Compose pins the subnet `172.29.58.0/24`; the web app
  has `172.29.58.10`.

## Recent history

- Wave 1 started on 2026-12-19 and ends with 1.0.0.
- Wave 2 (2026-12-23): PR #35 moved to guardrails 1.23.0 and the shared ops workflows. PR #50 fixed the
  review findings (lock order, merged races, paging, hash bound, trusted proxies, backups, tenant
  outsider job) and published protocol 1.1. Released as 1.1.0. The tag push publishes the image.
- Wave close: `SKA-014` (resume cursor) and `SKA-015` (Dependabot git registry) added to the backlog.

- Wave 10 (packages A and B, 1.2.0 on 2026-12-28): shared workflow pins, weekly rescan, proven restore, and the fixes of the 1.1.0 review (SKA-014 to SKA-018).
- Wave 10, package F (1.4.0 on 2026-12-28): owner, sections, and the shown name and photo (SKA-020). A photo travels as base64url without padding, like every binary field.
- Wave 10, package G (1.5.0 on 2026-12-28): results from public lists, and the layout of an uploaded list (SKA-021). A model sees column titles and masked values only. It needs sports-scraper 2.1.0.
- Wave 10, package H (1.6.0 on 2026-12-28): the league (SKA-022). Files of a run never reach the server. Only a race brings a course, and it is simplified.
- Wave 10, package I (1.7.0 on 2026-12-28): circuits and refunds (SKA-023), and protocol 1.2. The account and the receipt are sealed for the team key, and a new key deletes them. A vector file must not hold a high-entropy `*_key` value: the secret scan reads every branch.
- Wave 11 (1.8.0 on 2026-12-28): the review of wave 10 (SKA-025), optional name and address (SKA-024), link of the own result (SKA-026), stored ranking (SKA-027), AGPL-3.0-only and the tunnel profile (SKA-028).
- Move to MidgardApps (1.8.1 on 2026-12-28): links, image names, and the access to the CI images (SKA-029).
- Wave 12 (1.9.0 on 2026-12-29): limits, refusal log, and alarm before the address opens (SKA-030).
- Wave 12 (1.10.0 on 2026-12-29): second factor (SKA-031) and the findings of the attack test (SKA-032).
- Wave 12 (1.11.0 on 2026-12-29): the rule for admins on in the production stack, with skadi-web 1.9.0 (SKA-031-T2).
- Wave 13 (1.12.0 on 2026-12-29): the permission to create a team and the state of invitations (SKA-033). 1.12.1 starts skadi-web 1.10.0 with the screens.
- Wave 14 (1.13.0 on 2026-12-30): roles, criteria, and invitations per section (SKA-034), both times of a run and the calendar in production (SKA-035).
- Wave 14 (1.14.0 on 2026-12-30): app admins (SKA-036), own model and the page of an athlete (SKA-037), protocol 2 (SKA-038). It starts skadi-web 1.11.0.
- Wave 14 (1.14.1 on 2026-12-30): starts skadi-web 1.12.0 with the screens of 1.14.0.
- 1.17.0 on 2026-12-30: one race for two sections (SKA-040), the key of a section (SKA-039), a passkey as second factor (SKA-043).
  1.17.1 starts skadi-web 1.14.0 with the screens.
- 1.16.0 on 2026-12-30: no marks of a race, no preset for road and trail, statistics of a section (SKA-042). 1.16.1
  starts skadi-web 1.13.0 with the screens.
- 1.15.0 on 2026-12-30: a default model from `.env` (SKA-037-T3).

*Last updated: 2026-12-30 — 1.17.1 starts skadi-web 1.14.0. 1.17.0 lets sections work alone and takes a passkey as second factor.*
