# Spec HOST.5b: A replaced host and leaving

- **Owning plan:** [Engine host plan, HOST.5b](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host5b--a-replaced-host-and-leaving).
- **Branch:** `claude/project-thread-qjn5q1`, from `main` at `230a32a9`.
- **Decisions approved:** 2027-01-01 (HP7 and HP11 in [Appendix A, Revision 13](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-13-moving-the-engine-host-hp1-to-hp12)).
- **Lane:** normal.

## Goal

A host that was replaced without its knowledge stops serving and changes nothing until the user says what to do. A
connected computer can leave its host.

## Decisions

HP7 and HP11.

## Design

- `host.json` gains `replaced`: the computer that took over and its failover counter. A replaced host accepts no
  credential and no backup key, starts no scheduled refresh and makes no backup.
- A host asks the paired computers for their counter before it shares its Engine, and at least every 10 minutes.
- A connected computer sends the counter it knows and the host's link name in two request headers. The host believes
  them only from a computer credential or the backup key.
- `ian host use` on a replaced host backs up its data first. `use NAME` tries the credential the host kept for itself,
  so the new host needs no number.
- `ian host leave` deletes the connection, the keys in `host.json` and the kept state, which holds the backup key.

## Out of scope

The apps' banners (HOST.7); opening the old data in a separate workspace; merging data.

## Allowed files

The Engine host, authentication, request check, command-line and scheduler modules these features touch, with their
tests; the API guide and this plan.

## Steps

1. The replaced state, the two ways to learn of it and the commands, with tests.
2. Leaving, with tests.
3. Guide and plan record. Checks, commit, push.

## Norms and safeguards

[Escalation table](../../../../../AGENTS.md#11-user-approval-gates). No new dependency. Persisted files gain only
fields with defaults. A check on two computers covers HOST.5a and HOST.5b (HP12).

## Acceptance checks

The slice check and CI pass. Tests show a returning old host that holds still, a connected computer whose higher counter
makes a host hold still, and a computer that leaves.

## Report

The pull request lists the user-visible changes and the checks that were run.
