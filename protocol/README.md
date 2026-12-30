# Skadi encryption protocol, version 2

This document is for people who write a client: web now, Android and iOS later. The server never
needs any of it, because it never decrypts. [vectors/v1.json](vectors/v1.json) has known answers for
every operation, and `schemas` describes every document. Version 1.1 adds [section 7](#7-trust-in-keys-since-11)
and [vectors/v1.1.json](vectors/v1.1.json). Version 1.2 adds [section 8](#8-refund-since-12) and
[vectors/v1.2.json](vectors/v1.2.json). Nothing of version 1 changed, so a client of 1.0 still works.

**Version 2** adds [section 9](#9-protocol-2-two-secrets) and [vectors/v2.json](vectors/v2.json): a second key pair
that a quantum computer cannot break as far as anybody knows. A team uses it from its next key on. A client
of version 1 can then no longer share data with that team, and the server asks it to update.
Version 2.1 adds [section 10](#10-the-key-of-a-section-since-21) and [vectors/v2.1.json](vectors/v2.1.json).

## Goal and limits

Enrollment data (names, identity numbers, medical dates) leaves an athlete's device only encrypted
for the admins of one team, for one race, for a short time. With the key of a section (section 10), these
are the admins of that section and of the team.

| Attacker | Result |
|---|---|
| Reads the database, backups, logs, or mail | Sees ciphertext, public keys, and who shared which fields when |
| Moves an envelope to another race, team, or athlete | The envelope does not open |
| Changes the expiry date or the list of fields | The envelope does not open |
| Changes the amount of a refund, or moves its document to another one | The document does not open |
| Removes or edits an audit entry | The chain breaks, and the athlete's copy shows it |
| Keeps a copy of the database, and has a quantum computer in some years | Sees what protocol 1 sealed. Protocol 2 needs both secrets (section 9) |
| Admin who keeps decrypted data | **Not prevented.** The log proves who fetched an envelope |
| Operator who replaces a team key with their own | **Detected only by people.** Clients show a fingerprint and warn when it changes |
| Operator who swaps the key of an admin before an athlete shares | Clients seal only to keys that a person compared (7.3) |
| Operator who replays an older backup of a vault | The client keeps its newer local copy (7.6) |
| Operator who moves an envelope, or serves one that expired | The client checks the address and the date before it decrypts (7.7) |
| First use of a key that nobody compared | **Not prevented.** The client says "not confirmed" until a person compares |
| Operator who ships changed web code | **Not prevented on the web.** Native apps reduce this risk |

## Conventions

- Binary values are base64url without padding.
- `GCM` is AES-256-GCM with a random 12-byte `iv` and a 16-byte tag at the end of the ciphertext. Never
  use an `iv` twice with one key.
- `HKDF` is HKDF with SHA-256 and a 32-byte output.
- P-256 public keys are 65-byte uncompressed points. Private keys are PKCS #8.
- Identifiers are lowercase UUIDs. Times are UTC with seconds, such as `2027-03-01T22:00:00Z`.
- **Context:** text lines joined by `\n`, without a final newline, as UTF-8. No value may contain a
  newline. The context is the additional data of `GCM`, so it is authenticated and not sent.
- **Canonical JSON:** UTF-8, keys in ascending order of code points, no spaces, only the escapes that
  JSON requires. Values are strings, integers, `null`, arrays, or objects.
- A client refuses a document with a `version` it does not know.
- `KEM` is ML-KEM-768 (FIPS 203). A public key has 1184 bytes, a ciphertext 1088, a shared secret 32, and the
  private key is its seed of 64 bytes (`d ‖ z`).

## 1. Vault

The vault is one JSON document on the device. The server can hold a copy as a backup.

1. Normalize the passphrase with NFKC and encode it as UTF-8. Require at least 12 characters.
2. `wrapping key = Argon2id(passphrase, salt, memory 65536 KiB, 3 passes, 1 lane, 32 bytes)` with a
   random 16-byte salt. A reader accepts stronger parameters, up to 1 GiB and 10 passes, and refuses
   weaker ones.
3. Create a random 32-byte vault key once. Wrap it: `GCM(wrapping key, vault key)` with the context
   `skadi/vault-key/1`, user id, `passphrase`.
4. Encrypt the canonical JSON of the content with `GCM(vault key, content)` and the context
   `skadi/vault/1`, user id, revision. The revision grows by one with each change.

**Passkey:** a second wrap with the method `passkey`. Its wrapping key is
`HKDF(PRF output, salt = empty, info = "skadi/passkey/1")`, where the PRF output comes from the
WebAuthn `prf` extension. The context ends with `passkey` instead of `passphrase`.

A new passphrase replaces one wrap. The vault key and the content stay the same. Nobody can recover a
forgotten passphrase. Signing in and resetting the account password have no connection to it.

The content is one object. All clients of an account read the same backup, so a client keeps members that
it does not know.

| Member | Content |
|---|---|
| `profile` | Section 5 |
| `public_key`, `private_key` | The P-256 key pair of the user |
| `salt` | Salt of the profile checksum |
| `consent` | `ask`, or `signup` to share when the athlete signs up |
| `trusted` | Fingerprint that the user accepted, by team id |
| `audit` | Copy of the log: `public_key` of the server, `sequence` and `hash` of the last entry, and `lines` with `entry`, `hash`, and `signature` |

## 2. Sealing to a public key

Used for team keys and envelopes. `R` is the public key of the receiver.

1. Create a new P-256 key pair `(e, E)` for this message only.
2. `key = HKDF(ECDH(e, R), salt = E ‖ R, info = context)`. The ECDH result is the 32-byte x coordinate.
3. `ciphertext = GCM(key, plaintext)` with the same context as additional data.
4. Send `E`, `iv`, and `ciphertext`. Forget `e` and `key`.

This has the structure of HPKE (RFC 9180). It is not HPKE, because the Web Crypto API has no HPKE and
this form needs no extra library.

## 3. Team key

Each team has one key pair per version, created on the device of an admin. The private key, as PKCS #8,
is sealed once for each admin with the context `skadi/team-key/1`, team id, version, admin id.

- An admin joins: another admin seals the current private key for them.
- An admin leaves: a remaining admin creates the next version. The server deletes every open envelope
  of the old version, and athletes share again.

**Fingerprint:** the first 10 bytes of `SHA-256("skadi/team-public/1" ‖ "\n" ‖ team id ‖ "\n" ‖ public key)`
in base32, shown as four groups of four. Clients show it to athletes and admins, remember it, and ask for
confirmation when it changes.

## 4. Envelope

Sealed to the public key of the team. The context has these lines:

```text
skadi/envelope/1
team id
team key version
race id
distance id
athlete id
envelope id
field names, ascending, joined by commas
expiry time
```

While a race has no distances yet, the race id also stands in the line of the distance.

The plaintext is the canonical JSON of `{"fields": {name: value}}`, followed by spaces up to the next
multiple of 1024 bytes. The padding hides the length of the values. The client creates the envelope id.

The expiry is at most 72 hours away for a single approval. For approval on sign-up it is the team deadline
plus 72 hours, and at most 30 days away. The server refuses a later expiry and deletes the envelope then.

## 5. Profile

| Field | Content |
|---|---|
| `full_name` | Legal name |
| `birth_date` | `YYYY-MM-DD` |
| `gender` | `F`, `M`, or `X` |
| `nationality` | ISO 3166-1 alpha-2 |
| `id_document` | Number of the identity document |
| `tax_number` | Tax number |
| `license_number`, `license_expiry` | Federation license |
| `medical_expiry` | Day the medical certificate ends |
| `shirt_size` | Such as `M` |
| `phone` | E.164 |
| `emergency_contact` | Name and phone |
| `meal_preference` | Free text |

Every value is a string. A missing value is left out.

**Checksum:** `HMAC-SHA256(salt, "skadi/profile/1" ‖ "\n" ‖ canonical JSON of the profile)` with a random
32-byte salt that stays in the vault. The server stores it, so another device can see that its copy is old.
Without the salt it says nothing about the values. Never send an unsalted hash of an identity number:
there are too few numbers to hide one.

## 6. Audit log

The server keeps one chain for each athlete. An entry is the canonical JSON of the fields in
[schemas/audit-entry.json](schemas/audit-entry.json).

- `hash = SHA-256("skadi/audit/1" ‖ "\n" ‖ previous hash as hex ‖ "\n" ‖ entry)`. The first previous hash is
  64 zeros.
- `signature = ECDSA P-256 with SHA-256 over the 32 bytes of hash`, as `r ‖ s` in 64 bytes.

Clients keep their copy and the public key of the server. They check that each new page continues the last
entry they hold. The action `exported` is a statement by the admin's browser. The server can only prove
`opened`, which means that it sent the envelope.

A client shows an action or a field that it does not know by its name. It never refuses the log for it,
because the hash covers the text of the entry.

## 7. Trust in keys (since 1.1)

The server decides who is in a team and publishes the public keys. Without more, it could list a key
of its own for an admin. Version 1.1 makes clients trust a key only after a person compared it. This
section adds client rules. No document of version 1 changes: `vault.json` keeps `version` 1, because
only members of the encrypted content are added.

### 7.1 Fingerprint of a user key

The first 10 bytes of `SHA-256("skadi/user-public/1" ‖ "\n" ‖ user id ‖ "\n" ‖ public key)` in base32,
shown as four groups of four. The user id is in the hash so that one key under two accounts shows two
fingerprints. Two people compare it by voice or in person, not through Skadi.

### 7.2 Check an opened team key

After a client opens a wrap of the team key (section 3):

1. Derive the public point from the private scalar. The optional public key inside PKCS #8 is not
   trusted and is never read.
2. It has to equal the public key that the server lists for that version, byte for byte.
3. For a fresh pair `(e, E)`, `ECDH(d, E)` has to equal `ECDH(e, P)`.

Refuse the key and show an error when any step fails. Vectors: `key_match`.

### 7.3 People that a vault trusts

The content of a vault gets a member `people`: user id to `{public_key, compared}`. `compared` is true
only after the person confirmed the fingerprint of 7.1.

- Seal a team key only to a key in `people` with `compared: true`. Seal the own copy only to the own key
  of the vault.
- A key that is new, or differs from the one in `people`, needs a comparison. A client never replaces it
  silently and says that it changed.
- An admin records the fingerprint of the team key (section 3) in `trusted`, by team id, when its own
  wrap passes 7.2.

### 7.4 Bootstrap

The creator of a team adds the own key with `compared: true`. Another admin is added only by a
comparison. A vault from before 1.1 gets `people` once after it is unlocked, with every key of the teams
as `compared: false`, so the interface shows "not confirmed" and never trusts it by first use again.

### 7.5 Rotation and loss

A user key changes only with a new vault. Others see "changed", compare, and give access again. After a
lost device, or when an admin leaves, an admin creates the next team key version ("Trocar a chave"). The
server deletes the open envelopes of the old version, and they would die at their expiry in 30 days at
the latest.

### 7.6 Rollback

The server keeps the latest backup of a vault and its `revision`. A client replaces its stored copy with a
backup only when `backup.revision` equals the revision the server reports and is greater than the
revision of the stored document. Otherwise it keeps the local copy and tells the person. Vectors:
`rollback`.

### 7.7 Envelope address

Before a client decrypts an envelope it checks, against what it asked for, `team_id`, `team_key_version`,
`race_id`, and `athlete_id`. `distance_id` is the distance of the enrollment, or the race id when the
enrollment has none. `expires_at` has to be after the time of the device. Each envelope id counts once in
an answer. The context of section 4 already makes a moved envelope fail to open. This check also
refuses it without trying. Vectors: `envelope_checks`.

### 7.8 Handover of the audit key (optional)

The audit key of the server (section 6) may change. The document of the log then has a list `handovers[]`,
oldest first. Each one carries the `old_public_key`, the new `public_key`, the `from_sequence` of the first
entry that the new key signs, and a `signature` of the old key: ECDSA P-256 with SHA-256 over the context
`skadi/audit-key-change/1`, `from_sequence`, `public_key`, as `r ‖ s`. A client that holds the old key accepts
the new one from that sequence. A client that holds no key starts with the `old_public_key` of the first
handover, or with the `public_key` of the log when there is none. Two handovers may have the same
`from_sequence`, when no entry came between them.

It is useless if the old key leaked, and the first key a client sees is trusted on first use. A log without
the list was always signed with one key. Vectors: `handover`.

### What this does not protect

- Web code that an operator changes. A client that runs it can do anything.
- A person who compares a fingerprint carelessly.
- Who is in a team. The server decides it.
- A rollback of a vault that a device never stored.
- The sender of a wrap. Wraps do not carry the sender's signature, also in protocol 2.
- A lost device that is still unlocked, until the team key rotates.
- The clock of the device, which decides when an envelope has expired.
- Metadata: who shared with whom, and when.
- A client that has not updated and keeps the old rules.

## 8. Refund (since 1.2)

An athlete who paid for a race can ask the team for the money. The server knows the amount and the state.
The account number and the receipt are sealed to the public key of the team, with this context:

```text
skadi/refund/1
team id
team key version
athlete id
refund id
amount in cents
field names, ascending, joined by commas
```

The plaintext has the form and the padding of an envelope (section 4), with these fields:

| Field | Content |
|---|---|
| `holder` | Name of the account holder |
| `iban` | IBAN in capital letters, without spaces |
| `receipt` | Optional. `image/webp`, `image/jpeg`, or `application/pdf`, a comma, and the file as base64url |

- `holder` and `iban` are required. The plaintext has at most 2 MiB.
- The client creates the refund id. The race is not in the context, because two races of the calendar can
  become one, and the request then follows the race that stays.
- A picture is drawn again before it is sealed, so that its metadata stays on the device.
- A client of an admin checks `team_id`, `team_key_version`, `athlete_id`, `id`, and `amount_cents` against
  the request that it shows, before it decrypts. It checks the two check digits of the IBAN after that, and
  opens a receipt only as one of the three types.
- When the team key changes, the server deletes the documents, and athletes send them again.
- The server deletes a document 30 days after the request is closed, and after 180 days in any case.
- Vector: `refund`. Its `sealed` has no `ephemeral_key`. Compute it from `ephemeral_private_key`, which also
  checks that computation.
- The log (section 6) has `shared`, `opened`, `revoked`, `rekeyed`, and `expired` for a document. The refund
  id is in `envelope_id`, and `fields` has the names above.

## 9. Protocol 2: two secrets

A quantum computer of the future could compute the private key of a P-256 public key, and somebody can store
ciphertext today and wait for it. Protocol 2 seals with P-256 **and** ML-KEM-768. Whoever wants to read a message
has to break both, so an error in the younger method costs nothing.

### 9.1 Keys

A user and a team each have two key pairs: `R` on P-256 as before, and `K` of the KEM. The server lists the
second public key as `kem_public_key`. A key without it belongs to protocol 1.

The content of a vault gets these members. `vault.json` keeps `version` 1.

| Member | Content |
|---|---|
| `kem_seed`, `kem_public_key` | The KEM key pair of the user |
| `people[].kem_public_key` | The KEM key that the person compared |
| `kem_teams` | Ids of the teams in `trusted` whose recorded fingerprint is one of protocol 2 |

- A client creates the KEM key of a vault the first time that somebody opens the vault, and keeps the P-256 key.
- A `compared: true` of 7.3 covers exactly the keys that were compared. A new or changed KEM key needs a new
  comparison with the fingerprints of 9.4.

### 9.2 Sealing

1. Create a new P-256 key pair `(e, E)` for this message only.
2. `(s, C) = Encaps(K)`, with fresh randomness.
3. `key = HKDF(s ‖ ECDH(e, R), salt = E ‖ R ‖ C ‖ K, info = context)`. Both secrets have 32 bytes, and `s` comes first.
4. `ciphertext = GCM(key, plaintext)` with the same context as additional data.
5. Send `E`, `C` as `kem_ciphertext`, `iv`, and `ciphertext`. Forget `e`, `s`, and `key`.

ML-KEM gives no error for a wrong ciphertext. It gives another secret, and then `GCM` does not open.

A document with `kem_ciphertext` is one of protocol 2, and one without it is one of protocol 1. The member
`version` of [schemas/sealed.json](schemas/sealed.json) stays 1, because it names the form of the document in the API.
Whoever removes or adds `kem_ciphertext` makes a document that does not open, because the contexts differ.

### 9.3 Contexts and plaintexts

| Message | First line of the context | Plaintext |
|---|---|---|
| Team key | `skadi/team-key/2` | Seed of the KEM key, 64 bytes, then the P-256 private key as PKCS #8 |
| Envelope | `skadi/envelope/2` | As in section 4 |
| Refund | `skadi/refund/2` | As in section 8 |

The other lines of each context are the same as in protocol 1. After opening a team key, a client runs the check
of 7.2 and also derives the KEM public key from the seed. It has to equal the one that the server lists.

### 9.4 Fingerprints

The first 10 bytes of `SHA-256(kind ‖ "\n" ‖ id ‖ "\n" ‖ R ‖ K)` in base32, shown as four groups of four. The kind is
`skadi/team-public/2` with the team id, or `skadi/user-public/2` with the user id. It covers both keys, so nobody can
swap one of them without a sign.

### 9.5 From protocol 1 to protocol 2

1. Each admin opens the own vault once, which adds the KEM key.
2. The admins compare their fingerprints again.
3. One admin creates the next team key ("Trocar a chave") with `kem_public_key`, sealed for every compared admin.
4. Open envelopes of the old key are deleted and asked for again, as with every new key.

The server refuses these, so nobody can weaken a team later:

| Request | Code |
|---|---|
| A document whose protocol is not the one of the team key | `old_protocol` |
| A next team key of protocol 1 after one of protocol 2 | `old_protocol` |
| A copy of a team key of protocol 2 for an admin whose vault has no KEM key | `vault_too_old` |

A client never seals to a team with protocol 1 when `kem_teams` holds that team, also when the person would
accept the change.

### 9.6 What stays as it was

- The vault itself. AES-256 and Argon2id have no known weakness against a quantum computer.
- The signatures of the log (section 6). A signature that is forged in some years cannot change the copy that
  an athlete already has.
- Whatever protocol 1 sealed before. Somebody who stored it can still wait.

## 10. The key of a section (since 2.1)

A section of a team, such as trail, can have a key of its own. It opens the enrollment data of the races of that
section and nothing else: no data of another section or of the whole team, and no refund. Its holders are the admins of the
section **and** the admins of the team. Without such a key, only the admins of the team open data, as before.

### 10.1 Keys and messages

The key has both key pairs of 9.1. There is no key of a section with P-256 alone. Sealing is the one of 9.2.

| Message | Lines of the context | Plaintext |
|---|---|---|
| Copy for one admin | `skadi/section-key/1`, team id, section id, version, admin id | As a team key in 9.3 |
| Envelope | `skadi/section-envelope/1`, team id, section id, version, race id, distance id, athlete id, envelope id, fields, expiry | As in section 4 |

The version counts within the section and never starts again, also after the section went back to the key of the team.
In [schemas/envelope.json](schemas/envelope.json), `section_id` names the section, and `team_key_version` is then the version
of the key of that section. An envelope without `section_id` belongs to the key of the team.

The fingerprint is the one of 9.4 with the kind `skadi/section-public/1` and the section id.

The messages in [vectors/v2.1.json](vectors/v2.1.json) have no `ephemeral_key` in `sealed`, as in `v1.2.json`. Compute it
from `ephemeral_private_key`.

### 10.2 Which key to use

The server says for each race whose key opens it (`key_section_id`). For one enrollment there is exactly one right key,
and the server refuses the other one. When a race gets another key, its open envelopes are deleted and asked for again.

A client does these checks. The server alone could lie about each of them:

- After opening a copy: the check of 7.2, and the KEM public key that comes from the seed (9.3).
- The content of the vault gets `trusted_sections`: section id to fingerprint, as `trusted` for teams. A fingerprint that
  is not the recorded one is shown as changed before anything is sealed.
- A copy goes only to a person in `people` with `compared: true` for both keys. The comparison is the same one as
  for the key of the team, so nobody compares twice.
- Before an athlete shares, the client shows the names of everybody who can hold the key (`holders`).
- An opened envelope has to name the section that the client asked for, in addition to the values of 7.7.

### 10.3 When the key ends

| Event | Result |
|---|---|
| An admin of the section stops being one, and is not an admin of the team | The key ends |
| An admin of the team stops being one | The key of the team ends, and the key of every section that this person does not lead |
| A race moves to another section, or its section is deleted | Its open envelopes are deleted and asked for again |
| An admin of the team removes the key | The races go back to the key of the team, and data is asked for again |

A key that ended takes no new envelope. Any holder can create the next version.

## Change rules

A new format gets a new number in its context and a new vector file. Old vectors never change. Version 1.1
adds rules and `v1.1.json`, and no format, so `v1.json` stays as it is. Version 1.2 adds a document with
a context of its own, and `v1.2.json`. Version 2 adds new contexts, one optional member of a sealed message, and
`v2.json`. A client of version 2 still opens every message of version 1. Version 2.1 adds two contexts, one optional
member of an envelope, and `v2.1.json`.
