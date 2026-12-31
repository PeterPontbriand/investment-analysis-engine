# Spec HOST.4b: Using the Engine host's data

- **Owning plan:** [Engine host plan, HOST.4b](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host4b--the-connection-target-and-forwarding).
- **Branch:** `feat/host-4b-forwarding`, from `main` at `2a26980`.
- **Decisions approved:** 2026-12-31 (FW1 to FW6 in [Appendix A, Revision 12](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-12-what-a-computer-that-uses-a-host-does-fw1-to-fw6)).
- **Lane:** normal.

## Goal

After `ian host use NAME`, the Suite apps on the PC show and change the Engine host's data, with no change in the apps.

## Decisions

FW1 to FW5, HL5, HL10 and HL11.

## Design

- `host-connection.json` gains `active`. A file without it reads as not active, so an upgrade never changes which data
  the apps show. `ian host use` sets it; `ian host use --this-computer` clears it.
- Every API operation is in one set of `application/operation_targets.py`: forwarded, refused while using a host,
  answered by the PC, or merged (`GET /v1/workspaces`). A test fails for an operation in no set.
- The PC's engine service sends a forwarded request with the computer's credential and two headers, `IAN-App-Name` and
  `IAN-App-Scopes`. The host reads them only from a computer credential, and only to narrow what the request may do.
- A request that names a sample workspace of the PC is answered by the PC. The name and email always go to the host.
- A request is sent a second time only when that cannot run it twice. A host that does not answer gives 502
  `host_unreachable`. No request falls back to the PC's data.
- `connection` in `GET /v1/info` (version 9) and `GET /v1/service` (version 4) has the states `configured_host`,
  `local` and `host_unreachable`. The state `other_host`, the failover counter and the age of the data wait for HOST.5.

## Out of scope

The banners and the switch in the apps (HOST.7); the failover counter and another computer as host (HOST.5); terminal
commands that work with a host; a change to the link.

## Allowed files

New modules for the operation sets and the forwarding; the API, connection, scheduler and CLI modules these features
touch; their generated files and tests; the user guides, the glossary and this plan.

## Steps

1. The connection target, the forwarding and the host's side, with tests.
2. The pause of schedules and the refusal of commands, with tests.
3. Generated files, guides and the plan record. Slice check, commit, push.

## Norms and safeguards

[Escalation table](../../../../../AGENTS.md#11-user-approval-gates). No new dependency. One new failure code,
`host_unreachable`. CI tests with a stand-in link program; the two-computer check follows (FW6).

## Acceptance checks

The slice check and CI pass. `scripts/check_api_additive.py` passes against the released baseline. A test runs two
engine services through a stand-in link and shows that a change reaches the host, that a sample stays on the PC, that
a host that stops gives `host_unreachable`, and that terminal commands are refused.

## Report

The pull request lists the user-visible changes and the checks that were run.
