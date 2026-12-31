# Spec HOST.4a: The connection between two Engines

- **Owning plan:** [Engine host plan, HOST.4a](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host4a--the-connection-between-two-engines).
- **Branch:** `feat/host-4a-connect`, from `main` at `52116db`.
- **Decisions approved:** 2026-12-30 (HL1 to HL12 in [Appendix A, Revision 11](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-11-the-engine-host-over-the-link-hl1-to-hl12)).
- **Lane:** normal.

## Goal

A PC that confirmed its number on the Engine host copies the host's backups through the Suite link and checks each one.

## Decisions

HL1 to HL4, HL6, HL7 and HL9, and the first row of HL8.

## Design

- The host keeps `host.json` in its settings folder: whether it offers its Engine, the backup key, the confirmed
  computers with the hash of each credential, and the waiting request. A PC keeps `host-connection.json`: the host's
  link name, its credential and the backup key. Both are private files with a `schema_version`.
- `POST /v1/host/connections` and `GET /v1/host/connections/{request_id}` need no token. The engine service serves
  them only to a request with no `Origin` and no `Authorization` header. `ian host allow` answers a request by
  writing `host.json`.
- `GET /v1/host/backups`, `GET /v1/host/backups/{backup_id}` and `GET /v1/host/state` open only for a computer
  credential or the backup key.
- The engine service of a host shares its port as the link service `engine` and makes a backup after its data
  changed. The engine service of a PC copies the backups worth keeping. Both run every 10 minutes (a setting).
- A new confirmation of a computer with the same name replaces its earlier credential.
- `ian host stop` is part of this unit, so that the user can move the role to another computer. `ian host promote`
  refuses while the connected host still answers.
- A connected computer offers its own backups to holders of the backup key from HOST.5 on, which searches them.

## Out of scope

Forwarding and the `connection` field (HOST.4b); restoring a copied backup, the failover counter and leaving
(HOST.5); any app change (HOST.7); a change to the link.

## Allowed files

New modules for the link program, the host, the connection, their documents and the `ian host` commands; the API,
configuration and CLI modules these features touch; their generated files and tests; the user guides and this plan.

## Steps

1. The link program, the host files and the connection files, with tests.
2. The API calls, the background job and the commands, with tests.
3. Generated files, guides and the plan record. Slice check, commit, push.

## Norms and safeguards

[Escalation table](../../../../../AGENTS.md#11-user-approval-gates). No new dependency. No new failure code.
CI tests with a stand-in link program; the two-computer check waits for link test builds (HL12).

## Acceptance checks

The slice check and CI pass. `scripts/check_api_additive.py` passes against the released baseline. A test connects two
engine services through a stand-in link, confirms the number, and copies and checks a backup.

## Report

Commit, diff stat, check results and escalations.

## Handoff

HOST.4b forwards data requests with the computer credential and needs its HL5 rights added to the authenticator.

## PR text

`feat(engine-host): connect two Engines over the Suite link (HOST.4a)`

## Change log

None.
