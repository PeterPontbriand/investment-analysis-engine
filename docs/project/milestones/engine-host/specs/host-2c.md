# Spec HOST.2c: Remove the Engine's pairing and network port

- **Owning plan:** [Engine host plan, HOST.2c](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host2c--remove-the-engines-pairing-and-network-port).
- **Branch:** `feat/host-2c-remove-pairing`, on top of HOST.3.
- **Decisions approved:** 2026-12-30 (LK13 to LK15 in [Appendix A, Revision 10](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-10-the-suite-link-takes-the-connection-lk13-to-lk15)).
- **Lane:** normal.

## Goal

The next release has no pairing, no network port and no `cryptography` dependency. Nothing that is removed was in a
release, so no reader or compatibility path is kept.

## Removed

- The group, the pairing code, the certificate and the network port, with their modules, documents, schemas and tests.
- The `ian host` commands, every `/v1/group` operation, the codes `group_not_found` and `pairing_failed`, and the four
  backup-pull settings of HOST.3.
- The `source` field of a failed backup check in the Engine status.

## Kept for the link connection

- `data/repositories/fetched_backups.py`: the store of copied backups, their list and their checks.
- `application/backup_copies.py`: the Engine host's backup after a change (`make_host_backup`), and the copy of the
  host's backups with its retention (`pull_backups`). The connection is an argument: whether there are paired
  computers, and a `BackupSource`. Nothing in the service calls them until the link connection exists.
- The automatic check of copied backups, and the backup kind `automatic`.
- The Linux ARM64 CI job.

## Left to the link connection

The operations that offer backups to it, the schedule and its settings, the state that travels with backups, and the
user documentation of copying backups.

## Checks

The kept functions have tests under `tests/application/test_backup_copies.py`. The managed gate and CI pass, and
`scripts/check_api_additive.py` passes against the released baseline.
