# Engine Host: Contract and Slice Plan

The plan for an always-on **Engine host**: one computer on the owner's local network that runs the Engine service for
every Suite app on that network, with a quick, explicit failover to another computer that has the Engine installed.

Placement among other work: [Master Plan, Engine host](../../MASTER_PLAN.md#8-ordered-implementation-steps--release-milestones).
This plan replaces the deferred slice [SVC.9, Remote access](../v0.2/service/SVC_CONTRACT_AND_SLICE_PLAN.md#svc9--remote-access).

## 1. At a glance

- **What it is:** the Engine work that lets one computer (the Engine host) keep the Engine's data for the whole
  network, lets every other computer that has the Engine installed hold recent checked copies of that data, and lets
  the user make any of those computers the Engine host with one explicit action.
- **What it is not:** a second writer of the data, a merge of two databases, a hosted or paid service, or an Engine
  that listens beyond the local network. It is not a change to any Suite app. The apps' parts are planned in their own
  repositories (HOST.7).
- **Rules it follows:** `AGENTS.md`; the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules); the
  decisions PI1 to PI44 in [Appendix A](#appendix-a-decisions-pi1-to-pi44), approved by the project owner on
  2026-12-29. Where an amendment in Appendix A replaces an earlier decision, the amendment wins.
- **Terms:** the *Engine host* is the always-on computer that runs the Engine service. A *standby* is another computer
  that holds the host's backups. The *connection target* is the setting that tells one PC's Engine whether to serve
  its own data or to forward requests to an Engine host. The *failover counter* is a number that rises by one at each
  promotion.
- **Budget:** USD 0. No paid service, certificate or hosted component.

## 2. Sequence and status

| Order | Unit | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Plan record](#plan-record) | Complete | 2026-12-29 |
| 2 | [HOST.1 A headless host and automatic backup checks](#host1--a-headless-host-and-automatic-backup-checks) | Complete | 2026-12-29 |
| 3 | [HOST.2 The group, pairing and LAN listening](#host2--the-group-pairing-and-lan-listening) | Complete | 2026-12-29 |
| 4 | [HOST.3 Backup download and backup pull](#host3--backup-download-and-backup-pull) | Complete | 2026-12-29 |
| 5 | [HOST.2c Remove the Engine's pairing and network port](#host2c--remove-the-engines-pairing-and-network-port) | Complete | 2026-12-30 |
| 6 | [HOST.4a The connection between two Engines](#host4a--the-connection-between-two-engines) | Complete | 2026-12-30 |
| 7 | [HOST.4b The connection target and forwarding](#host4b--the-connection-target-and-forwarding) | Complete | 2026-12-31 |
| 8 | [HOST.5a Moving the role](#host5a--moving-the-role) | Next | |
| 9 | [HOST.5b A replaced host and leaving](#host5b--a-replaced-host-and-leaving) | Planned | |
| 10 | [HOST.7 The Suite and the apps](#host7--the-suite-and-the-apps) | Planned | |
| 11 | [HOST.6 Discovery on the network](#host6--discovery-on-the-network) | Deferred | |

HOST.4a, HOST.4b, HOST.5a and HOST.5b use the Suite link, a separate service that pairs computers and carries requests between them
([Revision 10](#revision-10-the-suite-link-takes-the-connection-lk13-to-lk15)). HOST.6 moves to the link. The units from HOST.2 to HOST.5 run one after the other. Each unit leaves the Engine working for a user who never designates an Engine
host (PI39).

## 3. The units

### Plan record

- **Problem:** the plan for the Engine host had no place in the repository.
- **Decision:** this plan, with PI1 to PI44. It is documentation only.
- **Scope:** this plan, the Master Plan row, the milestones index and the pointer in the SVC.9 section.
- **Branch:** `docs/plan-engine-host`.
- **Detail:** [Appendix A](#appendix-a-decisions-pi1-to-pi44).

### HOST.1 — A headless host and automatic backup checks

- **Problem:** on Linux the Engine service starts at login, so a computer that nobody logs into never starts it. The
  Engine makes checked backups, but no one checks them again later, and a failed check is not visible.
- **Decision:** PI32 and PI33 (for the Engine's own backups), PI34 (the Engine's status field), PI35 and PI9's
  replacement. The start without a login uses systemd lingering.
- **Scope:** the Linux start at login keeps working with no login (the install script and its documentation, with the
  limit stated); a background check of the Engine's own backups, with typed settings; the `backup_checks` field of the
  Engine status; the documentation of what an Engine host needs.
- **Branch:** `feat/host-1-headless-host`.
- **Detail:** the [spec](specs/host-1.md).

### HOST.2 — The group, pairing and LAN listening

- **Problem:** the Engine listens on `127.0.0.1` only, so no other computer can use it.
- **Decision:** PI17, PI39, PI40 (the group part), PI41 (the join with a typed address) and PI42. The Engine listens
  only on the local network, with encryption that pins a certificate fingerprint at pairing.
- **Scope:** the group, its random ID, the pairing code, the certificate, the listening address setting and the paired
  credential. Discovery is HOST.6.
- **Branch:** `feat/host-2-group-pairing`.
- **Detail:** the [spec](specs/host-2.md).

### HOST.3 — Backup download and backup pull

- **Problem:** backups stay on the computer that made them.
- **Decision:** PI12, PI38 and the fetch part of PI33.
- **Scope:** a read-only call that sends a backup to a paired Engine; the pull job; retention; the check of each fetched
  backup; the group list and the Engine's settings that travel with the backups.
- **Branch:** `feat/host-3-backup-pull`.
- **Detail:** the [spec](specs/host-3.md); H7 to H15 in [Appendix A, Revision 9](#revision-9-backup-download-and-pull-h7-to-h15).

### HOST.2c — Remove the Engine's pairing and network port

- **Problem:** pairing and network access move to the Suite link, and HOST.2 is in no release.
- **Decision:** LK13 to LK15.
- **Scope:** remove the group, the pairing code, the certificate, the network port, the `ian host` commands, the
  `/v1/group` operations and the `cryptography` dependency. Keep the backup list, copy, retention and checks as code
  that the link connection will call.
- **Branch:** `feat/host-2c-remove-pairing`.
- **Detail:** the [spec](specs/host-2c.md); LK13 to LK15 in [Appendix A, Revision 10](#revision-10-the-suite-link-takes-the-connection-lk13-to-lk15).

### HOST.4a — The connection between two Engines

- **Problem:** an Engine cannot get a token from the Engine on another computer, so nothing reaches the Engine host.
- **Decision:** HL1 to HL4, HL6, HL7, HL9 and the first row of HL8.
- **Scope:** `ian host promote`, `use`, `allow`, `computers`, `remove`, `stop`, `pull` and `status`; the connection
  request; the computer credential and the backup key; copies of the Engine host's backups over the link.
- **Branch:** `feat/host-4a-connect`.
- **Detail:** the [spec](specs/host-4a.md).

### HOST.4b — The connection target and forwarding

- **Problem:** apps use the Engine on their own PC and cannot use an Engine host.
- **Decision:** PI26 to PI29, PI31, PI42, HL5, HL10, HL11 and FW1 to FW6.
- **Scope:** the connection target of the PC user's Engine; the forwarding of requests to the Engine host through the
  link; the `connection` field and its schema in `schemas/`; the `host_unreachable` error; the pause of the PC's
  schedules; the refusal of terminal commands while the PC uses a host.
- **Branch:** `feat/host-4b-forwarding`.
- **Detail:** the [spec](specs/host-4b.md).

### HOST.5a — Moving the role

- **Problem:** no other computer can take over as Engine host.
- **Decision:** HP1 to HP6 and HP8 to HP10, which settle PI11, PI13, PI36, PI37, PI40 and PI44 for the Suite link.
- **Scope:** the failover counter; connected computers offering their backup copies; promotion after a failure; the
  planned move, and the computers that follow it; one host only.
- **Branch:** `feat/host-5a-move-role`.
- **Detail:** [Appendix A, Revision 13](#revision-13-moving-the-engine-host-hp1-to-hp12); ⚠ no slice plan yet.

### HOST.5b — A replaced host and leaving

- **Problem:** an old host that returns still acts as the host, and a connected computer cannot leave.
- **Decision:** HP7 and HP11.
- **Scope:** the replaced host holds still; `ian host leave`.
- **Branch:** `feat/host-5b-replaced-host`.
- **Detail:** [Appendix A, Revision 13](#revision-13-moving-the-engine-host-hp1-to-hp12); ⚠ no slice plan yet.

### HOST.6 — Discovery on the network

- **Problem:** a user must type the address of the Engine host.
- **Decision:** PI14 and PI24. Needs the project owner's approval of the `zeroconf` dependency before the unit starts.
- **Scope:** the multicast announcement and lookup, and the list of known Engines with their newest backup times.
- **Branch:** `feat/host-6-discovery`.
- **Detail:** ⚠ no slice plan yet.

### HOST.7 — The Suite and the apps

- **Problem:** the apps need the banner, the switch dialog and the marker for failed backup checks, and the installer
  needs to install and update Engines together.
- **Decision:** PI19, PI29, PI30 and PI34. The suite repository holds the conventions. Each app repository and the
  installer plan their own part.
- **Scope:** none in this repository except the schemas that HOST.4 publishes.
- **Branch:** not in this repository.
- **Detail:** ⚠ no slice plan yet.

## 4. Scope limits

- No second writer: only the Engine host writes the accumulated data (PI1).
- No merge of databases, and no import of a late backup without an explicit restore (PI37).
- No hosting on the open internet. The Engine listens only on its own computer; the Suite link carries requests on the
  local network (LK13).
- No paid service. No dependency is added without the project owner's approval (`AGENTS.md` section 3).
- Read-only serving from a standby (PI15) is not planned.

## 5. Acceptance criteria

- A user who never designates an Engine host sees no change in behavior, no banner and no new setting to set.
- A low-power computer with 64-bit Linux installs the Engine, starts it with no login and checks its own backups.
- A computer that has the Engine installed becomes the Engine host with one explicit action and restores the newest
  backup that any paired computer holds.
- Every app on a PC follows that PC's connection target, and never uses the local data when the target is a host that
  cannot be reached.
- A failed backup check is visible in the Engine status without interrupting a user.

## 6. Background

On 2026-12-28 the project owner decided to leave a low-power computer running for scheduled refreshes.
The owner then asked how the Engine's data reaches the apps on
several PCs, how the data survives a sudden failure, and how another computer takes over without halting the Suite.
Appendix A records the decisions that answer these questions.

## Appendix A: decisions PI1 to PI44

The text below is the approved decision list, as it stood on 2026-12-29, with its headings moved down one level.
Revision 7 closes the list. The project owner approved it as a whole on 2026-12-29. Revisions 2 to 7 amend earlier
decisions in their own "Amendments" sections.

The **Engine host** is the always-on computer that runs the Engine service.

Status: draft for approval. Revision 7 (2026-12-29) covers first-time setup of an Engine host (PI39 to PI44). Revision 6 (2026-12-29) applies the owner's adjusted failover requirements (PI36 to PI38). Revision 5 (2026-12-29) settles PI28 and replaces PI8 and PI9 with PI32 to PI35. Revision 4 (2026-12-29) replaces PI5 and PI6 with PI26 to PI31. Revision 2 (2026-12-29) adds failover decisions PI11 to PI20 and amends PI1, PI2, PI4, PI5, PI6 and PI7; see "Revision 2" below. No code is written. Facts come from the Engine repository on 2026-12-29.

### Facts that shape the list

- The Engine keeps its data in one SQLite file (WAL mode). `DATABASE.md` says SQLite on network file systems is not supported. A file-sync tool such as Syncthing or Dropbox can therefore corrupt it.
- The Engine API listens on `127.0.0.1` only and accepts only the Host header `127.0.0.1` or `localhost`. Remote access is plan row SVC.9 (Deferred). Its open decisions are SS20 (listening address), SS21 (encryption without a paid certificate) and SS22 (pairing).
- The Engine already makes consistent, checked backups (`ian db backup`, `ian db backups`, `ian db restore`, API `/v1/database/backups`). They sit on the same disk as the database. It prunes only the backups it makes before an upgrade or a restore (newest five). `DATABASE.md` says to copy the data folder and the `backups` folder elsewhere with the Engine stopped. No Engine feature copies or checks backups off the device.
- The Desktop app uses an Engine on the same computer. It has no mode that connects to an Engine on another computer.
- Budget for paid services is USD 0.

### Decisions

**PI1. One Engine is the single source of truth.** The Engine host's Engine is the only process that writes the accumulated data. Other computers do not hold copies that sync back. *Recommended.* Reason: two-way sync of one SQLite database loses or corrupts data. Alternative (rejected): merge copies from several PCs.

**PI2. Other computers connect to the Engine host's Engine as clients.** The Desktop app and other Suite apps on a laptop or PC use the Engine host's Engine over the network, with a client token (the SVC.3 mechanism). They do not copy the database file. *Recommended.*

**PI3. Interim access today: an SSH tunnel.** Until SVC.9 ships, a computer reaches the Engine host's Engine through `ssh -L`, which makes the Engine host's loopback port appear as `localhost` on the PC. No Engine change is needed. A short guide records the steps. *Recommended.*

**PI4. Decide SS20 to SS22 now, as the first step of SVC.9.** Recommended answers, for your approval in a separate list: the Engine stays on loopback and a private network carries the traffic (SSH tunnel or a free WireGuard or Tailscale-style overlay), so the Engine needs no TLS and no certificate. Pairing uses the existing client tokens. The Engine never listens on the open internet (the SVC plan already says so).

**PI5. Add a remote-Engine mode to the Desktop app.** The Desktop app lets the user enter the address and token of an Engine on another computer, in addition to its installed or managed Engine. This is a Desktop unit, planned in the Desktop repository after PI4. Until then, the Desktop on a PC can use the tunnel from PI3 if its Engine settings allow a fixed address (to be confirmed in the Desktop repository). *Recommended.*

**PI6. Offline use is a separate local workspace.** When the Engine host or the network is down, a PC can use its own local Engine with its own database. That data stays separate and is never merged into the Engine host's data. *Recommended.* The Engine host's data is read again when the connection returns.

**PI7. Off-device backups, free and not in public cloud.** A scheduled job on the Engine host runs `ian db backup` daily. A second computer that is on regularly (a PC or another host) pulls the new backups over SSH with `rsync`. Retention: keep 14 daily and 8 weekly backups, and delete the rest with `ian db backup-delete`. A copy goes on a USB drive monthly. *Recommended.* Reason: the data holds personal-use Yahoo Finance data and your SEC name and email, so it must not go to a public service unencrypted. First step is a documented systemd timer and script with no Engine code change. Later option: build scheduled backups and retention into the Engine (a new unit).

**PI8. Reduce the chance of failure on the Engine host.** Boot from, and store the data on, a disk that survives frequent writes (an SSD, not a memory card). Use a power supply that meets the computer's rated needs. Shut the host down with `sudo shutdown`, not by pulling power. SQLite WAL survives a sudden power loss, but memory cards often do not. A UPS is not needed at this stage. *Recommended.*

**PI9. Check backups, not only make them.** Monthly, a PC restores the newest pulled backup into a scratch workspace and runs `ian db status`. A short guide records the steps. The spec confirms whether a command already re-checks an old backup. If none does, the Engine gets a verify command in a later unit. *Recommended.*

**PI10. Show when protection is stale.** The Engine status (and then the Desktop Refreshes or Overview screen) shows the age of the newest backup and of the last scheduled refresh, so a dead host or a silent backup failure is visible within a day. Needs an Engine status field and a Desktop display: a later unit. *Recommended.*

### Order of work

1. Now, small, no new Engine feature: enable-linger in the install script and docs; the backup timer, pull script, SSH-tunnel guide and restore-test guide (PI3, PI7, PI8, PI9). Do this before relying on the Engine host's accumulated data.
2. SS20 to SS22 decision list (PI4), then SVC.9.
3. Desktop remote-Engine mode (PI5).
4. Backup age and refresh age in the status and the Desktop (PI10); optional built-in scheduled backups (PI7 later option).

Scheduled refreshes (PL7) can start after step 1.

### What is not decided here

- A paid or hosted Engine (budget USD 0).
- Merging data from several Engines.

### Revision 2: failover to another host on the LAN

Requirements (project owner, 2026-12-29):
- After a sudden Engine host failure, any other LAN computer that has the Engine installed becomes the one Engine host with about one click.
- The other computers hold recent backups of the Engine host's data, and a new Engine host imports them quickly.
- With no Engine host designated, a user switches between hosts simply, without the original host running.
- The Suite keeps working on every LAN computer while the original host is repaired.

#### Findings that shape the proposal

- Single-writer stays the rule. The role of Engine host moves; the data is never merged from two writers.
- Backups hold the database only. The registered clients, their key hashes and the users are in `service-store.json` in the settings folder, outside the database. A new Engine host that restores only the database would reject every app's token. The service store must travel with the backups (or the apps must pair again).
- Schedules are in the database, so a restored host resumes scheduled refreshes with no extra step.
- A backup made by a newer Engine version is refused by an older one, so standby hosts must stay at the same version as the Engine host or newer.
- Failover loses the data written after the newest backup. It cannot be zero unless a second host writes in step, which this plan does not allow.

#### Decisions

**PI11. One Engine host at a time, named by a counter.** Each Engine keeps a role (`host`, `standby` or `client only`) and a failover counter. The counter goes up by one at every promotion. A computer that runs the host role with a lower counter than another it can see stops serving and becomes `standby`. This prevents two hosts from both writing after the old host comes back. Data the old host wrote after its last backup is kept as a backup file on that host and is never merged; it can be restored into a separate workspace to rescue figures by hand. *Recommended.*

**PI12. Standby hosts receive backups on their own.** Each standby Engine pulls the Engine host's newest backup over the LAN: after each scheduled refresh finishes, after any change that creates a new saved run, and at least hourly. It keeps the newest 7 daily and 4 weekly, and the service store and Engine settings that go with them. The Engine host offers a new read-only backup download call for this (today the API lists backups and does not send the file). Standby hosts verify each backup when it arrives. Newest-first order and the check use the existing backup identifier and its integrity check. *Recommended.* Data lost in a failover is at most the work since the last pull (minutes after a refresh, up to an hour otherwise).

**PI13. Promotion is one command and one button.** `ian host promote` and an API call do this in order: check the newest replicated backup, restore it with the existing restore (which first backs up the current data), apply its service store, add 1 to the failover counter, start serving on the LAN and advertise the new role. The Desktop app shows it as **Make this computer the Engine host**. It asks once to confirm when it can still see another Engine host running ("Another Engine host answered: switch it to standby?"), and does not ask when it cannot see one. *Recommended.*

**PI14. Computers find each other without the original host.** Each Engine advertises itself on the LAN by multicast DNS (name, role, failover counter, newest backup time, Engine version). Apps list the hosts found, with the role and the age of each one's data, and the user picks one with a click. A manual address entry stays as a fallback for networks that block multicast. This is the switch that works with no Engine host designated and no original host running. *Recommended.*

**PI15. A standby host can show data read-only before promotion.** When no Engine host answers, an app can connect to a standby host that serves its newest replicated backup read-only, so figures stay readable at once. Refreshes and new analyses wait until the computer is promoted. *Recommended as a second step, after PI13 and PI14.* Alternative: skip it, because promotion is one click.

**PI16. Tokens survive failover.** The replicated service store keeps registered clients valid on the new Engine host. Apps keep the same address-independent client identity and look up the host by PI14, not by a fixed address. If a store copy is missing or older, an app pairs again with a pairing code. *Recommended.*

**PI17. LAN pairing and encryption (decides SS20 to SS22 for the LAN).** A computer joins the LAN group once, by entering a pairing code shown on the Engine host. The pairing pins the group's self-made certificate fingerprint, so traffic between Engines and apps is encrypted with no paid certificate and no certificate authority. After that the Engines trust each other for replication, and each app has its own client token. The Engine never listens beyond the LAN. This replaces the "stay on loopback" answer in PI4 and needs a separate approval of its detail. *Recommended.*

**PI18. Return of the original host.** When the repaired host starts, it sees the higher counter (PI11), becomes `standby`, keeps its own newer data as a backup file, and starts pulling backups (PI12). Making it the Engine host again is the same promotion as PI13. *Recommended.*

**PI19. Version rule.** The Suite installer updates all Engine installs on the LAN together, standby hosts first. An app shows a warning when a standby host's Engine is older than the Engine host's, because that host cannot restore the newest backup. *Recommended.*

**PI20. Build in stages.** Stage 1 is manual and small: backup download call, pull job with the service store, `ian host promote`, role and counter, and a short guide with the manual address entry. Stage 2 adds discovery and pairing (PI14, PI16, PI17) and the Desktop picker and one-click button (PI5, PI13). Stage 3 adds read-only standby serving (PI15) and the status warnings of PI10. *Recommended.* This makes SVC.9 (remote access) required instead of Deferred, and it needs its own plan in the Engine repository.

#### Amendments to PI1 to PI7

- **PI1.** The Engine host is still the single source of truth, but the role can move (PI11). The text "other computers do not hold copies" now reads "other computers hold only read-only replicated backups".
- **PI2.** Clients find the Engine host by discovery (PI14), not by a fixed address.
- **PI4.** Replaced by PI17 for the LAN. SSH tunnel remains the interim until stage 2.
- **PI5.** The Desktop picker lists discovered hosts and has the promote button (PI13, PI14).
- **PI6.** Offline use keeps its own local workspace, but with a standby host nearby the user can promote instead.
- **PI7.** The standby hosts are now the first off-device copy. The monthly USB copy and one copy outside the home stay as the guard against losing every LAN computer (fire, theft).

#### Cost and risks, stated plainly

- This is a new work package of several units, bigger than the earlier small first step. Stage 1 alone is usable and does not need new Desktop screens.
- Multicast discovery fails on some Wi-Fi and guest networks. The manual address (stage 1) covers that.
- A network split (the old host alive but unreachable) can leave two hosts serving until they see each other. The counter fixes this when they meet, and the confirm step in PI13 lowers the chance, but the work done on the stranded host in the meantime is saved as a backup only, not merged.

### Revision 3: reuse existing tools or build custom (PI21 to PI25)

Licences and behavior below come from my knowledge of each project. The searches I ran did not return the pages' contents. Each item is checked again before its unit starts. Tailscale changed its plans on 2026-04-08 and I did not confirm its current free-plan limits.

| Part of the plan | Existing tool | Licence, cost | Install burden | Fit |
| :--- | :--- | :--- | :--- | :--- |
| Distribute backup files to standby hosts | Syncthing | MPL-2.0, free | A second program with its own settings on every host, paired by device ID | Safe for a folder of finished backup files, never for the live database. Cannot hand over the service store with the same checks or run promotion. Has its own web page, so no one-click flow. |
| Same | Plain `rsync` or `scp` over SSH from a timer | Free, ships with Linux and macOS, needs OpenSSH on Windows | Small | Fine for stage 1 on the Engine host to a few hosts. Not a Windows-friendly one-click story. |
| Replicate the live SQLite database | Litestream | Apache-2.0, free | One more program, one-way replication to a file, SFTP or object store | Gives near-zero loss, but copies the database file stream and not the service store. Does not do promotion or role. Conflicts with the Engine's own WAL and backup handling unless the Engine is built around it. |
| Same | LiteFS | Apache-2.0, free | Needs FUSE (Linux and macOS only) and a lease service | Rejected: no Windows, heavy. |
| Same | rqlite | MIT, free | Separate database server, 3 nodes for fault tolerance | Rejected: replaces the SQLite file the Engine uses. |
| Find hosts on the LAN | `zeroconf` (Python library) | LGPL-2.1, free | One new Python dependency, pure Python, runs on Windows, macOS and Linux | Good fit for PI14. Needs your permission to add a dependency (AGENTS.md section 3). LGPL needs a licence check in the Suite licensing plan. |
| Encrypt traffic and reach hosts | Tailscale | Client is open source, the coordination service is run by the company. A free personal plan existed, limits unconfirmed after April 2026 | Account sign-in and a client on every host | Works across networks, not only the LAN. Depends on an outside account. |
| Same | WireGuard | GPL-2 (kernel), free | Manual keys and configuration on every host | Too much setup for a non-technical user. |
| Same | Self-made certificate fingerprint pinned at pairing (PI17) | Standard library and the Engine's existing HTTP stack | None for the user | Needs no outside service. Custom code, but small and well understood. |

**PI21. Build the failover logic ourselves.** The role, counter, promotion, service-store handling and pairing are specific to the Engine and none of the tools does them. A tool that moves files would still leave this logic to build. *Recommended.*

**PI22. Use the Engine's own backup download call for distribution, not Syncthing.** The Engine already makes checked backups. Standby hosts pulling them through a new read-only call gives one product, one pairing, one place to show status, and the same install on Windows, macOS and Linux. Syncthing would add a second program to install and learn, and its pairing is separate from the Engine's. Optional: a user who already runs Syncthing can point it at the backups folder, and the guide says that is safe for the `backups` folder only, never for the live database. *Recommended.*

**PI23. Do not use Litestream, LiteFS or rqlite.** They give a smaller data-loss window, but they would replace the Engine's backup, upgrade and restore rules, do not carry the service store, and (LiteFS, rqlite) fail the Windows or SQLite-file requirement. The loss window of PI12 (minutes after a refresh) is acceptable for a watchlist of saved runs. Revisit only if a real loss makes it matter. *Recommended.*

**PI24. Use the `zeroconf` library for discovery, with your permission.** A hand-written multicast DNS client is error-prone on three operating systems. The cost is one new Python dependency under LGPL-2.1. The Engine's `pyproject.toml` is not changed until you approve it. The typed-address fallback needs no library. *Recommended.*

**PI25. Offer Tailscale or WireGuard only as a documented option for access from outside the LAN.** The Suite does not require them and does not depend on an outside account. *Recommended.*

Effect on the plan: PI12 and PI14 stay as written, with PI22 and PI24 naming the mechanisms. PI20 stage 1 keeps `rsync` over SSH as the manual distribution until the download call exists.

### Revision 4: explicit switching, the banner, and where the shared code lives (PI26 to PI31)

Requirements (project owner, 2026-12-29):
- A Suite app on a PC changes between the configured Engine host and a local Engine and database only when the user directs it.
- While a Suite app does not use the configured Engine host, every screen of the app shows that fact prominently.
- Every Suite app (Desktop, Portfolio, Assistant and later ones) uses the same mechanism. The code is not copied into each repository.

#### Findings that shape the proposal

- Desktop and Portfolio are Tauri apps (Rust back end, TypeScript front end). The Assistant has no code yet. The Engine is Python. Shared code in one language cannot serve all three.
- The Desktop today starts the Engine service through `ian` commands and makes one HTTP request itself (`service.rs`). It never reads the Engine's credential or store. The Suite direction says each app reaches the Engine only through the versioned HTTP API, as a client of its own.
- The hard parts of the plan are certificate pinning, pairing, discovery, the failover counter and the token store. Copying them into every app would repeat the most error-prone code.

#### Decisions

**PI26. The Engine owns all connection logic; apps keep one local connection.** Every PC with Suite apps keeps its own Engine installed and running, as today. The apps keep connecting to that local Engine service on loopback, exactly as now. That service has a *connection target* setting: `Engine host <name>` or `this computer`. When the target is a host, the local service forwards the app's requests to that host (with pinned encryption, discovery, pairing and the replicated tokens of PI16). The app needs no certificate code, no discovery code and no failover code. Pairing, discovery, promotion and forwarding are written once, in Python, in the Engine repository. *Recommended.* Alternative: a shared Rust crate that each Tauri app links. Rejected as the main route because the Assistant may not be Rust, and each app would need a dependency change and a version pin for every fix.

**PI27. Switching happens only on an explicit command.** The target changes only when the user chooses **Use Engine host \<name\>** or **Use this computer's own Engine** in an app, or runs `ian host use`. The Engine never falls back to the local database when the host is unreachable. It answers with an error that says the Engine host cannot be reached, and the app shows that error and the choice to switch. Promotion (PI13) is a separate explicit command. *Recommended.*

**PI28. The target belongs to the PC user, not to one app.** One setting serves every Suite app on that PC. If Desktop switches to the local Engine, Portfolio follows, and its banner (PI29) shows it. Reason: Desktop on one database and Portfolio on another at the same time is the confusing case this rule exists to prevent. Alternative: a target for each app. Rejected unless you want it, because two apps would then show different data for one watchlist. *Recommended; please confirm.*

**PI29. The Engine reports the connection state, and every app shows the banner.** `GET /v1/info` (and the status document) gains a `connection` field: the target, the name and role of the Engine that answers, the failover counter, the age of the data, and a state of `configured_host`, `local`, `other_host` or `host_unreachable`. When the state is not `configured_host`, each app shows a banner at the top of every screen, not dismissible, with the host name and a button to switch. The wording and behavior are one ruling in the Suite conventions (the suite repository's screen conventions). The Engine publishes a JSON schema of the `connection` field in its `schemas/` folder, and each app tests against it. Each app writes only a small banner component. *Recommended.* The state `configured_host` shows no banner.

**PI30. Where each part lives.** *Recommended.*

| Part | Home |
| :--- | :--- |
| Role, failover counter, promotion, backup pull, discovery, pairing, pinned encryption, forwarding, target setting, `ian host` commands | Engine repository (new work package, with the SVC.9 plan) |
| The `connection` field and its schema | Engine repository (`schemas/`, API documentation) |
| Banner and switch-dialog behavior and wording; the rule "switch only on explicit command" | Suite repository (screen conventions and `DIRECTION.md` ruling) |
| One banner component and one switch dialog each | Each app repository, small, tested against the schema |
| Installing the Engine on another computer, updating all Engines together (PI19) | Suite installer |

**PI31. Costs and risks.** Every PC with Suite apps must run its own Engine (they do now, so no extra install). Forwarding adds one more hop and one more failure case, which the `host_unreachable` state covers. The forwarding design must settle how the app's token is checked on the host: the replicated service store (PI16) makes the same token valid there, and the unit's spec confirms it. If forwarding proves too complex, the fallback is a shared Rust crate for the Tauri apps. *Noted risk, no decision needed.*

#### Amendments

- **PI5** (Desktop remote-Engine mode) is replaced by PI26 to PI29. The Desktop gets the banner and switch dialog, not its own remote client.
- **PI6** (offline use) is replaced by PI27: switching to the local Engine is always the user's explicit choice.
- **PI20** stage 2 now reads: discovery, pairing, forwarding and the `connection` field in the Engine; the banner convention in the Suite; the banner and switch dialog in each app.

### Revision 5: one setting per PC, hardware, and automatic backup checks (PI32 to PI35)

Requirements (project owner, 2026-12-29):
- PI28: the connection target applies to the one Engine on the PC and so to every Suite app on that PC.
- PI8: the first Engine host's hardware is immaterial to these decisions. The owner may use any computer that meets the needs in PI32, once checked.
- PI9: backup checks run by themselves, with as little user effort as possible.

#### Decisions

**PI28 (settled).** The connection target is a setting of the PC user's one Engine. Every Suite app on that PC follows it, with no per-app target. The question in Revision 4 is closed.

**PI32. Hardware requirements, not a hardware choice (replaces PI8).** An Engine host needs: storage that survives frequent writes (an SSD, not a bare memory card); a way to shut down cleanly when headless; the Engine's supported operating system. A power button that starts a clean shutdown meets the second need, since it needs no keyboard. Whether the owner's own computer works is checked by the owner later and does not affect any other decision. The guide for a host names these needs and no brand or model. *Recommended.*

**PI33. Automatic backup checks in the Engine (replaces PI9).** The Engine service does the checking itself, in a background thread that never blocks an app. It works as follows. *Recommended.*
1. **When it runs.** When the Engine service starts (a PC's login start is the "power up"), and then while it runs, it looks at each backup it holds. A backup is *due* when it has never been checked or its last check is older than a setting. The Engine records the time and the result of each check, per backup file, in its own state.
2. **Which backups.** Its own backups, and, when the PC uses a remote Engine host (PI26), the host's backups it fetched (PI12 now applies to every PC that uses a remote host, not only to standby hosts; a setting turns the fetch off and limits the number kept).
3. **What the check is.** The Engine runs the same inspection code that `ian db status` runs, on the backup file, plus a SQLite integrity check, on a read-only copy or read-only open so the live database and the backup are not changed. The spec confirms whether the `db status` code already includes an integrity check. If it does not, the check adds one and the documentation says so. The user does not read a guide or run a command.
4. **Settings.** Typed, documented settings with defaults: checks on or off, the number of days between checks (default 7), the most backups checked per start (default 3, newest first), and the most backups fetched and kept. They sit in the settings folder like the other Engine settings.
5. **Failure.** A failed check never interrupts the user. The Engine records it and exposes it in its status (PI34).
A monthly manual restore test is no longer required of the user. A restore stays an explicit user command (`ian db restore`, or the promotion in PI13).

**PI34. Show a failed check without interrupting work (extends PI10).** The Engine status document gains a `backup_checks` field: the time of the newest successful check, the number of failed checks, and for each failed one the backup, the time and the reason. Each Suite app shows an unobtrusive marker (a small badge on the Settings or Engine item of the sidebar, not a pop-up and not a banner like PI29's). Selecting it opens a page that lists failed checks and what to do (make a new backup now, fetch the host's backup again, or restore an older one). The marker also appears when the newest backup is older than a set age (PI10) or when no check has succeeded for a long time. The Suite conventions define the marker once (as for PI29). *Recommended.*

**PI35. Checks stay out of the user's way.** A check starts only after the Engine has answered its first request, runs at low priority, handles one backup at a time, and stops when the service stops. A fetch on the LAN is limited in speed and size, skips a day when the host is unreachable, and never retries more than once a minute. A failure of the checking code itself is logged and never stops the service. *Recommended.*

#### Amendments

- **PI8 and PI9** are replaced by PI32 and PI33.
- **PI12** now says: every PC that uses a remote Engine host fetches its backups, as well as standby hosts. A PC without enough space turns the fetch off.
- **PI10** is extended by PI34.
- **PI20** stage 1 now includes the automatic check (PI33) for the Engine's own backups. The fetch part of it follows the backup download call.

### Revision 6: adjusted failover requirements (PI36 to PI38)

The failover requirements of Revision 2 now read (project owner, 2026-12-29):
- After a sudden Engine host failure, any other LAN computer that has the Engine installed can become the one Engine host with about one click.
- When designating a new Engine host, the user is told to start other LAN PCs that have the Engine installed, in case they hold newer backups than the new Engine host does.
- The new Engine host imports the most recent backups found on the LAN quickly.
- The Suite keeps working on every LAN computer while the original host is repaired.

#### The removed requirement

The removed line was my paraphrase of the last paragraph of the owner's first failover message: "when no single Engine host has been designated, there must still be a way to switch which host a user uses without an elaborate process, and without requiring the original host to be functional." I took it to mean the *client side* of a failover: after the original host dies and before or after another host is designated, the user of any PC can point that PC's apps at a different Engine (another host, or the PC's own) without the dead host's help. It is a separate need from promotion, which is the *host side*.

Nothing is lost if the line stays removed, on one condition. Two things it covered still have to exist, and they already do in this list: the explicit switch (PI27) and a way for each PC to find the new Engine host without typing its address (PI14). Without PI14, every PC's user would type the new host's address by hand after a failover. I therefore keep PI14 (discovery) and PI27, and I do not restore the requirement as a line of its own. PI15 (read-only standby serving before promotion) was the part that served "no host designated". It is no longer required, because a promotion is one click. I move PI15 to *optional, not planned*.

#### Decisions

**PI36. Promotion looks for newer backups on the LAN first.** When the user selects **Make this computer the Engine host** (PI13), the Engine does this in order. *Recommended.*
1. It lists the other Engines it knows from pairing (PI17), each with its name, whether it answers now, and the time of the newest backup it holds of the Engine host's database. The database's own ID (the identity row that backups keep) matches backups to the right database.
2. It shows a message: "Start the other computers that have the Engine installed, so that the newest backup is found. These did not answer: *names*." The user can wait, or continue. The promotion never blocks on a computer that stays off.
3. It fetches the newest backup of that database from whichever Engine holds it, its own included. It checks that backup (PI33) before it restores. It restores it with the existing restore, which backs up the current data first, and goes on as PI13 describes.
4. If the restored backup is not the newest one the Engine host ever made (a PC that held a newer one stayed off), the Engine says so in the confirmation: "The newest backup found is from *time*."

**PI37. A late backup is never imported on its own.** After a promotion, the new Engine host keeps writing. When a PC with a newer backup of the old data starts later, that backup is kept as a file and offered in the backups list. The Engine never imports it automatically, because that would replace the data written since the promotion. Importing it stays an explicit restore, which makes a backup first. *Recommended.*

**PI38. Every Engine offers its backups to paired Engines.** The backup download call (PI12) is not limited to the Engine host. Each paired Engine can offer its held backups of a database to any other paired Engine, after pairing and with the same token rules (PI16, PI17). This is what lets PI36 find the newest backup on the LAN. A backup carries the failover counter and the host's name from when it was taken, so the user sees where it came from. *Recommended.*

#### Amendments

- **PI13** gains the steps of PI36 before the restore.
- **PI14** (discovery) gains the list of known Engines with their newest backup times.
- **PI15** is optional and not planned.
- **PI20** stage 1 gains the backup download call on every Engine (PI38) and the search in PI36. Stage 1 can use the typed-address fallback in place of discovery, so the user types the other PCs' addresses once.

### Revision 7: designating an Engine host for the first time (PI39 to PI44)

The earlier revisions cover a failover. They do not fully cover the first designation on a LAN. These gaps were open:
- PI13 and PI36 assume a replicated backup exists. At first designation there is none.
- PI17 says how a computer joins a group but not how the group is created.
- PI26 and PI16 assume that the host already knows the apps. At first setup each PC's apps are registered with that PC's own Engine only.
- Nothing says what happens to the data a PC already holds in its own Engine.
- Nothing says what a PC shows before any designation.

#### Decisions

**PI39. Before any designation, nothing changes.** Each PC's target is `this computer`. There is no group, no banner and no backup fetch (PI29 shows the banner only when a configured Engine host exists and is not in use). A user who has one PC never sees any of this. *Recommended.*

**PI40. Designating the first Engine host is a guided action on the chosen PC.** **Make this computer the Engine host** (the same button as PI13) first asks where the host's data comes from: *this computer's current data* (the default), *a backup file*, or *an empty database*. With no group and no other Engines found, it skips PI36's search, creates the group (a random group ID and the certificate fingerprint of PI17), sets the failover counter to 1, starts serving on the LAN and shows a pairing code. It tells the user that the PC should stay on and awake for scheduled refreshes. *Recommended.*

**PI41. Other PCs join with the pairing code.** On each other PC, **Use an Engine host** finds the host by discovery (PI14), asks for the code, joins the group and sets the target to the host. The PC keeps its own previous data as its local Engine's database. The Engine never merges that data into the host's. The user can switch back to it at any time (PI27). Copying a PC's watchlists to the host is not part of this plan. If the user needs it, it is a later unit that needs an export and import of watchlists, which the Engine does not have today (to be confirmed). *Recommended.*

**PI42. A paired PC speaks for its apps.** A PC's Engine authenticates to the host with its own paired credential, and passes on the name and scopes of the app that made the request. The host limits those to what it granted that PC when it joined. No app registers again on the host. After a failover, the new host already knows every paired PC from the group list that travels with the backups, so the PCs stay paired. This replaces the app-token replication of PI16 and settles the open question in PI31. *Recommended.*

**PI43. Leaving the arrangement is also explicit.** **Stop being the Engine host** turns a host back into a PC with its own Engine and keeps its data and backups. **Leave this LAN's Engine host** sets a PC's target back to `this computer`. Neither deletes anything. If the host stops being the host while PCs still use it, those PCs show the banner of PI29. *Recommended.*

**PI44. The first designation needs the same safeguards as a failover.** The Engine takes a backup of the chosen PC's data before it starts serving. It refuses to designate a second host while it still sees a running host in the group (it asks the user to switch that one to standby first). The first off-device backup copy (PI12) is fetched by the other PCs as soon as they join. *Recommended.*

#### Amendments

- **PI16** is replaced by PI42 for apps. The group list (paired PCs and their credentials) travels with the backups, not the apps' tokens.
- **PI31** is settled by PI42.
- **PI20** stage 1 now includes the guided first designation (PI40) and the join with a pairing code (PI41), using a typed address in place of discovery.

### Revision 8: group, pairing and LAN listening (H1 to H6)

The project owner approved H1 to H6 on 2026-12-29. They fill the gaps that PI17 and PI39 to PI42 leave. They change no approved decision.

#### What the code shows

- The Engine API listens only on `127.0.0.1`, over plain HTTP, and its Host check accepts only `127.0.0.1` and `localhost`.
- Python's standard library cannot make a certificate. `openssl` is missing on most Windows computers. The only complete route is the `cryptography` package. It is not a dependency of the Engine today (it appears in `uv.lock` only through a development tool).
- A web server (uvicorn) takes one certificate for all its sockets. The loopback port must stay plain HTTP, because every app uses it. A second server object, on its own thread, therefore serves the LAN with TLS.

#### Decisions

**H1. Add the `cryptography` package as a dependency.** It makes the group's self-signed certificate (an ECDSA P-256 key, valid 10 years). It is Apache-2.0 or BSD licensed, free, and has ready-made wheels for Windows, macOS, Linux x86_64 and Linux ARM64. Changing `pyproject.toml` and `uv.lock` needs the project owner's approval (AGENTS.md section 3). Alternatives: call the `openssl` program (breaks on Windows), or write our own signing code (unsafe). No alternative is as small and safe.

**H2. One certificate for the whole group, shared with every paired Engine.** The group has one key pair. The founding Engine makes it, and each Engine that joins receives it over the paired connection. Reason: after a failover (PI11, PI13) the new host must answer under the same fingerprint, or every PC must pair again; and PI38 lets any paired Engine offer backups. Cost: a stolen paired PC holds the group key. Removing that member (a command in this unit) stops its credential at once. Changing the group key is a later unit and means pairing again. Alternative: one certificate for each Engine, pinned one by one. It needs more pairing steps and a fingerprint list that travels with the backups.

**H3. The pairing code has 16 characters, lasts 10 minutes, and works once.** It is shown as `XXXX-XXXX-XXXX-XXXX` (letters and digits with no look-alikes, 80 bits). The joining Engine checks a proof that only a holder of the code can make, and that names the certificate. A fake host on the network therefore fails, and the joiner sends nothing secret to it. The host stops the code after 5 wrong tries. The joining Engine makes its own paired credential and sends it only after the host has proved itself, so the host never sends a credential to an unproven peer. A shorter code (6 digits) would let an attacker on the network guess it offline in seconds.

**H4. The Engine listens on the LAN only when told to, on one private address.** Nothing changes until a group exists and the user runs `ian host listen` (PI39). The address must be a private IPv4 address (10.x.x.x, 172.16 to 172.31, 192.168.x.x or 169.254.x.x). The Engine refuses `0.0.0.0`, loopback, public and IPv6 addresses, so it never listens beyond the LAN (PI17). `ian host listen` with no address picks the address the computer uses to reach its network, and the user can give another one. The fixed port is 49327 by default. The choice is stored in a `group.json` file in the settings folder, as the allowed origins are, and not in `.env`, because a command changes it. If the address is not on the computer after a restart (a changed DHCP lease), the Engine logs one warning, keeps serving on loopback, and shows `lan_listening: false` in its status. The guide tells the user to reserve the Engine host's address in the router. IPv6 and listening on every address are out of scope.

**H5. What a paired credential may do in this unit: read the group's status.** The LAN port accepts only paired credentials and the two pairing calls. It refuses the administrator credential, client tokens and any browser origin. The paired credential opens one operation, `GET /v1/group`. HOST.3 (backup download) and HOST.4 (forwarding) add what else it may do.

**H6. Scope of the unit.** The unit adds these commands and API calls, all additive: `ian host group` (create the group), `ian host status`, `ian host pairing-code`, `ian host join ADDRESS`, `ian host members` and `ian host remove MEMBER`, `ian host leave`, `ian host listen`. The same actions are API operations (`/v1/group...`) so that the apps can call them later. The guided first designation, the failover counter, the role and discovery stay in HOST.5 and HOST.6. A user who never makes a group sees no change.

### Revision 9: backup download and pull (H7 to H15)

The project owner approved H7 to H14 on 2026-12-29, and H15 the same day. They fill the gaps that PI12, PI33 and PI38 leave.

**H7. Read-only calls for paired Engines.** `GET /v1/group/backups` lists the backups the Engine holds, with size and SHA-256. `GET /v1/group/backups/{backup_id}` streams one database file. The paired credential gets these, `GET /v1/group` and the state call of H9.

**H8. Which backups an Engine offers.** Every backup of the default user database it holds, its own and copied ones, each copied one marked with the Engine that made it.

**H9. What travels with the backups.** The service store and the member list, in `GET /v1/group/state`. Settings files do not travel in this unit.

**H10. Where a copied backup goes.** `backups/<database name>/fetched/<source>/`, apart from the Engine's own backups. The joiner knows one other Engine, the one it joined, so the source folder is `host`; the host's name is kept beside it.

**H11. When the pull runs.** A background thread, every 10 minutes (a setting), and `ian host pull` once. Only an Engine that joined pulls, because an Engine that founded a group has no address for its members; discovery (HOST.6) changes this.

**H12. Retention.** The newest backup of each of the last 7 days and of each of the last 4 weeks that have one, at most 11 files (a setting). Older ones are deleted only when every wanted backup is there.

**H13. The check of each copied backup.** Size and SHA-256, then the PI33 check. A failed one is deleted and shows in `backup_checks` with the source's name.

**H14. ARM64.** A CI job on a Linux ARM64 runner runs the fast tests and the installed-package check.

**H15. The host makes backups after changes.** The pull is only useful when the host has a fresh backup. An Engine with paired computers makes one (kind `automatic`) after its database file changed, at most every pass, and keeps the newest 24.

### Revision 10: the Suite link takes the connection (LK13 to LK15)

The project owner approved these on 2026-12-30. Where they differ from an earlier decision, they win. In particular,
they replace H1 to H6, the pinned connection of H11, and the `zeroconf` dependency of PI24.

**LK13. The Engine host.** The Engine keeps the choice of which computer's Engine to use, the failover role and counter, backup list, download, schedule, retention and checks. It loses pairing, certificates, discovery and its network port. When the target is another computer, the local Engine passes the request to a local address from the link. Apps need no change for this. HOST.3 asks the link who is paired and fetches through it. HOST.4 gets smaller, and HOST.6 moves to the link.

**LK14. The pairing code in the Engine.** The number-matching pull request (525) is closed without a merge. HOST.2, which is in no release, is removed by HOST.2c, with its network port and the `cryptography` dependency. HOST.3 can merge; its network part moves to the link later.

**LK15. Release.** The next Engine release waits only for the removal in LK14, not for the link. Sharing between computers arrives with the link.

### Revision 11: the Engine host over the link (HL1 to HL12)

The project owner approved these on 2026-12-30. They settle how one Engine gets a token from the Engine on another
computer. Where they differ from an earlier decision, they win. Any computer that runs the Engine can be the Engine
host. No decision depends on a manufacturer, a model or a processor type.

- **HL1. The Engine asks for its own confirmation.** Link pairing alone gives no access to the Engine. On the PC the
  user runs `ian host use NAME`, which shows a 6-digit number. On the host the user runs `ian host allow`, which shows
  the same number and asks whether to allow it. Nothing is typed. Reason: the link passes every connection to the
  Engine from `127.0.0.1`, so the Engine cannot tell the link from another program or user account on the host.
- **HL2. The request needs no token.** It works only on a computer that offers its Engine. Only one request waits at a
  time. It ends after 2 minutes. A request from a web page is refused.
- **HL3. One credential for each computer.** It is not an app's token. The host stores only its hash. The PC keeps it
  in a private file in its settings folder. `ian host computers` lists the computers and `ian host remove` ends one
  computer's access.
- **HL4. The credential survives a failover.** The hashes travel with the backups (PI42). The PC ties the credential to
  the Engine host arrangement, not to one computer's name.
- **HL5. What the credential allows.** Read, analyze, edit, and database status, backup and upgrade. The app's own
  rights on the PC still limit each request (PI42). Erase, restore, client registration and stopping the service stay
  on the host.
- **HL6. The Engine runs the `ian-link` commands.** A host runs `ian-link share engine PORT` at each start. A PC runs
  `ian-link open engine --on NAME` at each start and again after a failed connection. The Engine uses the `ian-link` on
  the program path, or the one a setting names. A user with one computer sees no change (PI39).
- **HL7. Becoming the Engine host.** `ian host promote` offers this computer's current data (the PI40 default). HOST.5
  adds the other data choices, the failover counter and failover.
- **HL8. Order.** HOST.4a (promote, use, allow and backup copies over the link), then HOST.4b (forwarding), then
  HOST.5.
- **HL9. A second, read-only key for backups.** The host gives each confirmed computer one shared backup key. A
  confirmed computer offers its backups to holders of that key, and nothing else. HOST.5 builds the search.
- **HL10. No silent fallback.** The target changes only on the user's command (PI27). If the host does not answer, the
  app shows an error. Until the app banners exist (HOST.7), an app shows no sign of a switch back to local data.
  `ian host status` shows the target.
- **HL11. Versions.** A warning appears when the host's Engine is older than the PC's (PI19). Nothing is refused for
  that reason.
- **HL12. The two-computer check waits for link test builds.** CI tests each unit with a stand-in link.

### Revision 12: what a computer that uses a host does (FW1 to FW6)

The project owner approved these on 2026-12-31. They settle what HOST.4b does.

- **FW1. What goes to the host.** Everything about the user's data: watchlists, runs, refreshes, schedules, analyses,
  portfolio analyses, the name and email, and the database's status, backups and upgrade. Lookups such as prices and
  company details go too, so that one computer asks the data providers. The PC answers its own description,
  application registration, the service's status and stop, and help.
- **FW2. Sample workspaces stay on the PC**, also while it uses a host. Its other workspaces are the host's.
- **FW3. Terminal commands are refused while the PC uses a host**, except `ian host`, `ian service`, `ian client`,
  `ian about` (the version) and help. A new command is refused until it is listed. One computer then never shows two
  sets of data. A later unit plans how the commands work with a host, and then allows them again.
- **FW4. Switching back.** `ian host use --this-computer` switches the apps to the PC's own data. The connection and
  the backup copies stay, so `ian host use NAME` needs no new number.
- **FW5. The PC's own schedules pause while it uses a host.** They run again after it switches back.
- **FW6. One two-computer check** covers HOST.4a and HOST.4b.

### Revision 13: moving the Engine host (HP1 to HP12)

The project owner approved these on 2027-01-01. They settle HOST.5. Where they differ from an earlier decision, they
win. HP8 narrows PI27, and HP9 narrows PI40. A *connected computer* is one that the Engine host confirmed.

The owner's rule: other computers follow by themselves only when the move of the host is deliberate. After an
unexpected failure, no computer touches anything until it is expressly told to, after an investigation.

- **HP1. One counter, no new role.** Each promotion adds 1 to the failover counter. The Engine records the counter and
  the database's identity with each backup. There is no separate `standby` role, because every connected computer
  already copies backups.
- **HP2. Connected computers offer their backup copies.** Each connected computer shares its Engine on the link. Only
  the shared backup key (HL9) opens it, and only to read backups of the host's data. It never offers the computer's
  own local data.
- **HP3. Promotion when the host is gone.** The user runs `ian host promote` on a connected computer. It asks each
  paired computer for its newest backup of the host's data, names the computers that did not answer and asks whether
  to continue. It fetches the newest backup (highest counter, then latest time), checks it, shows its time, backs up
  this computer's data and restores it. It then serves as host, and its apps use that data. A computer that never
  connected has no copy. There, `promote` starts a new host with that computer's own data.
- **HP4. What the new host takes over.** The old host's user, name and email, workspaces and connected computers. It
  keeps its own registered apps, so no app registers again. Settings files, strategy settings included, do not travel.
- **HP5. No silent substitute.** If the newest backup needs a newer Engine, promotion stops and asks the user to
  update. If no computer has a copy, promotion stops. It never picks an older backup or an empty database by itself.
  The user can name an older backup explicitly.
- **HP6. A planned move loses nothing.** The user runs `ian host stop` on the old host, then `ian host promote` on the
  new one. `stop` makes a final backup and keeps offering it, and it refuses while a refresh or an analysis runs.
  `promote` still refuses while the old host is serving. No command stops a host from another computer.
- **HP7. A replaced old host holds still.** This applies when the role moved without it, for example after a failure.
  A host asks the paired computers for their counter before it shares its Engine, and again every 10 minutes. A
  connected computer also sends its counter with each request. If the counter is higher than its own, the old host
  stops serving other computers, pauses its schedules and shows in `ian host status` which computer replaced it. It
  changes no data and makes no backup until the user tells it to. Its own apps stay on its own, now older, data until
  the user runs `ian host use NAME` or `ian host use --this-computer`. Either command backs up its data first. The
  Engine never merges that data. Opening it in a separate workspace (PI11) is not built. Two known limits: after a
  network split both computers can serve until they see each other, and until HOST.7 the apps on the old host do not
  show that its data is old.
- **HP8. Computers follow a deliberate move only.** After a planned move (HP6), the other computers, the old host
  included, follow by themselves. Each one follows only after the new host confirms that it restored the final backup
  that `ian host stop` made. A computer that is switched off follows when it next starts. After a failure nothing
  follows: the user runs `ian host use NAME` on each computer. A computer that was connected needs no new number, and
  `ian host status` names the computer that took over.
- **HP9. The first host starts with its current data only.** A backup file or an empty database come from
  `ian db restore` or `ian db erase` before `promote`, so there are no extra options. The Engine backs up the data
  before it starts serving (PI44).
- **HP10. Only one host.** `promote` refuses if a paired computer that answers is already a host. An unconnected
  computer has no credential, so the host gets one new call with no token. It answers only that the computer is a
  host, and its counter.
- **HP11. Leaving.** `ian host leave` on a connected computer deletes its credential and backup key, stops offering
  copies and returns to its own data. It keeps the copied backups. On the host, `ian host stop` already covers
  leaving.
- **HP12. Two units, commands only.** HOST.5a has HP1 to HP6 and HP8 to HP10. HOST.5b has HP7 and HP11. One check on
  two computers follows both units. No release offers HP3 until HP7 is also in it. No new dependency is needed.
