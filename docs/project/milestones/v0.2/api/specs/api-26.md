# Spec API.26: engine release production

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), sequence row `API.26`, section "API.26" in §3 and
  decision record [A.25](../API_CONTRACT_AND_SLICE_PLAN.md#a25-engine-releases-for-the-desktop-2026-11-28) (R1 to R9);
  step 1 adds record A.29 for the decisions ER1 to ER10 below.
- **Branch:** `ci/engine-release`, from `main` at `1824092` (`feat(api): serve current company details of a ticker
  (API.27) (#332)`), or the newest `origin/main` when that has moved; the implementer reports which.
- **Decisions approved:** 2026-11-30, by the project owner (ER1 to ER10, all as recommended). The full list is in the
  checkout at `.tmp/engine-release-decision-list.md` (untracked); step 1 copies it into record A.29.
- **Lane:** normal.
- **Size:** over 15 KB because the script's four commands and the workflow's three jobs are specified step by step; the decisions themselves are referenced.

## Goal

A pushed tag `v<version>` produces a GitHub pre-release holding a wheel, a hashed dependency list and checksums that
were installed and started on clean Windows, macOS and Linux runners first, so that the desktop's GUI.5c can pin
`0.2.0a1` and download it. After this unit merges, the project owner pushes `v0.2.0a1` (a separate step, not this
unit's; the implementer never pushes a tag).

## Decisions

ER1 to ER10 are recorded in A.29 by step 1 with their wording unchanged; they sit under A.25's R1 to R5 and R8. In
short, and all inside the approved text:

- **ER1:** the pre-release is cut before API.20, API.21 and API.25; its notes say what is not in it (A.25 R9's order
  stays, with a dated note).
- **ER2:** version `0.2.0a1`, tag `v0.2.0a1`; the workflow refuses a tag that is not `v` plus the normalised
  `pyproject.toml` version, or a tagged commit that is not on `main`.
- **ER3:** triggers: a pushed tag `v*` and `workflow_dispatch`. A dispatch run builds and checks, never publishes.
  Only the publish job holds `contents: write`.
- **ER4:** assets `investment_analysis_engine-<version>-py3-none-any.whl`, `requirements.txt`, `SHA256SUMS`.
- **ER5:** install checks on `windows-latest`, `macos-latest` and `ubuntu-latest`, Python 3.12.
- **ER6:** release notes are `docs/releases/<version>.md`, reviewed in the pull request.
- **ER7:** main's CI is checked before the pull request opens; the tag waits for green main.
- **ER9:** `docs/user/INSTALLATION.md` gains a section on installing a release without Git.
- **ER10:** no new dependency, no third-party release action: the release is made with `gh release create`.

## Out of scope

- Pushing a tag or creating a release; that is the project owner's, after merge.
- API.20, API.21, API.25 and the remove-all-data operation (#316).
- PyPI, signing, a macOS or Windows installer, auto-update, a changelog generator.
- Any change to the API, a stored document or the desktop. The one generated-file change is the version line (step 2).
- Touching `.github/workflows/ci.yaml`, `provider-health.yaml` or the launcher package (`launcher/`, whose own
  `0.1.0` is unrelated).

## Allowed files

- `docs/project/milestones/v0.2/api/specs/api-26.md` (this spec; changed only by the spec author's corrections)
- `docs/project/milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md` (row API.26 and its section's `Detail` line; new
  record A.29; a dated note under A.25 for ER1)
- `docs/project/milestones/v0.2/IMPLEMENTATION_PLAN.md` (only the `CAN` bullet's engine-order sentence, to add that
  API.26's first pre-release is cut before API.25)
- `pyproject.toml` (the project `version` line only)
- `uv.lock` (the engine's own `version` line only; regenerated with `uv lock`)
- `schemas/openapi.json` (the `info.version` line only; regenerated with `scripts.generate_openapi`)
- `.github/workflows/release.yaml` (new)
- `scripts/release_assets.py` (new; the logic of steps 3 and 4)
- `tests/scripts/test_release_assets.py` (new)
- `docs/releases/0.2.0a1.md` (new)
- `docs/user/INSTALLATION.md` (a new section only)
- `docs/project/ARCHITECTURE.md` (only the dependency-free scripts table or list, if `scripts/` files are listed
  there; `scripts/check_package_dependencies.py` and the link checks say whether it must change)

- `scripts/check_installed_package.py` (the installed-package check installs the wheel at the locked dependency versions, so
  that main's CI passes again; issue #333)
- `tests/scripts/test_check_installed_package.py` (only if the fix needs it)

A change to any other file is an escalation.

## Steps

1. **Branch, spec, record.** In `E:\Source\investment-analysis-engine`, check the worktree is clean apart from this spec
   and `.tmp/`; if not, stop and report. `git fetch origin`, `git switch -c ci/engine-release origin/main`; if the
   branch exists, stop and report. Commit this spec alone as `docs(spec): engine release production spec`. Then
   copy `.tmp/engine-release-decision-list.md`'s ER1 to ER10 into record **A.29 "First engine pre-release
   (2026-11-30)"** (next free number; check the last record first), wording unchanged; add the dated note under A.25
   (`2026-11-30: ER1 cuts the first pre-release before API.25; R9's order is otherwise unchanged`); set API.26's
   sequence row to `In progress`; point its `Detail` line at this spec. Check: the documentation-only checks of
   `AGENTS.md`.

2. **Version.** Set `version = "0.2.0a1"` in `pyproject.toml`; run `uv lock` (only the engine's `version` line in
   `uv.lock` may change; if anything else changes, stop and report); run `uv sync --frozen`, then
   `uv run python -m scripts.generate_openapi` so `info.version` reads `0.2.0a1 (v1)`. `git grep -n '"0\.1\.0'` must
   show no test or code that now fails; if a test pins the engine's own version, escalate. Check: the slice check.

3. **The assets script.** Create `scripts/release_assets.py`, run as `python -m scripts.release_assets <command>`,
   standard library only, with these commands, each exiting non-zero with one plain line on failure:
   - `verify-tag --tag <tag> --version-file pyproject.toml`: the tag equals `v` plus the version, compared after PEP 440
     normalisation (`packaging` is not a dependency: normalise `a`, `b`, `rc` and dots by hand for this repository's
     versions, and refuse an unrecognised form); prints the normalised version. Separately, in the workflow, the
     tagged commit must be an ancestor of `origin/main` (`git merge-base --is-ancestor`).
   - `checksums --dir <dir> --out SHA256SUMS`: SHA-256 of the wheel and `requirements.txt` in `<dir>`, in the
     `sha256sum` text format (`<hex>  <file>`), LF line endings.
   - `check-notes --version <v>`: `docs/releases/<v>.md` exists and has the four headings of ER6, exactly:
     `## API versions`, `## Stored document versions changed`, `## Older saved runs`, `## Not in this release`.
   - `install-check --dir <dir>` (the install check of ER5): builds a new venv under a temporary folder with
     `uv venv --python 3.12`; `uv pip install --require-hashes -r requirements.txt`; `uv pip install --no-deps` of
     the wheel; with `PYTHONPATH` and every `IAN_*` variable removed and `IAN_CONFIG_DIR`, `IAN_DATA_DIR`,
     `IAN_LOG_DIR` under the temporary folder, runs the venv's `ian about --json` (the version must equal the
     version being released and the installation folder, commit and `uncommitted_changes` must be null), then starts
     the venv's `ian serve`, reads the one JSON line it prints (a port and a bearer token, see
     `docs/user/API.md`) within 60 seconds, requests `GET /v1/info` with that token and checks the engine version, and
     stops the server by closing its standard input (it exits 0); a server that does not exit within 20 seconds is
     killed and the check fails. Windows, macOS and Linux paths and executable names are handled; no shell strings.

   Unit tests in `tests/scripts/test_release_assets.py` cover `verify-tag` (match, mismatch, `rc`, malformed),
   `checksums` (known bytes, ordering, LF endings), and `check-notes` (present, missing, missing heading). The install
   check is not unit-tested here (it needs the network and a built wheel); its test is the workflow's dry run. Check:
   the slice check, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy` as `AGENTS.md` requires.

4. **The workflow.** Create `.github/workflows/release.yaml`, named `Release`, with `on: push: tags: ['v*']` and
   `workflow_dispatch`. Top-level `permissions: contents: read`. Actions pinned the way `ci.yaml` pins them
   (`actions/checkout`, `actions/setup-python`, `astral-sh/setup-uv` at the versions `ci.yaml` uses). Jobs:
   1. `build` (ubuntu-latest): checkout with full history; `verify-tag` (on a tag run; on a dispatch run use the
      version in `pyproject.toml` and skip the ancestor check); the main-ancestor check; `check-notes`; `uv build
      --wheel`; `uv export --frozen --no-dev --no-emit-project --format requirements-txt -o requirements.txt` (the file
      must contain `--hash=sha256:`; fail otherwise); `checksums`; upload the three files as one artifact named
      `release-assets` (retention 14 days).
   2. `verify` (matrix `windows-latest`, `macos-latest`, `ubuntu-latest`, `fail-fast: false`): download the artifact
      and run `install-check`. These jobs install the assets built once; nothing is rebuilt.
   3. `publish` (ubuntu-latest, `needs: [build, verify]`, `if: github.ref_type == 'tag'`, `permissions: contents:
      write`): download the artifact, re-run `sha256sum -c SHA256SUMS`, then
      `gh release create "$TAG"` with a `--prerelease` flag when the version contains `a`, `b` or `rc` (decided by the
      script, not by shell pattern matching), `--title "$TAG"`,
      `--notes-file docs/releases/<version>.md`, and the three files. `GH_TOKEN` is `${{ github.token }}`. The tag
      name reaches shell steps only through an `env:` variable, never interpolated into a script line.
   Check: the dry run of step 6; no YAML library is added.

5. **Release notes and installation guide.**
   - Write `docs/releases/0.2.0a1.md` under the four headings of step 3. `## API versions`: the `/v1` version(s) from
     `schemas/openapi.json`. `## Stored document versions changed`: compare each stored document `schema_version`
     (and each table's) between tag `v0.1.0` and `HEAD` with `git diff v0.1.0 HEAD`, and list every one that
     changed, with the file it lives in. `## Older saved runs`: whether runs saved by `v0.1.0` still open in detail,
     decided from that comparison (A.25 R5): if every changed run-document version has a decoder or migration, say
     they open; otherwise say which do not and that the engine refuses them with the existing E9-style failure.
     **Before committing the notes, report the comparison and the sentence you propose to the spec author and wait
     for the answer**; do not guess. `## Not in this release`: the sample workspace (API.20), the SEC identity through
     the API (API.21), and database care through the API (API.25), each with its plan link.
   - In `docs/user/INSTALLATION.md` add a section "Install a release without Git" after the Git-based installation
     (before "Updating an existing installation"): where releases are
     (`https://github.com/PeterPontbriand/investment-analysis-engine/releases`), the three assets, how to check
     `SHA256SUMS`, and the `uv venv`, `uv pip install --require-hashes -r requirements.txt` and `uv pip install
     --no-deps <wheel>` commands, in investor-plain words with a link to the glossary for any new term. It states that
     the Git-checkout route remains the developer route and that the first pre-releases are for the desktop
     application. Check: the documentation-only checks of `AGENTS.md` (`check_doc_links.py`, `check_help_content.py`,
     `check_sequence_tables.py`, `check_package_dependencies.py`, both Ruff checks).

6. **Dry run.** Push the branch (`git push -u origin ci/engine-release`), then
   `gh workflow run Release --ref ci/engine-release` and watch it (`gh run watch`). The `build` and all three
   `verify` jobs must pass, and `publish` must be skipped. Report the run URL and, for any failing job, its failing
   lines. If a job fails for a reason inside the allowed files, fix it and re-run; otherwise escalate. If the machine's
   permission check refuses `gh workflow run`, report that and wait for the project owner.

7. **Check, commit, push, report.** Run the slice check. Check main's latest CI (`gh run list --branch main
   --limit 3`) and issue #333, and report their state (ER7); do not fix main here. Commit the changes as logical
   commits, the last one titled `ci(release): produce engine releases from a version tag (API.26)`. Push again. Report (see Report) and wait for the spec author's review. After a clean
   review, and when the project owner has typed the go-ahead for the pull request in the thread, open it with
   `gh pr create --base main --head ci/engine-release --title "..." --body-file <file>` and the PR text below. If the
   permission check refuses it, report that and wait. Then watch CI and send the spec author the failing lines of any
   failed job.

## Norms and safeguards

- The escalation table in `AGENTS.md` §11 is authoritative. No new dependency, no third-party release action, no
  change to a stored document, the API or `ci.yaml` is an escalation, not something to fix by hand.
- Never create or push a tag, never run `gh release create` yourself, and never use the dry run to publish. The
  `publish` job is skipped on a dispatch run; check that in the run.
- Untrusted values (the tag name, the branch name) go into shell steps only through `env:`.
- Windows: the `verify` job on `windows-latest` uses `bash` for nothing that needs a Unix path; the script handles
  executable suffixes (`.exe`) and path separators itself.
- No AI or tool attribution in commits, the branch, the notes, the workflow or the pull request.
- Test evidence for any intermittent failure follows issue #116's rule (a failing-then-passing test gets an issue the
  same day naming the run).

## Acceptance checks

1. The spec is the branch's first commit, alone.
2. The slice check and the documentation-only checks pass; `uv run pytest tests/scripts/test_release_assets.py`
   passes.
3. `git --no-pager diff --stat origin/main...HEAD` lists only allowed files, and `git diff origin/main -- uv.lock
   pyproject.toml schemas/openapi.json` changes only the version lines.
4. `uv run python -m scripts.release_assets verify-tag --tag v0.2.0a1 --version-file pyproject.toml` prints `0.2.0a1`;
   with `--tag v0.2.0` it exits non-zero.
5. `uv run python -m scripts.release_assets check-notes --version 0.2.0a1` exits 0.
6. The dry run's `build` and three `verify` jobs are green and `publish` is skipped; the run URL is reported.
7. `uv export --frozen --no-dev --no-emit-project --format requirements-txt` output contains `--hash=sha256:` on
   every requirement line.
8. API plan: row API.26 reads `In progress`; Appendix A ends with A.29 (ER1 to ER10) after A.28.

## Report

The branch and its base commit, every commit hash, the diff stat, the slice check and documentation check results, the
dry run's URL and each job's result, the release-notes comparison for step 5 (sent before the notes are committed),
main's CI state and #333's state (ER7), each acceptance check's result, any escalation with the `AGENTS.md` §11 row
that triggered it, and a "Pilot measures" line with the counts the spec workflow asks for.

## Handoff

Next: after this pull request merges and main's CI is green (the #333 fix is in this pull request), the project owner pushes tag v0.2.0a1; the workflow then publishes a pre-release with the wheel investment_analysis_engine-0.2.0a1-py3-none-any.whl, requirements.txt (hashed, from uv.lock) and SHA256SUMS. The desktop's GUI.5c pins those two files by the checksums in SHA256SUMS and installs them with uv venv, uv pip install --require-hashes -r requirements.txt and uv pip install --no-deps <wheel>, the route the installation guide describes. A later pre-release needs: the version bumped in pyproject.toml, uv.lock (version line) and schemas/openapi.json, a new docs/releases/<version>.md with the four headings, the pull request merged, then the tag. This unit filed no issues. Engine units still planned before v0.2.0: API.20, API.21, API.25. Note: uv 0.13.10 rewrites uv.lock's revision from 3 to 5, so version bumps edit the one line by hand.

## PR text

**Title**

`ci(release): produce engine releases from a version tag (API.26)`

**Description**

```markdown
## Summary

Adds the release workflow the desktop application needs to install an exact engine version without Git (record A.25 R1 to R5 and R8, decisions ER1 to ER10 in A.29):

- A pushed tag `v<version>` builds the wheel and a hashed dependency list (`requirements.txt`), writes `SHA256SUMS`, installs the assets on clean Windows, macOS and Linux runners (`ian about --json`, `ian serve` answering `/v1/info`), then publishes them as a GitHub pre-release with the notes in `docs/releases/<version>.md`.
- The tag must equal the version in `pyproject.toml` and be on `main`. A manual run builds and checks but never publishes.
- The engine version becomes `0.2.0a1`, the first pre-release the desktop pins. Its release notes say which stored document versions changed, whether runs saved by `v0.1.0` still open, and that the sample workspace, the SEC identity and database care through the API are not in it yet.
- `docs/user/INSTALLATION.md` explains installing a release without Git.

The installed-package check now installs the wheel at the locked dependency versions, which main's CI needed (an unpinned lxml build failed on Ubuntu and Windows). uv.lock changes only the engine's version line; its revision stays 3.

No tag is pushed by this change; the project owner pushes `v0.2.0a1` after it merges.

Closes #333

## Checks

- Slice check and documentation checks pass.
- Manual run of the workflow on this branch: build and the three install checks pass, publish is skipped (run link in the pull request conversation).
```

## Change log

2026-11-30: uv.lock's version line is edited by hand because the installed uv rewrites the lock's revision (3 to 5); revision stays 3 (spec author).
2026-11-30: release_assets.py also has project-version and is-prerelease, which the workflow uses so that the script, not the shell, reads the version and decides the pre-release flag (spec author).
2026-11-30: GitHub dispatches only workflows on the default branch, so the dry run uses a temporary push trigger, removed before the pull request opens (spec author).
2026-11-30: scripts/check_installed_package.py and its test file are added to the allowed files, to fix issue #333 (the installed-package check installs the wheel with unpinned dependencies) within this unit (spec author).
2026-11-30: the handoff is filled, and the PR text gains the #333 fix and "Closes #333" (spec author).
