# Spec HOST.3: Backup download and backup pull

- **Owning plan:** [Engine host plan, HOST.3](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host3--backup-download-and-backup-pull).
- **Branch:** `feat/host-3-backup-pull`, from `main` at `0595371`.
- **Decisions approved:** 2026-12-29 (PI12, PI33, PI38, and H7 to H15 in [Appendix A, Revision 9](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-9-backup-download-and-pull-h7-to-h15)).
- **Lane:** normal.

## Goal

A computer that joined a group holds checked copies of the host's recent backups and of the state that travels with them, with no action by the user.

## Decisions

PI12, PI38 and the fetch part of PI33, as H7 to H15 fill them in.

## Out of scope

Restoring a copied backup, promotion and the failover counter (HOST.5); forwarding (HOST.4); discovery (HOST.6); settings files that travel; any app change (HOST.7).

## Allowed files

- New: `application/group_backups.py`, `data/repositories/fetched_backups.py`, `workspace_documents/group_backups.py`, `tests/application/test_group_backups.py`, `schemas/group-pull.schema.json`.
- The API, CLI, backup, backup-check, configuration and document modules those features touch, their generated files (`schemas/`, `mcp_adapter/.../operations.json`), their tests, `.github/workflows/ci.yaml` (the ARM64 job), the user guides and this plan.

## Steps

1. The data layer: the `automatic` backup kind and the copied backups' store.
2. The documents, the three read-only calls and the paired credential's scope.
3. The background job, `ian host pull` and the checks of copied backups.
4. The ARM64 CI job, the guides and the plan record. Slice check, commit, push.

## Norms and safeguards

[Escalation table](../../../../../AGENTS.md#11-user-approval-gates). No new dependency. The `automatic` backup kind is an additive API value.
