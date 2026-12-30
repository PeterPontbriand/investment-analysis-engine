# Spec HOST.2b: Pairing by comparing a number

- **Owning plan:** [Engine host plan, HOST.2b](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host2b--pairing-by-comparing-a-number).
- **Branch:** `feat/host-2b-number-matching`, on top of HOST.3.
- **Decisions approved:** 2026-12-30 (SL5 to SL7 in [Appendix A, Revision 10](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-10-pairing-by-comparing-a-number-sl5-to-sl7)).
- **Lane:** normal.

## Goal

Two Engines pair when a person confirms the same 6-digit number on both. Nobody types a code, and no separate command
turns listening on. The typed pairing code of HOST.2 was not released, so no reader for it is kept.

## The exchange

`F` is the SHA-256 fingerprint of the group certificate. `Nj` and `Nh` are 16-byte random values of the joining Engine
and the host. `Hc` is the SHA-256 of the credential that the joining Engine made.

1. The host opens "Add a computer" for 10 minutes (`PAIRING_WINDOW_MINUTES`). It makes a group when it has none, and
   sets the private address it listens on when none is set.
2. `pairing_hello`: the joiner sends a commitment to `Nj`, `Hc` and its name. The host keeps it and answers a request
   ID, `Nh`, `F` and its name.
3. `pairing_reveal`: the joiner sends `Nj`, `Hc` and its name. The host checks them against the commitment. Both compute
   the number from `F`, `Nj`, `Nh`, `Hc` and the name.
4. The person confirms on the host. The person confirms on the joiner.
5. `pairing_result`: the joiner sends the request ID and the credential. The host answers `waiting` until its person has
   confirmed. Then it adds the member, closes the window and answers the group ID, the certificate and the key.

Rules:

- A step is refused with `pairing_failed` when no window is open, the request is not the current one, or a value does not
  match. A mismatch and a refusal by the person close the window, so a program in the middle gets one try.
- A request that has not shown its number is replaced by a newer one. A request that has shown its number is kept.
- The joiner sends its credential only after its person confirmed. The host sends the key only after its person
  confirmed, and only to the holder of that credential.

## Listening

The service runs a supervisor that reads the group every 2 seconds. It starts, replaces or stops the network server when
the address, the port or the group's certificate changes. `ian host listen` stays for choosing another address or port
and for turning listening off.

## Commands and API

- `ian host add [--name]` opens the window, shows the number and asks yes or no.
- `ian host join ADDRESS [--port --name]` shows the number, asks yes or no and waits for the host.
- `ian host pairing-code` is removed.
- `POST /v1/group/pairing-window` and `POST /v1/group/pairing-window/decision` (`engine_admin`) open the window and
  answer the request. The group document holds the request's name and number.
- `POST /v1/group/join` answers the number. `POST /v1/group/join/confirm` confirms or cancels it, and answers
  `waiting`, `joined` or `cancelled`.
- On the network port, without a token: `pairing_hello`, `pairing_reveal` and `pairing_result`.

## Out of scope

Discovery and picking a computer from a list (HOST.6), the app screens (HOST.7), and any release.

## Checks

The exchange, the refusals, the two commands, the routes, the network port's checks and the supervisor each have tests
under `tests/`. The managed gate and CI pass.
