# Spec HOST.2: The group, pairing and LAN listening

- **Owning plan:** [Engine host plan, HOST.2](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host2--the-group-pairing-and-lan-listening).
- **Branch:** `feat/host-2-group-pairing`, from `main` at the merge of HOST.1 (`2145799`).
- **Decisions approved:** 2026-12-29 (PI1 to PI44, and H1 to H6 in [Appendix A, Revision 8](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#revision-8-group-pairing-and-lan-listening-h1-to-h6)).
- **Lane:** normal.

## Goal

An Engine can create a group, show a pairing code, and listen on one private LAN address with encryption. A second
Engine on the network joins with the code, with no certificate authority and no paid service. A user who never creates a
group sees no change.

## Decisions

- **PI17, PI39, PI40 (the group part), PI41 (a typed address in place of discovery), PI42.** The group, the
  certificate, the pairing code and the paired credential.
- **H1.** The `cryptography` package is a dependency (`cryptography>=45`). It makes the certificate and nothing else.
- **H2.** One ECDSA P-256 certificate, valid 10 years, for the group. The founding Engine makes it. Each Engine that
  joins receives it and its key over the paired connection. Every Engine pins the certificate's SHA-256 fingerprint.
- **H3.** A pairing code has 16 characters from the 30-character alphabet `ABCDEFGHJKMNPQRSTVWXYZ23456789` (no
  look-alikes), shown as `XXXX-XXXX-XXXX-XXXX`. It lasts 10 minutes, works once, and a fifth wrong attempt cancels it.
  The exchange is the one in step 4.
- **H4.** The Engine listens on the LAN only after `ian host listen`, on one private IPv4 address and a fixed port
  (default 49327), with TLS. The loopback port stays plain HTTP and unchanged.
- **H5.** The LAN port accepts only paired credentials and the two pairing calls. A paired credential opens only
  `get_group`.
- **H6.** The commands and API operations in step 6 and step 7.

## Out of scope

- The role, the failover counter, the guided first designation and promotion (HOST.5); discovery and names (HOST.6);
  backup download, the pull job and the group list that travels with backups (HOST.3); the connection target and
  forwarding (HOST.4); any app change (HOST.7).
- IPv6, listening on every address, a public address, changing the group's key, and expiry or renewal of the
  certificate. A change of the key means a new group and pairing again.
- Copying the certificate to the operating system's trust store, and any firewall change. The guide says the computer's
  firewall may ask once to allow the Engine.
- Any change to the loopback server's behavior, to the client tokens or to the service store.

## Allowed files

- `pyproject.toml` and `uv.lock`: the one dependency line of H1 and its lock entry only (approved).
- New: `investment_analysis_engine/application/group.py` (the state file, the lock, the group, members, the listening
  address, the pairing code), `application/group_certificate.py` (make the certificate, its fingerprint),
  `application/group_pairing.py` (the proofs and the host side of the exchange), `application/group_join.py` (the
  joining side), `workspace_documents/group.py` (the documents), `cli_host.py` (the `ian host` commands).
- `investment_analysis_engine/cli.py`: register the `host` command group only.
- `investment_analysis_engine/core/failure_codes.py` and `api/responses.py`: the two codes `group_not_found` and
  `pairing_failed`, their terms and statuses only.
- `investment_analysis_engine/api/routes.py`, `request_bodies.py`, `handlers.py`, `checks.py`, `authentication.py`,
  `app.py`, `documents.py` (only if a document type is shared there): the nine routes of step 7 and the LAN checks.
- `investment_analysis_engine/cli_serve.py`: start and stop the LAN server beside the loopback server only.
- `investment_analysis_engine/application/service.py`: only a name of the new files if the service's own-files list
  needs it.
- `schemas/` files that the repository's generators rewrite, including `openapi.json` and the new group schema;
  `schemas/openapi.baseline.json` stays unchanged.
- `docs/user/API.md` (the operations, the two codes, the LAN rules), `docs/user/INSTALLATION.md` (a section "Pair
  computers on your network"), `docs/user/DATABASE.md` is not changed. `investment_analysis_engine/help/help_bundle.en.json`
  regenerated with `uv run python -m scripts.generate_help`, never by hand.
- `tests/` files that test the files above, including `tests/_failure_code_table.py` and new
  `tests/application/test_group*.py`, `tests/api/test_group_*.py`, `tests/test_cli_host.py`.
- `docs/project/milestones/engine-host/ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md`: HOST.2's row and Detail line, HOST.3 to
  Next, and Appendix A, Revision 8.
- `docs/project/milestones/v0.2/service/SVC_CONTRACT_AND_SLICE_PLAN.md`: only the line that says remote access is
  planned, if it needs the new unit's name.

A change to any other file is an escalation.

## Steps

1. **Dependency.** Done in the first commit: `cryptography>=45` (already added and locked). Check: `uv run python -c "import cryptography"`.
2. **Certificate.** In `group_certificate.py`: `make_group_certificate(now) -> GroupCertificate` (PEM text of the
   certificate and of the unencrypted PKCS8 key; subject `Investment Analysis Engine group`; not before one day ago;
   not after 3,650 days on, a named constant) and `fingerprint(certificate_pem) -> str` (SHA-256 of the DER form, lower
   case hexadecimal). The clock is passed in. Test: the fingerprint is stable, the key matches the certificate, the
   dates follow the clock. Check: slice check.
3. **State.** In `group.py`: `group.json` (written whole by `write_private_file`, changed under `group.lock` by
   `file_lock`, as the service store is), `group-certificate.pem` and `group-key.pem` (private files). The state holds
   `group_id` (random UUID), `engine_name` (the computer's name, or the `--name` option), `created_at`, `membership`
   (`created` or `joined`), `listen_address` (or null), `listen_port`, `members` (id, name, `token_hash`, `joined_at`),
   `host` (for a joined Engine: name, address, port and its own paired credential), and `pairing` (code, expiry,
   failed attempts, or null). Reading an unreadable file raises a configuration error that says how to restart; a
   missing file means no group. Functions: `create_group`, `read_group`, `leave_group`, `remove_member`,
   `open_pairing` (makes a code with the injected random source and clock), `set_listening`. Rules: a second group, or a
   group while a joined Engine exists, is refused (`configuration_error`); `leave_group` refuses a group that has
   members; `set_listening` takes a private IPv4 address only (10/8, 172.16/12, 192.168/16, 169.254/16; refuses
   `0.0.0.0`, loopback, multicast, public and IPv6), or `None` to turn it off; with no address given the helper uses
   the address the system picks to reach `192.0.2.1` (a UDP socket that sends nothing) and refuses it when it is not
   private. A listening address needs a group. Test each rule. Check: slice check.
4. **The exchange.** In `group_pairing.py`. Let `K` be the code without dashes, `F` the certificate's SHA-256
   fingerprint bytes, `Nj` and `Nh` two 16-byte random nonces. `hello(Nj)`: when no open, unexpired code exists, fail
   with `pairing_failed`; otherwise answer `Nh`, the group's fingerprint and `HMAC-SHA256(K, "ian-pairing-host" || F ||
   Nj || Nh)`. The joiner checks that proof against the fingerprint it saw in the TLS handshake before it sends
   anything secret. `join(name, credential_hash, Nj, Nh, proof)`: the host recomputes `HMAC-SHA256(K, "ian-pairing-join"
   || F || Nj || Nh || SHA-256(credential) || name)` and compares in constant time; a wrong proof adds one to the
   failed attempts and the fifth cancels the code; a right proof adds the member, clears the code and answers the
   group ID, the host's name, the member ID, the certificate and the key. The joiner makes its own credential
   (`ianp_` and 32 random bytes, URL-safe) and sends it only in the join. Test: success, wrong code, expired code,
   five wrong attempts, a replay after success, a host whose certificate differs from the one the proof names.
   Check: slice check.
5. **The joining side.** In `group_join.py`: `join_group(folder, address, port, code, name, clock)` refuses a computer
   that already has a group, connects with `http.client.HTTPSConnection` and an `ssl` context that verifies nothing
   (`CERT_NONE`, no host name check), reads the peer certificate after the handshake and compares its fingerprint
   with the pinned one before it sends a request (the first connection pins the one the proof then confirms), runs
   `hello`, checks the host's proof, then runs `join` on a new connection checked the same way, stores the state and
   the two files, and returns the state. Any failure gives `pairing_failed` with a message that says whether the host
   did not answer, the code did not match (or the Engine is not the one meant), or the code ended. A test starts a
   real TLS server on `127.0.0.1` with the group certificate, built from the application of step 7, and joins it.
   Check: slice check.
6. **Commands.** In `cli_host.py`, the `ian host` group, each with `--json` as the other groups have:
   `group` (create; option `--name`), `status`, `pairing-code`, `join ADDRESS` (options `--code`, `--port`, `--name`),
   `members`, `remove MEMBER`, `leave`, `listen [ADDRESS]` and `listen --off`. A command that changes the listening
   address says the running service picks it up at its next start. `join` asks for the code with a hidden prompt when
   `--code` is missing. Text follows the interface-text rule. The pairing code is printed once, with its expiry, and
   never logged. Test with Typer's runner and isolated folders. Check: slice check.
7. **API.** Nine routes, all additive: `get_group` (`GET /v1/group`, scope `read`), `create_group` (`POST /v1/group`),
   `join_group` (`POST /v1/group/join`), `leave_group` (`POST /v1/group/leave`), `create_pairing_code`
   (`POST /v1/group/pairing-codes`), `remove_group_member` (`DELETE /v1/group/members/{member_id}`),
   `set_group_listening` (`PUT /v1/group/listening`), all of them but the first with scope `engine_admin`, and the two
   exchange routes `pairing_hello` and `pairing_join` (`POST /v1/group/pairing/hello` and `.../join`, scope `read`,
   served only on the LAN port, where they need no bearer token). The group document names the group ID, the
   membership, the engine name, the fingerprint, the members (ID, name, joined time), the host a joined Engine uses,
   whether a pairing code is open and until when, and the listening state (configured address, port, `active` and a
   reason when it is not). It never holds a key, a credential, a hash or a code. Documents live in
   `workspace_documents/group.py` with a published schema. Update the schema files with the repository's generators.
   Check: slice check and `python scripts/check_api_additive.py`.
8. **The LAN server.** `create_app` builds, when it is given a LAN binding, a second Starlette application beside the
   first and stores it in the application state. It serves only `get_group`, `pairing_hello` and `pairing_join`; every
   other path answers `endpoint_not_found`. Its request checks differ in four ways: the Host must be exactly
   `<address>:<port>`; any `Origin` is refused; the bearer token must be a paired credential (the hash of the token is
   in the group's members or it is the Engine's own joined credential) and it stands for a caller who holds scope
   `read` and the one operation `get_group`; the two pairing routes need no token. A new authenticator reads the
   group file only when it changes, as `StoreCache` does. `run_server` starts a second `uvicorn.Server` on a thread
   with the certificate and key files and a listener bound to the address, after the loopback server is up, and
   stops it first. When the address is not on the computer, the bind fails, one warning is logged, the loopback server
   serves on, and the group document says `active: false` with the reason `address_unavailable`. Test the checks
   with the ASGI app and one end-to-end test over a TLS socket on `127.0.0.1`. Check: slice check.
9. **Documentation.** `docs/user/API.md` (routes, codes `group_not_found` 404 and `pairing_failed` 403, the LAN rules);
   `docs/user/INSTALLATION.md` gets "Pair computers on your network" (make a group, set the address, show a code, join,
   reserve the address in the router, the firewall prompt, what a paired computer can do today, and that the key is
   shared by the group). Regenerate the help bundle. Plan updates: HOST.2 `Complete` with the date, HOST.3 `Next`,
   Appendix A Revision 8 (the text of H1 to H6 as approved). Check: documentation checks.
10. **Finish.** Run the fast check. Commit each step, with the identity in the norms. Push the branch. Open the pull
    request once CI is green.

## Norms and safeguards

- Escalation table: [`AGENTS.md` section 11](../../../../../AGENTS.md#escalation-in-a-spec-driven-unit).
- The only dependency change is H1. No `print()`, no bare `except`, no secrets in logs or in any document or error.
- Compare every secret and every proof with `hmac.compare_digest`. Use `secrets` for random values and the injected
  clock for time. The private key file and `group.json` are written with `write_private_file`.
- A change to the local HTTP API follows the [local HTTP API rules](../../../ARCHITECTURE.md#local-http-api-rules):
  additive only. A breaking report from the checker is an escalation.
- Run `git config user.name "Peter Pontbriand"` and `git config user.email "105376314+PeterPontbriand@users.noreply.github.com"`. No
  attribution of any kind in commits or in the pull request text that this repository forbids (`AGENTS.md` section 3).
- Tests make no network call beyond `127.0.0.1`, close every socket, server thread and file, and use no real
  interface address (an injected address source).
- Issue #116 evidence: stop and keep the output, as `AGENTS.md` section 10 says.

## Acceptance checks

- `git --no-pager diff --stat origin/main...HEAD` lists only allowed files. The fast check passes. CI passes.
- In two isolated settings folders under `.tmp/manual/` on one computer: `ian host group` in A, `ian host listen
  127.0.0.1` is refused (not private), `ian host listen 192.168.x.x` with this computer's own LAN address works,
  `ian service start` in A, `ian host pairing-code` in A, `ian host join <address> --code <code>` in B succeeds, `ian
  host members` in A lists B, and a second `join` with the same code fails.
- Without a group, `ian service status` and the API answers are unchanged and nothing listens beyond `127.0.0.1`.

## Report

The commit hash, the diff stat, the last fast-check result, the result of each acceptance check, and every
escalation with its table row.

## Handoff

HOST.3 uses the paired credential, `group.json` and the LAN app: it adds the backup download operation to the LAN
app's operation list and the group list that travels with backups. HOST.4 adds forwarding with the joined Engine's
credential. HOST.5 wraps `create_group` and `set_listening` in the guided designation and adds the role and counter.
HOST.6 adds names to the Host check.

## PR text

**Title:** `feat(engine-host): the group, pairing and LAN listening (HOST.2)`

**Description:**

An Engine can now create a group, show a pairing code and listen on one private LAN address, and a second Engine can
join with the code.

User-visible changes:
- New commands: `ian host group`, `status`, `pairing-code`, `join`, `members`, `remove`, `leave` and `listen`.
- New API operations under `/v1/group`, all additive, and two new reason codes, `group_not_found` and `pairing_failed`.
- The Engine can listen on a private LAN address with an encrypted connection. It does so only after `ian host listen`.
  The loopback port is unchanged.
- New dependency: `cryptography` (approved), which makes the group's certificate.

Not in this change: backup download, the connection target and forwarding, the role and failover, discovery and any
app change. They follow in HOST.3 to HOST.7.

## Change log

- 2026-12-29: the implementer added these files to the allowed files, because the work needs them: `investment_analysis_engine/api/lan.py`, `investment_analysis_engine/application/group_documents.py`, `investment_analysis_engine/cli_lan_server.py`, `investment_analysis_engine/workspace_documents/json_documents.py` (registers the group documents), `tests/application/_lan_server.py`, `tests/test_cli_lan_server.py`, `tests/api/test_outside_text.py` (the group names are text that another computer writes, so they join its marked set) and `tests/api/test_errors.py` (the two new failure codes). Later, the implementer added `mcp_adapter/investment_analysis_mcp/operations.json` (generated from the route table), `tests/_failure_code_table.py` (the four new exceptions), `tests/specimen/specimen-test.schema.json` (generated; it holds the failure code list) and the published schema files that hold the failure code list (`schemas/*.schema.json`). The listening state and the membership fields are plain text with their values in the description, because a coded enumeration needs a glossary term for each value.
