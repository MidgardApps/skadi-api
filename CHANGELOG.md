# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.17.1] - 2026-12-30

### Changed

- Both Compose files start skadi-web 1.14.0, with the screens for two sections in one race, the key of a section, and
  the passkey as second factor.
- The text for testers says who can open shared data when a section has its own key, and what a passkey leaves here.

## [1.17.0] - 2026-12-30

### Added

- Two sections of a team can have the same race, each with its own state, price, and deadline. `POST /teams/{team_id}/season`
  adds an entry, and `entry_id` chooses one where a race has several. An athlete goes with one of them, so the budget
  counts everybody once.
- A section can have a key of its own (`/teams/{team_id}/sections/{section_id}/key`). Its admins and the admins of the
  team then open the data that athletes share for the races of that section, and nothing else.
- The key of a team and of a section name everybody who can hold it, so an athlete sees it before sharing.
- [Protocol 2.1](protocol/README.md#10-the-key-of-a-section-since-21) with its vectors.
- A passkey as second factor, at the sign-in and for confirmations, alone or next to an authenticator app.

### Changed

- With a second factor on, another method needs a proof with the first one.
- When an admin of the team leaves, the keys of the sections that this person does not lead end too.

### Security

- Two confirmations at the same instant cannot take away the last two methods of the second factor.

## [1.16.1] - 2026-12-30

### Changed

- Both Compose files start skadi-web 1.13.0, with the simpler decision about a race, the climb next to each distance, the
  statistics of a section, and the key of the second factor as text.

## [1.16.0] - 2026-12-30

### Added

- `GET /teams/{team_id}/statistics?section_id=` counts only the races that the team chose for one section. Who leads the
  section also sees what the team paid.
- A weekly check that the read tokens of this repository end within 90 days.

### Changed

- The preset for road and trail is gone, because each section has its own criteria. A team that uses it keeps its
  numbers as own criteria. A new section of another kind starts with the trail preset.
- In "interest", a race without votes now counts as one with an average vote.

### Removed

- The marks `priority` and `quality` of a race in the season, and the share of the priority in the criteria. The database
  drops both. Version 1 of the API still accepts the fields, ignores them, and answers 0. Scores change a little.

## [1.15.0] - 2026-12-30

### Added

- **Default model:** `LLM_DEFAULT_API_KEY` in `.env` turns on the model that reads the columns of lists, with the
  cheapest Gemini model and 10 calls in a day. `LLM_DEFAULT_PROVIDER`, `LLM_DEFAULT_MODEL`, and
  `LLM_DEFAULT_DAILY_BUDGET` change that. The choice of an app admin still comes first, and can use the same key.

### Changed

- `POST /admin/model/forget` returns to the model of the deployment. If only that one is left, it answers 409
  `model_of_server`.
- The image scan ignores two notices of Alpine packages without a fix until 2027-01-13 (SKA-041).

## [1.14.1] - 2026-12-30

### Changed

- Both Compose files start skadi-web 1.12.0, with the administration, protocol 2, the page of an own result, and the
  check for stolen passwords.
- The notice for testers says that a part of the hash of a new account password goes to Have I Been Pwned.

## [1.14.0] - 2026-12-30

### Added

- **App admins.** `/admin` lists accounts, blocks and unblocks them, sends a password link, says who may create a team,
  shows the invitations of every team with their state, the jobs of the service, and what each app admin did.
  `skadi.auth.console make-admin` gives the role, `Me.app_admin` shows it, and it needs a second factor. An app admin
  reads nothing of a team, and everybody else gets 404.
- **Own language model.** `/admin/model` chooses the provider, the model, its key, and a limit of calls in a day.
  Skadi no longer asks sports-scraper what the columns of a list hold. Without a choice, nothing goes to a model.
- `POST /teams/{team_id}/results/layouts` says whether the columns of an uploaded list are known, or still asked.
- **Result from an address:** `PUT /teams/{team_id}/races/{race_id}/results/me/page` lets an athlete give the page with
  the own result. The worker reads that page only, on public addresses only, and the athlete confirms the row.
- **[Protocol 2](protocol/README.md#9-protocol-2-two-secrets):** ML-KEM-768 next to P-256 for team keys, envelopes, and
  refunds. A team uses it from its next key on, and can then not go back.
- A mail when somebody signs in on a browser that the account does not know.

### Changed

- A new password that many people use is refused with 422 and the code `common_password`.
- Mail goes out over TLS 1.3 only.
- Both Compose files start skadi-web 1.11.0, with the new menus, icons, date fields, and league.

### Deprecated

- `POST /teams/{team_id}/results/layout`. It answers only for a list that is already known. Use `/results/layouts`.

## [1.13.0] - 2026-12-30

### Added

- A section ranks races itself: `GET` and `PUT /teams/{team_id}/sections/{section_id}/scoring`, `GET .../ranking`, and
  `POST .../ranking/preview`, for the admins of the section. A section starts with the criteria of its team, or with the
  preset of its kind. Only the votes of its members count, and a race chosen for another section does not clash.
- An admin of a section invites people into it (`InvitationBody.section_id` and `section_role`), and sees and revokes
  those invitations. The person is in the section at once.
- `RatingBody.again` says whether somebody would come back to a race (0 no, 1 maybe, 2 yes), together with the
  mandatory rating. `SeasonCard.review_due` and a notice ask who took part, and `GET /teams/{team_id}/reviews` lists the
  races of a year for the next season, the most wanted first. The answer counts as a vote for the next edition.
- `moving_seconds` and `descent_m` of a run.
- The release checks itself after it is published, and a monthly job lists images that a cancelled run left behind.

### Changed

- Only admins see scores and criteria: `GET /teams/{team_id}/scoring` and `/ranking` answer an athlete with 403, and
  `priority` and `quality` in the terms of a race are 0 for somebody who does not decide about it.
- An admin of a section can make somebody else an admin of it. Only an admin of the team takes those rights away.
- A vote is only for a candidate race. The candidates of a section are for its members.
- `seconds` of a training is the whole time. The boards use `moving_seconds`. Sending a training again with it corrects
  the one that an older app measured.

### Fixed

- The API reaches the calendar in the production stack, so the height profile of a race shows there.
- Somebody could sign up for a race of a section without being in it (`not_in_section`).
- Somebody could rate a race without having taken part (`not_a_runner`).
- The reminder of a deadline went to the whole team, also for a race of one section.

## [1.12.1] - 2026-12-29

### Changed

- Both Compose files start skadi-web 1.10.0. It shows the form for a new team only to an allowed account, and the
  state of each invitation.

## [1.12.0] - 2026-12-29

### Added

- `InvitationView.state` says what happened to an invitation: `sending`, `sent`, `failed`, or `expired`.
- `Me.may_create_teams`, and the commands `allow-teams` and `deny-teams` of `skadi.auth.console`.

### Changed

- With `REGISTRATION_OPEN=false`, as in the production stack, only an allowed account creates a team. Everybody
  else gets 403 with the code `team_not_allowed`. The owners of the teams that exist are allowed, and so is an
  account that `skadi.auth.console invite` creates.
- The list of invitations keeps an expired one for 30 days. Its link still ends after 14 days.

## [1.11.0] - 2026-12-29

### Changed

- The production stack turns `ADMIN_SECOND_FACTOR` on. An admin of a team or a section without a second factor has
  the rights of an athlete until the factor is on. `ADMIN_SECOND_FACTOR=false` in `.env` keeps the old rule.
- Both Compose files start skadi-web 1.9.0, which has the screens for it.

## [1.10.0] - 2026-12-29

### Added

- A second factor for an account: codes of an authenticator app, and ten recovery codes. `GET /auth/factor` and
  the `POST` routes `/auth/factor/setup`, `/confirm`, `/recovery-codes`, and `/off` manage it.
- With a second factor, `POST /auth/login` answers with a `challenge` and opens no session.
  `POST /auth/login/code` takes the challenge and a code.
- `ADMIN_SECOND_FACTOR`, off for now. With `true`, an admin of a team or a section without a second factor uses
  the app like an athlete. `TeamView.second_factor_needed` says so, and an admin route answers 403 with the
  code `second_factor_needed`.
- Passing a team on, deleting a team, and deleting an account ask for a code when the account has a second factor.
- `python -m skadi.auth.console reset-factor` removes the second factor of somebody who lost the phone.
- A mail tells the owner of an account when its password or its second factor changes, and when a recovery code
  is used.

### Fixed

- A number in a request that no column can hold gets 422. Before, `GET /me/audit?after=9223372036854775808` ended
  in an internal error.
- A text with a NUL character, which PostgreSQL cannot store, gets 422 instead of an internal error. An address
  has no control characters.
- Two equal requests at the same instant, like a double click on a slow line, both get an answer. Before, one of
  them could end in an internal error for a vote, the calendar address, the mail setting, the names for results,
  the score settings, an invitation, or the first vault. No data was wrong.

## [1.9.0] - 2026-12-29

### Added

- One caller may send 1800 requests in a minute, over all routes. Above that, the reply is 429 with the code
  `too_many_requests` and `Retry-After`. `REQUESTS_PER_MINUTE` changes the number, and 0 turns the limit off.
- The API logs a refused sign-in and a blocked caller, without the address.
- `scripts/watch-refusals.sh` and its timer: every hour, the number of refusals goes to your monitoring service.
  Many of them, or a missing call, raise its alarm.

### Fixed

- The limits count a /64 network of IPv6 as one caller. Before, each address of one internet connection had a
  count of its own.

## [1.8.2] - 2026-12-28

### Changed

- Both Compose files start skadi-web 1.8.1 from `ghcr.io/midgardapps`.

## [1.8.1] - 2026-12-28

### Changed

- The project moved to <https://github.com/MidgardApps/skadi-api>. The image is now `ghcr.io/midgardapps/skadi-api`. Versions up to 1.8.0 stay under the old name. The `$id` values of the protocol schemas stay, because they are names in a published format.
- The address in the user agent of the list reader and the image label name the new home.
- Both Compose files start skadi-web 1.8.0.

## [1.8.0] - 2026-12-28

### Added

- The name is optional. An account without one gets a neutral label, such as "Atleta 48213", and `alias_chosen`
  says which of the two it is.
- `PUT` and `DELETE /teams/{team_id}/profiles/me/address`: a member shows the address to the admins of a team, or
  takes it back.
- `link` on the own result: an `https` address that the athlete gives. The server stores it and never opens it.

### Changed

- The licence is AGPL-3.0-only. Published versions keep GPL-3.0-only.
- `email` of a member is empty until that member agrees to show it.
- The scores of a team are kept in the database and calculated only after something they depend on changed. The
  preview of unsaved settings scores the next 500 races.
- Every team has an owner in the database. The migration gives a team without one to its oldest admin.
- **The tunnel of the production stack starts only with `COMPOSE_PROFILES=internet`.** Put this line in `.env`
  before the upgrade of a stack that people use.

### Fixed

- A results page that fails no longer discards the results of the other lists of the race.
- A match that somebody deleted does not come back at the next reading.
- The leads get their notice when the results of a race are only on a site that may not be read.
- Only known age groups that appear in two rows or more reach the model, so a bib or a club does not.
- An admin of a section can confirm and delete the matches of that section.
- The number of finishers is left out when a part of the list was not read, and `robots.txt` is read again after
  a day.
- A refund that changes while its document expires is checked again before the document goes.
- A merge of two races also locks the teams that have only results, refunds, or votes for them.
- A photo with metadata behind its first scan is refused.
- An address with a slash too many answers 404 and not a redirect to `http`.

## [1.7.1] - 2026-12-28

### Changed

- The production stack runs the web app 1.7.0, which shows refunds and circuits.

## [1.7.0] - 2026-12-28

### Added

- Refunds. An athlete asks the team for the price of a sign-up, and the account and the receipt are sealed on the
  device for the key of the team (protocol 1.2). An admin approves, pays, or refuses with a reason. The sealed
  document goes 30 days after the request closes, and at the latest after 180 days.
- Circuits. The names come from the calendar, and an admin can add others for the team. `GET
  /teams/{team_id}/circuits/results` shows the races of a circuit in a year with the results of the athletes.
- Notices `refund_requested`, `refund_approved`, `refund_paid`, `refund_refused`, and `refund_again`.

### Fixed

- The published schema of the log names the action `merged`, which the server has written since 1.1.0.

## [1.6.0] - 2026-12-28

### Added

- The league of a team, which a member joins and leaves at any time. Leaving deletes the runs. Trainings and
  races have boards of their own: distance, climb, the fastest kilometre, 5 km, 10 km, half marathon, and
  marathon, other road races, trails by length, the longest run, the number of runs, weeks in a row, and the
  steepest run. They are for all time, a year, or a month, and for the team or a section.
- A device sends the day, the surface, the distance, the climb, and the times of a training, and nothing else. A
  race also brings a simplified course, and only for somebody who signed up, on its day, near its place, and
  with its length. A confirmed result wins over the time of the watch.
- An admin takes an impossible run out of the boards, with a reason that the athlete reads.

## [1.5.0] - 2026-12-28

### Added

- The worker finds the results of a race on its own, for athletes who gave the names that lists use for them. It
  reads three sites that allow it, keeps only the rows of those athletes, and asks the athlete when a match is
  not certain. It is off until `RESULTS_FETCH=true`.
- `POST /teams/{team_id}/results/layout` says which column of an uploaded list holds what. The browser sends
  titles and masked values, never the list. It needs sports-scraper 2.1.0 with a model.
- Notices `result_added` and `results_unread`.

### Changed

- The Compose files start skadi-web 1.4.0.

## [1.4.0] - 2026-12-28

### Added

- A team has an owner, who is one of its admins. Only the owner ends another admin, passes the team on, or
  deletes it. A team from before belongs to its oldest admin, and so does one whose owner leaves.
- Sections, such as road and trail, with admins of their own. They run the races, enrollments, costs, and
  results of their section. The key of the team, and with it the personal data, stays with the admins of
  the team. A race without a section belongs to the whole team.
- A member can show a name and a photo to one team, after reading what that means, and take both back at any
  time. The server refuses a photo with metadata.

## [1.3.0] - 2026-12-28

### Added

- `AUDIT_SECRET` can change. With the old value in `AUDIT_SECRET_PREVIOUS`, the service signs the new key
  with the old one, and `GET /me/audit` lists every change in `handovers` (protocol 1.1, 7.8).
- `docker-compose.prod.yml` runs Skadi behind a Cloudflare tunnel without an open port, and
  [docs/production.md](docs/production.md) has the first start, the upgrade, the rollback, and the move to
  another server. Each release has a `release.env` with the digest of its image.
- `scripts/backup-offsite.sh` stores an encrypted backup in a bucket every night. The machine cannot open or
  change a stored copy, and a missing call to your monitoring service reports a failure.
- `python -m skadi.auth.console` invites, disables, and enables an account.
- `SCRAPER_API_TOKEN` for sports-scraper 2.0.0, which will ask for a login.

### Changed

- The sync reads the change feed of the calendar on from its cursor instead of from a time, so it neither
  repeats an hour nor depends on two clocks. It still reads by time on its first run, once a day, and when
  the calendar refuses the cursor, as sports-scraper 1.9.0 and older do.
- The stacks start skadi-web 1.2.0.

## [1.2.0] - 2026-12-28

### Security

- The image no longer contains SQLite, which has two new High advisories without a fix (CVE-2026-154739 and
  CVE-2026-154740). The service never used it.
- Whoever proves an address chooses the password of its account. Before, a stranger could register the
  address of somebody else, and the password of the stranger worked once the owner opened the mail link.
  `POST /auth/verify` takes an optional `password`. Without one the account has no password, and its owner
  asks for a new one by mail.
- An invitation takes over an account that nobody confirmed, and a password reset ends older mail links.
- Invitations and the links of repeated sign-ins have mail limits: 100 invitations per hour for one admin,
  5 per day to one address, and 5 links per hour.
- A person has at most 10 browsers that receive pushes, because the worker calls them one after the other.
- An envelope that expired is no longer written down as exported.

### Added

- `rescan.yml`: every week it scans the released image, checks its signature, and reads the end-of-life
  dates of Python and Postgres and the review dates of the deviations.
- The `backup` job restores a fresh backup of a stack with rows and compares every table, from the dump
  and from the volume (INFRA-DR-005, INFRA-DR-008).
- `SUBNET` and `WEB_ADDRESS` move the network of the stack when another one already uses it.

### Changed

- The race list is cut into pages by the database. The cursors of races and of the ranking name the last
  race of the page and belong to one filter, so a race that appears between two pages repeats nothing.
- The backup of the volume is a `pg_basebackup`, which is consistent while the database runs. Before, it
  was a `tar` of the files. `restore.sh` reads only the new format.
- Every service has a process limit, a log limit, and an init process. Postgres starts as its own user,
  with a read-only root and no capability (DOCKER-COMPOSE-005, DOCKER-COMPOSE-007).
- FastAPI 0.168.4 and smaller development updates. Dependabot proposes no new Python or major Postgres,
  because each is a migration of its own.
- Postgres 18.7. Reusable workflows moved to commondevops v6.33.0, containerdevops 6.27.0, and pydevops
  4.1.0.

### Fixed

- A merge of two races that cannot run yet is read again for up to a week. Before, the sync moved past it
  after an hour, and the teams stayed on a race that the calendar no longer had. A merge that rolls back
  no longer drops the news that came before it.
- A merge uses the distances that the calendar names. Before, it compared names and lengths, so a
  corrected distance could lose its enrollments.
- Moving several enrollments, and deciding about a race, lock the team first and the athletes in one
  order, so two admins cannot block each other.
- A push tries every address of the push service, IPv4 first. Before, it tried one, often without a route.
- A mail server on port 465 works, with TLS from the first byte.
- A distance that a race no longer has leaves the choice of the team. Before, nobody could sign up when the
  team had chosen only that one.
- Two clicks on a rating, an import of the history, or the deletion of a race no longer give a 500.
- A trip needs a time zone, a slash after `PUBLIC_URL` no longer doubles in links, and an odd
  `Content-Length` no longer gives a 500.
- Two registrations of one address at the same time both get the usual reply. One of them got a 500.
- Dependabot can clone the private submodules, so security updates open pull requests again.
- The mutation job copies the `Dockerfile` that a test reads, runs on Python 3.13 as every other gate, and
  no longer fails on a mail test that kept the record of its first run.

## [1.1.0] - 2026-12-23

### Added

- Protocol 1.1, trust in keys: section 7 of `protocol/README.md` and `protocol/vectors/v1.1.json`.
  Clients compare user-key fingerprints, check an opened team key against the listed one, keep a
  rollback rule for vault backups, and check the address and expiry of an envelope before decrypting.
  Version 1 and `v1.json` do not change.
- The audit action `merged` and the notice `race_merged`: when the calendar merges two events of one
  race, team data (selection, votes, ratings, enrollments, trips, results, envelopes) moves to the
  surviving race, and the people of the team get a notice.
- `limit` and `cursor` on the race list (answer in `X-Next-Cursor`) and on the ranking and its
  preview (`next_cursor`). A request without them gets up to 500 rows, as before.
- Errors `413 too_large` (a body over 4 MiB), `503 busy` with `Retry-After` (every password hash slot
  is in use), and `500 internal_error`, which logs only the exception type.
- Settings `TRUSTED_PROXY_NETWORKS`, `PASSWORD_HASH_SLOTS`, `PASSWORD_HASH_WAIT_SECONDS`, and
  `CATALOG_SYNC`.
- `scripts/backup.sh`, `scripts/restore.sh`, and `scripts/check-backup-restore.sh`: the database, the
  volume, and the secrets file, restored in the local gate into a scratch database.
- A `tenant-outsider` job in `ops.yml` (APP-TENANT-002) with `api/scripts/tenant_seed.py`, and tests of
  paths that mix two teams, athletes on admin routes, and the sessions, envelopes, and questions of
  another account.

- A migration check in CI: a database with rows from the last release is upgraded, and the new
  migrations replay down and up.
- A weekly mutation workflow with one job per package.
- `vulture` and `deptry` gates, a derandomized Hypothesis profile, and the reporting contact and
  disclosure timeline in `SECURITY.md`.

### Changed

- Every route that changes members, envelopes, or data requests takes its locks in one order: team,
  races, athletes by id, envelopes, then requests. Two requests can no longer deadlock.
- Asking again after a team key retires updates the open request instead of failing with a conflict.
- A job whose lease expired six times is marked dead. A calendar cursor that repeats stops the read.
- A race that the scraper drops from a stage closes its sharing (K7).
- Times in request bodies must carry a time zone.
- Password hashing runs with explicit Argon2id parameters (3 passes, 64 MiB, 4 lanes) in a bounded pool.
- A login is limited per address and e-mail pair (20 per hour). The proxy count `TRUSTED_PROXIES` is
  deprecated for the list of networks; Compose pins its subnet and the address of the web app.
- A calendar review that would withdraw more than half of the copied races is skipped and logged.
- The scheduler can be turned off with `CATALOG_SYNC=false`, as the Compose smoke run does.
- Phone sessions end after 180 days. `SMTP_USER` needs `SMTP_TLS=true`. Push delivery connects to the
  address it checked and reads only the status, and a failed subscription no longer stops the others.
- The API image does not write access logs. Migrations set `lock_timeout`, and `citext` is pinned.
- Reusable workflows moved to commondevops v6.31.0, containerdevops 6.26.0, and pydevops 4.0.3;
  guardrails and the scaffold to 1.23.0.
- The license deny lists add the licenses that cannot join a GPL-3.0-only work.
- A tag push publishes the signed image and writes the digests in the same run.
- `ops.yml` calls `common-policy`, and the OpenAPI check runs from the pinned script.
- The local gate names each job that only GitHub can run.

### Removed

- The copies of `openapi-diff.sh` and `fetch-verified.sh`, and the `api/.gitleaks.toml` link.

## [1.0.0] - 2026-12-20

### Added

- The Compose file also starts the web app, so one command runs the whole product.
- The protocol names every field of the vault content, for clients that share a vault backup.

### Changed

- Compose trusts one proxy by default, which is the web app. Set `TRUSTED_PROXIES=2` behind another.

## [0.1.0] - 2026-12-19

### Added

- Service skeleton with health checks, problem documents, allow-listed logs, a Compose stack,
  and the local gate.
- Encryption protocol, version 1, with JSON schemas and known-answer vectors.
- Accounts with e-mail verification, password reset, and throttling. Browsers use a cookie and
  mobile clients use rotating tokens.
- Teams, invitations, and roles.
- A worker with a job queue that sends mail and deletes stale rows, and its health check.
- A copy of the race calendar that reads only what changed, the news of each race, height profiles,
  and races that a team adds itself.
- A season per team: chosen races with deadlines and subsidies, sign-up, kept prices, shared costs,
  and a budget.
- Notices in the app, by mail, and by Web Push, with settings for each person, and a private calendar
  feed. No message holds personal data.
- Encrypted envelopes with personal data for one race. They are deleted when the athlete is enrolled,
  revokes them, or changes the distance, when they expire, and when an admin leaves. Each athlete has
  a signed log of every access.
- Votes, ratings for each edition, and shared cars and lodging.
- Import of past races since 2022, matched to race series with a queue for open questions.
- A score for every race with four presets, own criteria, a breakdown, and a penalty for close dates.
- Results that athletes enter or that a client matches, a question for unsure matches, and statistics
  of athletes, best times, and years. Rows of people outside the team are refused.
