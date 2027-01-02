# Spec HOST.5a: Moving the Engine host

- **Owning plan:** [Engine host plan, HOST.5a](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host5a--moving-the-role).
- **Branch:** `claude/project-thread-qjn5q1`, from `main` at `d1d9a158`.
- **Decisions approved:** 2027-01-01 (HP1 to HP12 in [Appendix A, Revision 13](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-13-moving-the-engine-host-hp1-to-hp12)).
- **Lane:** normal.

## Goal

Another computer can take over as the Engine host, with nothing missing after a planned move and with the newest copy
after a failure.

## Decisions

HP1 to HP6 and HP8 to HP10.

## Design

- `failover.json` in the settings folder holds the failover counter. Each backup records the database identity, the
  counter and whether it is the last one a host made.
- `host.json` gains this computer's own credential, `planned_since` (the lowest counter from which every move to it was
  planned) and `handover` (what a stopped host waits for). The state that travels with the backups carries the counter
  and `planned_since`.
- A connected computer serves its copies of the host's backups to the backup key, never its own data.
- A computer follows a new host only if the new counter is higher than the one it knows and every move since was
  planned. The promotion counts as planned only if it restored the final backup with the highest counter.
- `GET /v1/host/role` needs no token. `GET /v1/host/work` lets `ian host stop` see running work.

## Out of scope

A replaced host that holds still and `ian host leave` (HOST.5b); the apps' banners (HOST.7); moving settings files;
merging data of two databases. No release offers the move before HOST.5b is in it.

## Allowed files

The Engine host, backup, API and command-line modules these features touch, with their generated files and tests; the
API guide and this plan.

## Steps

1. The counter, the backup records and the copies that connected computers serve, with tests.
2. Promotion, the planned move and the following computers, with tests.
3. Generated files, guide and plan record. Checks, commit, push.

## Norms and safeguards

[Escalation table](../../../../../AGENTS.md#11-user-approval-gates). No new dependency. Persisted files gain only
fields with defaults. CI tests with a stand-in link program; a check on two computers follows HOST.5b (HP12).

## Acceptance checks

The slice check and CI pass. `scripts/check_api_additive.py` passes against the released baseline. Tests show a planned
move that the other computers follow, a failure after which none switches, and one host at a time.

## Report

The pull request lists the user-visible changes and the checks that were run.
