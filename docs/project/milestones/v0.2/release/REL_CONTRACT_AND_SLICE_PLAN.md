# REL — Release 1.0.0: Contract and Slice Plan

Prepares and makes the engine's first release that is not a pre-release, `1.0.0`, through release candidates
`1.0.0rc1` and onward.

Placement among other work packages: [milestone plan](../IMPLEMENTATION_PLAN.md#sequence-and-status).

## 1. At a glance

- **What this work package does:** commits the OpenAPI baseline, automates the release checks of N5 that can run in
  the release workflow, writes the stability promise of N2 to N4 into the user documents, and makes the release
  candidates and `1.0.0`.
- **What it does not do:** add an endpoint, a document field or a strategy. After `1.0.0rc1` only fixes go in; a change
  to `/v1` needs the project owner's approval and a new release candidate (N20). The desktop application's acceptance
  and the suite installer's release are in their own repositories' plans.
- **Rules it follows:** N1 to N5 and N20 of [Appendix A of the milestone plan](../IMPLEMENTATION_PLAN.md#appendix-a-path-to-release-100-decisions),
  amended by EI15 and EI17 ([Appendix D](../IMPLEMENTATION_PLAN.md#appendix-d-suite-installer-decisions)). The project
  owner pushes every tag.
- **Where the choices are:** the choices made while building REL.1 are in [Appendix A](#appendix-a-rel1-build-choices).

## 2. Sequence and status

| Slice | Scope | Status | Completed |
| :--- | :--- | :--- | :--- |
| REL.1 | [Release-candidate readiness](#rel1--release-candidate-readiness) | Complete | 2026-12-22 |
| REL.2 | [Sample workspaces after an engine update](#rel2--sample-workspaces-after-an-engine-update) | Complete | 2026-12-22 |
| REL.7 | [The clean clone check](#rel7--the-clean-clone-check) | Complete | 2026-12-22 |
| REL.3 | [The stability promise in the user documents](#rel3--the-stability-promise-in-the-user-documents) | Complete | 2026-12-22 |
| REL.4 | [Release candidate 1](#rel4--release-candidate-1) | Complete | 2026-12-23 |
| REL.5 | [Fix rounds and later release candidates](#rel5--fix-rounds-and-later-release-candidates) | Complete | 2026-12-28 |
| REL.6 | [Release 1.0.0](#rel6--release-100) | Complete | 2026-12-28 |

## 3. The slices

### REL.1 — Release-candidate readiness

- **Problem:** N4 needs an OpenAPI baseline before the freeze, and two release checks of N5 were not automated: check 5
  (a database written by the last pre-release upgrades, and its saved runs open) and the Provider Health part of
  check 8.
- **Decision:** commit `schemas/openapi.baseline.json`, a copy of `schemas/openapi.json` at engine `0.2.0a17`; from
  then on `scripts/check_api_additive.py` can fail. Add the upgrade check and the Provider Health gate to the release
  workflow. Draft the notes of `1.0.0rc1`. Set row 19B Complete, because the documentation website is live.
- **Scope:** `schemas/openapi.baseline.json`, `scripts/release_upgrade_check.py`, the `provider-health-gate` command
  of `scripts/release_assets.py`, `.github/workflows/release.yaml`, their tests, `docs/releases/1.0.0rc1.md`, this
  plan and the milestone plan.
- **Branch:** `feat/rel-1-rc-readiness`, merged as pull request #469.
- **Detail:** [Section 4](#4-the-release-checks) and [Appendix A](#appendix-a-rel1-build-choices).

### REL.2 — Sample workspaces after an engine update

- **Problem:** REL.1's upgrade check found that a sample workspace made by an older engine stops with
  `database_upgrade_required` after an update, and `ian db upgrade` upgrades only the user's database.
- **Decision:** the engine brings a sample workspace's copy to the current revision when it opens the copy and finds
  it older. It makes no backup first, because the copy is disposable. If the upgrade fails, the workspace reports a
  failure that says to delete it and create it again. The upgrade check also creates a sample workspace with the
  previous release, and checks that its saved runs open after the update (RL1, approved by the project owner on
  2026-12-22).
- **Scope:** opening a sample workspace's copy, the failure message, the upgrade check, their tests and the user
  documents. It is a fix with no change to `/v1`.
- **Branch:** `feat/rel-2-sample-upgrade`, merged as pull request #470.
- **Detail:** [Appendix B](#appendix-b-rel2-build-choices).

### REL.3 — The stability promise in the user documents

- **Problem:** the user documents state the additive rule for `/v1`, but not the whole promise of N2 or what N3 leaves
  out.
- **Decision:** the API guide and the command-line guide state, from `v1.0.0`, what stays stable (N2), what may change
  in any release (N3, with `ian evaluate`, FZ6), and the change rules (N4).
- **Scope:** the section "What stays stable from `v1.0.0`" in `docs/user/API.md`, and a paragraph in the section "What
  may change between versions" of `docs/user/USAGE.md` that links to it. No glossary entry is needed.
- **Branch:** `docs/rel-3-stability-promise`, merged as pull request #475.
- **Detail:** [Appendix A of the milestone plan](../IMPLEMENTATION_PLAN.md#appendix-a-path-to-release-100-decisions), N2 to N4.

### REL.7 — The clean clone check

- **Problem:** release check 4 needs a clean clone to complete the command-line workflow with real requests to Yahoo
  and SEC EDGAR. A cloud session cannot reach them, and CI never makes live requests.
- **Decision:** a workflow, "Clean clone check", that runs only when started by hand on GitHub's Ubuntu runner. It
  clones the commit, follows the installation guide's commands, and runs one direct analysis, one watchlist with two
  tickers, a refresh, `runs list`, and `runs show` in the concise and the detailed view. It uses the SEC identity secret
  that Provider Health uses and makes about 30 provider requests. The release thread starts it once for each release
  candidate and once for `1.0.0`, and links the run in the release pull request (RL2, approved by the project owner on
  2026-12-22).
- **Scope:** the workflow, the script it runs and the script's offline tests.
- **Branch:** `feat/rel-7-clean-clone-check`, merged as pull request #471.
- **Detail:** [Appendix C](#appendix-c-rel7-build-choices).

### REL.4 — Release candidate 1

- **Problem:** the desktop application, the MCP adapter and the suite installer need a frozen engine to test against.
- **Decision:** the release change sets the version to `1.0.0rc1` and completes its notes. After the project owner
  pushes the tag `v1.0.0rc1`, only fixes go in (N20).
- **Scope:** `pyproject.toml`, `mcp_adapter/pyproject.toml`, the two version lines in `uv.lock`, the version in
  `schemas/openapi.json` and `mcp_adapter/investment_analysis_mcp/operations.json`, `docs/releases/1.0.0rc1.md`, and
  `tests/scripts/test_build_sample.py`, whose check of the sample's engine version expected a `0.2.0a` version.
- **Branch:** `feat/rel-4-rc1-version`.
- **Detail:** [Section 4](#4-the-release-checks).

### REL.5 — Fix rounds and later release candidates

- **Problem:** the release-candidate round can find defects in the engine.
- **Decision:** each fix is its own pull request. A set of fixes ends with the next release candidate, with its own
  notes. A change to `/v1` needs the project owner's approval; when an approved change is not additive, the same change
  updates the baseline.
- **Scope:** fixes only.
- **Fixes in the round after `1.0.0rc1`:** issue #473, decisions D1 to D13 approved by the project owner on 2026-12-23:
  for an as-of date, a price row dated on or after the UTC day on which the data source gave the history is not read
  as a close, in market capitalization and Momentum as in the price lookup. No `/v1` change and no stored shape change.
  The next release candidate's notes say that an analysis dated today now uses the last finished session, and that
  runs saved before keep their values.
  Issue #478, decisions M1 to M4 approved by the project owner on 2026-12-23: a price row dated D counts for a
  timestamp `as_of` only when the boundary is at or after the end of UTC day D, in Momentum and market capitalization.
  No `/v1` change and no stored shape change. The next release candidate's notes say that a run with a timestamp
  `as_of` inside a trading day now uses the previous close, and that runs saved before keep their values.
- **Release candidate 2:** `1.0.0rc2` carries both fixes. Its notes are `docs/releases/1.0.0rc2.md`. The change that
  prepares it sets the version, as REL.4 did, and the project owner pushes the tag.
- **Release candidate 3:** `1.0.0rc3` carries the prepared sample. The sample's free cash flow growth run was stored under
  result schema 10, which the engine no longer reads, and the test did not decode it. The test now reads the overview and
  the text of every sample run. Its notes are `docs/releases/1.0.0rc3.md`.
- **Branch:** one for each fix.
- **Detail:** ⚠ no slice plan yet.

### REL.6 — Release 1.0.0

- **Problem:** the milestone ends with release `1.0.0`.
- **Decision:** the release change sets the version to `1.0.0`, writes its notes and copies `schemas/openapi.json` to
  the baseline again, so that from then on the check compares with `1.0.0` itself. The project owner pushes the tag
  `v1.0.0` only when every check of [section 4](#4-the-release-checks) holds on the same commit.
- **Scope:** the release files as in REL.4, the baseline, and the milestone's closing changes.
- **Check 6 at the release:** the desktop's `1.0.0-rc.2` ran on Engine `1.0.0rc3`. It passed the manual check on Windows
  and the automatic checks on Windows, Linux and macOS
  ([the acceptance record](https://github.com/PeterPontbriand/investment-analysis-desktop/issues/150)). The manual round on
  a Mac was still open. The project owner decided on 2026-12-28 to release Engine `1.0.0` before it. A defect that the Mac
  round finds in the engine is fixed in a `1.0.x` release. The desktop's `1.0.0` waits for the Mac round.
- **Branch:** `feat/rel-6-release-1-0-0`.
- **Detail:** [Section 4](#4-the-release-checks).

## 4. The release checks

The release checks of N5, with EI15, and where each one runs. "Release workflow" means `.github/workflows/release.yaml`,
which runs for every tag and can be started by hand without publishing.

| Check | What must hold | Where it runs |
| :--- | :--- | :--- |
| 1 | CI green on `main` on Windows, macOS and Linux with Python 3.12, 3.13 and 3.14 | CI on every push to `main`; a failure opens the `main-red` issue. The release pull request links the green run of the tagged commit. |
| 2 | The canonical Golden Suite passes | Inside pytest, in CI on every pull request. |
| 3 | The clean install check passes, and `install_engine.py` installs, updates and uninstalls (EI15) | Release workflow, on Windows, macOS and Linux. |
| 4 | A clean clone that follows the installation guide completes the command-line workflow | The hand-started workflow "Clean clone check" (REL.7), once for each release candidate and for `1.0.0`. |
| 5 | A database written by the last pre-release upgrades, and its saved runs open in detail | Release workflow, on Windows, macOS and Linux (REL.1). |
| 6 | The desktop's release candidate passes its clean-machine acceptance against the same engine | The Desktop repository's plan (GUI.5e). |
| 7 | The MCP adapter's tests pass against the same release candidate | CI on every pull request; the release workflow's install check also connects the installed adapter to the engine. |
| 8 | The sample is less than 180 days old, and the latest Provider Health run is green | Release workflow. The sample age stops every release. A red Provider Health run stops a release that is not a pre-release, and is a warning for a pre-release (REL.1). |

## 5. Scope limits

- No new endpoint, document field, option or strategy. A gap found in the release-candidate round is a fix or waits
  for `1.1.0`.
- No new dependency.
- No change to the release files or to the install script's interface, which the suite installer reads.
- The project owner pushes every tag and merges every pull request.

## 6. Acceptance criteria

- The baseline is committed, and `scripts/check_api_additive.py` compares with it in CI and in both quality-gate
  wrappers.
- The release workflow runs the upgrade check and the Provider Health gate, and a manual run of it passes on all three
  operating systems.
- Every check of section 4 holds on the commit tagged `v1.0.0`.
- Each release candidate and `1.0.0` has notes with the four required headings.

## 7. Background

The path to `1.0.0` was approved on 2026-12-12 as N1 to N24. The suite installer decisions of 2026-12-13 added EI15 to
N5 and placed the freeze after the API review (EI17). The API review (row 19) built the additive-change check and left
the baseline to this work package (FZ14). Rows 19A and 19B added the price lookup and the user documentation before
the freeze.

## Appendix A. REL.1 build choices

These choices settle details that N1 to N24 leave open. They were made while REL.1 was built.

- **The baseline before the release candidate.** The baseline is committed with REL.1, not with the version change of
  REL.4, so that a change that is not additive fails CI from the freeze onward. It is the description of `0.2.0a17`.
- **What the upgrade check starts from.** The latest published release whose tag starts with `v`, other than the tag
  being released. A manual run starts from the latest published release. The check verifies that release's files
  against its own `SHA256SUMS`, and installs it with its own install script.
- **Where the saved runs come from.** The check copies the sample that the previous release ships over the user's
  database, and the previous engine brings it to its own revision. The database then holds saved runs and a watchlist
  written by the previous release, and no provider request is needed.
- **What "its saved runs open" means.** Every saved run and watchlist keeps its ID, the upgrade makes a backup when the
  revision changes, and every run that the previous engine opens with `ian runs show` opens after the update. Before
  `1.0.0` an older run shape is refused by version (`AGENTS.md` §4), so a run that the previous engine already refused
  may stay refused. From `1.0.0` the run record rules mean that no run is refused.
- **Provider Health for a pre-release.** N5 lists the checks for `v1.0.0`. A red Provider Health run therefore stops a
  release that is not a pre-release, and prints a warning for a pre-release, so a provider's outage does not hold up a
  release candidate.
- **The release notes of `1.0.0rc1`.** They are drafted in REL.1, so that REL.4 changes only the version and the last
  sections.

## Appendix B. REL.2 build choices

These choices settle details that RL1 leaves open. They were made while REL.2 was built.

- **Where the copy is brought up to date.** When a command or a request chooses a sample workspace
  (`resolve_workspace`), the engine checks the copy's readiness and upgrades it when it is older. A copy that is
  current costs one readiness check, which each process remembers. The upgrade takes the same lock as `ian db
  upgrade`, so two processes do not upgrade one copy at once.
- **What a failure says.** A copy that cannot be read, does not match the engine's schema, or fails its upgrade stops
  with `sample_unavailable` and the message "This sample workspace's copy cannot be opened or brought up to date.
  Delete the workspace and create it again."
- **The upgrade check.** The previous release also creates the sample workspace `upgrade-check`. After the update the
  check compares its runs, watchlists and the runs that open, as for the user's database.

## Appendix C. REL.7 build choices

These choices settle details that RL2 leaves open. They were made while REL.7 was built.

- **What the workflow follows.** It clones the repository with `git clone` and checks out the given tag or branch,
  then runs the installation guide's `uv sync` and `uv run python -m scripts.install_command`, and uses the `ian`
  command that the second one installs. It does not use `actions/checkout`, so the clone is the one the guide makes.
- **What the script runs.** `scripts/clean_clone_check.py` runs `ian --help`, `ian about --json`, one direct analysis
  with `--save-run` (Graham Number for KO), a watchlist with KO and MSFT for Graham Number and Piotroski, `ian refresh`,
  `ian runs list`, and `ian runs show` in the concise view and with `--details` for every saved run.
- **What counts as a failure.** A command that exits with a code other than 0, a refresh result with the outcome
  `failed` or an error, no completed refresh result, or fewer saved runs than the steps save. An `unavailable` or
  `not_applicable` result is an analysis outcome and passes.
- **Where it runs.** On GitHub's Ubuntu runner, with the SEC identity secret that Provider Health uses, and with new
  settings, data and log folders. It runs only when started by hand.
