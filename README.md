# skadi-api

API for running and trail running teams in Portugal. A team ranks races, plans a season, and enrolls
its athletes. The public race facts come from
[sports-scraper](https://github.com/MidgardApps/sports-scraper).
[skadi-web](https://github.com/MidgardApps/skadi-web) is the web client.

**Personal data:** names, identity numbers, and medical dates are encrypted on the athlete's device.
This service stores only ciphertext that it cannot open.

## Run it

You need Docker and the address of a sports-scraper API.

```sh
cp .env.example .env   # then set the secrets and SCRAPER_API_BASE_URL
docker compose up --wait --build
```

Open <http://127.0.0.1:5183>. The API is on port 8010. With `SKADI_API_IMAGE` set to a released image,
such as `ghcr.io/midgardapps/skadi-api:1.0.0`, leave out `--build`.

The example file starts a test mail server. Read its mail at <http://127.0.0.1:8025>.

This stack is for your own computer. To run Skadi for other people, follow
[docs/production.md](docs/production.md): a tunnel instead of open ports, invitations, and encrypted backups.

| Variable | Meaning | Default |
|---|---|---|
| `POSTGRES_PASSWORD` | Database password | required |
| `SESSION_SECRET` | Keys the token digests. A new value signs everybody out | required |
| `AUDIT_SECRET` | Derives the keys of the audit logs, the browser pushes, the second factors, and the key of the language model. Change it only as described below | required |
| `AUDIT_SECRET_PREVIOUS` | The old value, for one day after a change of `AUDIT_SECRET` | empty |
| `SCRAPER_API_BASE_URL` | Address of sports-scraper, without `/api/v1` | required |
| `SCRAPER_API_TOKEN` | Token of this service, which sports-scraper 2.0.0 and later ask for | empty |
| `PUBLIC_URL` | Address people open. Links in mail use it | `http://127.0.0.1:5183` |
| `COOKIE_SECURE` | Send cookies only over HTTPS | `true` |
| `TRUSTED_PROXY_NETWORKS` | Networks (CIDR, comma-separated) of the proxies that may write `X-Forwarded-For`. A request from any other address counts as itself | the web app, `172.29.58.10/32`, in Compose |
| `TRUSTED_PROXIES` | Deprecated count of proxies, for the private networks. Use the list | `0` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | Mail server | host required, port `587` |
| `SMTP_TLS` | Encrypt: TLS from the first byte on port 465, else STARTTLS. Required when `SMTP_USER` is set | `true` |
| `REQUESTS_PER_MINUTE` | Requests of one caller in a minute, over all routes. Above it the reply is 429. An IPv4 address or a /64 network of IPv6 is one caller. `0` turns it off | `1800` |
| `PASSWORD_HASH_SLOTS` | Password hashes that may run at once, 64 MiB each. Without a value: a quarter of the memory, at most one per processor, 1 to 16 | derived |
| `PASSWORD_HASH_WAIT_SECONDS` | How long a request waits for a slot before `503 busy` | `2` |
| `CATALOG_SYNC` | With `false`, the scheduler does not read the calendar | `true` |
| `RESULTS_FETCH` | With `true`, the worker reads public result lists after a race, and the page that an athlete gives, as described below | `false` |
| `LLM_DEFAULT_API_KEY` | Key of the model that reads the columns of lists, until an app admin chooses a model in the app. Without a key and a choice, no model is asked | empty |
| `LLM_DEFAULT_PROVIDER`, `LLM_DEFAULT_MODEL` | `gemini`, `anthropic`, or `openai`, and a model of it. Without a model, the cheapest suggestion | `gemini`, empty |
| `LLM_DEFAULT_DAILY_BUDGET` | Questions to that model in a day (UTC), at most 1000 | `10` |
| `MAIL_FROM` | Sender of every mail | `Skadi <skadi@localhost>` |
| `REGISTRATION_OPEN` | With `false`, only an invited address can create an account, and only an allowed account a team | `true` |
| `ADMIN_SECOND_FACTOR` | With `true`, an admin of a team or a section needs a second factor for what only an admin may do | `false` |
| `SKADI_API_IMAGE`, `SKADI_WEB_IMAGE` | Images to run | a local build, and the released web app |
| `WEB_PORT`, `API_PORT`, `MAILPIT_PORT` | Local ports of the app, the API, and the test mail server | `5183`, `8010`, `8025` |

### Results of a race

An athlete can give the names that result lists use for them (`PUT /me/result-names`). With `RESULTS_FETCH=true`, the
worker opens the results page of a race 1, 2, 4, 7, and 14 days after it and looks for these names among the
athletes who signed up. Somebody without a name is never looked for.

- **What is kept:** the rows of those athletes. The list names everybody who ran, so it stays in memory and is neither stored nor logged.
- **Which sites:** recordepessoal.pt, trilhoperdido.com, and xistarca.pt. Their `robots.txt` and terms allowed it on 2026-12-28, and each request follows the current `robots.txt`. The worker waits 2 seconds between requests and reads at most 40 pages of a race. Read the terms again before you add a site to `ALLOWED_HOSTS` in `lists/pages.py`.
- **Unknown lists:** known column titles need no help. For others, the worker asks the language model that an app admin chose which column holds what. It gets the titles and masked values, such as `Aaaa Aaaaa` for a name and `9:99:99` for a time. The answer is checked against these values and stored, so the next list of this kind needs no model.
- **Checks:** most rows must be readable, and rank and time must agree. If not, nothing is stored, and the admins get a notice to import the file by hand. A match that is not certain waits for the athlete.
- **A page that the athlete gives** (`PUT /teams/{team_id}/races/{race_id}/results/me/page`): the worker opens this address and nothing else, over HTTPS. It refuses a private address, also after a redirect, and a site whose rules forbid reading. It keeps only the row of this athlete, who has to confirm it.

### Who may do what in a team

| | Athlete | Admin of a section | Admin of the team |
|---|---|---|---|
| Vote on candidates, sign up, bring results and runs | own sections | own sections | own sections |
| Choose races, set the criteria, see the scores | | own sections | everything |
| Invite people, and name admins | | into the own sections | everywhere |
| Take the rights of an admin away, budget of the team, refunds, personal data | | | yes |

The owner is an admin of the team who can also pass it on, delete it, and take the rights of another admin away.
`tests/test_roles.py` calls every route in each of these roles.

### App admins

An app admin looks after the service, not after a team. `python -m skadi.auth.console make-admin ana@example.org`
gives the role to an account, and `remove-admin` takes it away.

- **May:** find accounts, block and unblock them, send a password link to their owner, say who may create a team, see all invitations and their state, choose the language model, and see whether the jobs run.
- **May not:** see the races, votes, results, or personal data of a team. For a team, an app admin is a stranger and gets 404. `tests/test_admin_access.py` calls every team route as one.
- **Protected by:** a second factor always, and the password with a code for each change. Another app admin and a second factor are changed on the server only, so a stolen session takes over no account.
- **Written down:** `GET /admin/actions` says who did what to which account.

### Language model

An app admin chooses the provider, the model, the key, and the most calls in a day (`/admin/model`). Only the worker
calls it, because the API has no way to the internet. The key is encrypted with a key derived from `AUDIT_SECRET`, goes
only to its provider, and is never shown again. `tests/test_model_eval.py` is the evaluation set of the question
(APP-LLM-001). The name of the model is used as typed, so choose one with a fixed version. The use follows the terms
of the provider's API: Google (Gemini API), Anthropic (Commercial Terms), or OpenAI (Services Agreement).

### League of a team

A module of this service (`api/src/skadi/league/`), because it needs the members, sections, races, and results of
the team. It has its own tables and routes, and the rest of the service calls only `move_runs`.

- **On the device:** the app reads the GPX, FIT, or TCX file and works out the numbers. The file, the heart rate, and the start time never arrive here.
- **Consent:** `PUT /teams/{team_id}/league/me` needs the number of the text that the member read. Deleting it deletes every run.
- **Times:** a run has its whole time and its moving time. A training is ranked by the moving time, and a race by the whole one or by its official result.
- **A trail** is ranked by its time for each kilometre of effort: 100 metres up count as one kilometre. So a steep course can win over a flat one.
- **Checks:** a run that no person can do, or whose numbers do not agree, is refused. What passes and is still wrong, an admin hides.

### Refunds

An athlete who paid a sign-up asks the team for the money (`POST /me/refunds`). The server knows the race, the
amount, and the state: requested, approved, paid, or refused.

- **Sealed on the device:** the account holder, the IBAN, and the receipt are encrypted for the key of the team ([protocol, section 8](protocol/README.md)). Only an admin of the team opens them, and the log of the athlete says who and when. An admin of a section cannot.
- **How long:** the sealed document goes 30 days after the request closes, and at the latest 180 days after it was sent. The amount and the state stay for the accounts of the team.
- **A new team key** makes the old documents unreadable. They are deleted, and the athletes with an open request get a notice to send them again.
- **Paid** marks the enrollment as reimbursed, with the amount as the share of the team.

### Circuits

The calendar names the circuits of some races, and an admin can add names of the team to any race. The page of a
circuit shows its races of a year and what each athlete did there. It gives no points, because each circuit has
its own rules for them.

### Second factor

After the password, an account can ask for a code of an authenticator app (RFC 6238), for a passkey (WebAuthn), or for
either of them. A code and the answer of a passkey work once.

- **Sign in:** with a second factor, `POST /auth/login` opens no session. It answers with a `challenge` for 5 minutes, and `POST /auth/login/code` takes it with a code. `POST /auth/login/passkey/options` and `POST /auth/login/passkey` do it with a passkey.
- **Passkeys:** at most ten, tied to the host of `PUBLIC_URL`. A new host makes them useless, and then the recovery codes help. The passkey that opens the vault is another one, with another user handle.
- **More than one method:** adding one needs a proof with a method that is there. Taking the last one away turns the second factor off.
- **Guessing:** 5 codes for a challenge, and 10 in an hour for an account.
- **Lost phone:** each of ten recovery codes works once in place of a code. Without one, the operator runs `python -m skadi.auth.console reset-factor ana@example.org` after talking to the person.
- **New browser:** a sign-in from a browser that the account does not know sends a mail. A cookie for each account recognises the browser. The server always chooses its value, and it is of no use for signing in.
- **Weak passwords:** a new password from a list of common ones is refused (`auth/common_passwords.bin`, hashes only).
- **Forgotten password:** the link in the mail sets a new password, and the sign-in still asks for the code.
- **Admins:** with `ADMIN_SECOND_FACTOR=true`, an admin without a second factor gets the rights of an athlete. `teams/access.py` decides this in one place.
- **Stored:** the key of the app is encrypted with a key derived from `AUDIT_SECRET`, a passkey only as its public key, and a recovery code only as a digest. When `AUDIT_SECRET` is lost, the recovery codes still work.

### Change `AUDIT_SECRET`

1. Put the old value in `AUDIT_SECRET_PREVIOUS` and a new one in `AUDIT_SECRET`, and start all services again.
2. Within an hour the worker signs the new key with the old one for every log (protocol 7.8), and encrypts the keys
   of the second factors and of the language model again.
3. After a day, remove `AUDIT_SECRET_PREVIOUS`.

A web app that does not know this handover tells every athlete that the log was changed. Each browser has
to turn on its notifications again, because the key of the pushes changes too. A handover proves nothing
when somebody else has the old value.

## Work on it

```sh
docker compose -f api/docker-compose.test.yml up --wait
cd api && uv sync && uv run pytest
uv run python scripts/export_openapi.py   # after a change to a route
cd .. && sh scripts/check-ci-local.sh     # every gate, before a push
```

The backlog is [docs/issues.yml](docs/issues.yml), and the notes for the next contributor are in
[docs/ai-agent-handoff.md](docs/ai-agent-handoff.md).

## License

Copyright (C) 2026 Nuno Monteiro (MidgardApps)

This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General
Public License as published by the Free Software Foundation, version 3 of the License. It is distributed in the
hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
FITNESS FOR A PARTICULAR PURPOSE. See the [GNU Affero General Public License](LICENSE) for more details.

Whoever runs a changed version for other people must offer them its source code (section 13). The link at the
bottom of every page of skadi-web does that. Versions up to 1.7.1 were published under GPL-3.0-only and keep that
licence.

SPDX-License-Identifier: AGPL-3.0-only
