# Spec API.27: company details of a ticker

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), sequence row `API.27`, section "API.27" in §3 and
  decision record A.28, all written by step 1 of this spec (the last existing record is checked first and the next free
  number used; A.27 exists, so A.28 is expected).
- **Branch:** `feat/api-company-about`, from `main` at `8c51d02` (`docs: reconcile developer setup guide for #321
  (#330)`), or the newest `origin/main` when that has moved; the implementer reports which.
- **Decisions approved:** 2026-11-29, by the project owner (AB1 to AB18; AB12 and AB14 amended). The full list is in the
  checkout at `.tmp/company-about-decision-list.md` (untracked); step 1 copies its decisions into record A.28.
- **Lane:** normal.
- **Tracking issue:** [#331](https://github.com/PeterPontbriand/investment-analysis-engine/issues/331).
- **Size:** over 15 KB with the allowed-file inventory, because the unit adds a stored table, two endpoints, a command
  and their documents in one pull request; the decisions themselves are referenced, not restated.

## Goal

`GET /v1/company-about/{ticker}`, `POST /v1/company-about/{ticker}/lookup` and `ian instrument about <ticker>` serve
the current description, website, country, employees, chief executive and industry of a company, read from Yahoo's
metadata, stored per ticker and labelled as not evidence, so that the desktop's next unit (GUI.4d) can show them.

## Decisions

AB1 to AB11, AB14 and AB15 to AB18 are this unit's; AB12 and AB13 are the desktop's and are only recorded. Points where
this spec makes the list concrete, all inside the approved text:

- **Stored format (AB6).** Table `company_about`: `ticker` TEXT primary key (upper-cased, non-blank),
  `refreshed_at` TEXT (the same 27-character UTC check as `instrument_profiles.refreshed_at`), `provider_id` TEXT
  (non-blank), `schema_version` INTEGER (>= 1, currently 1), `details_json` TEXT (a JSON object of the six fields,
  `json_valid` and `json_type = 'object'` checks). One row per ticker; a lookup replaces it whole. Migration
  `0007_company_about` creates it; its downgrade drops it. A row under another `schema_version` counts as absent, as
  profiles do.
- **Stored JSON (AB8).** `{"description": str|null, "website": str|null, "country": str|null, "employees": int|null,
  "chief_executive": {"name": str, "title": str|null}|null, "industry": str|null}`, all six keys always present.
- **Yahoo keys (AB3, AB8).** `longBusinessSummary`, `website`, `country`, `fullTimeEmployees`, `companyOfficers` (a list
  of mappings with `name` and `title`) and `industry`, read from the metadata the client already fetches
  (`_fetch_metadata_snapshot`). If `industry` holds a machine key (lower-case with hyphens) instead of text, escalate.
- **Failures (AB7).** A lookup that finds none of the six fields raises `DataFetchError` of kind `no_data` for provider
  `yfinance`, message in the style of `_LOOKUP_MESSAGES` for a lookup of company details; nothing is stored. Metadata
  that is not a mapping is `unexpected_response`. A provider failure is raised as the client classifies it and leaves
  any stored record untouched. A stale stored record is never returned in place of a failure.

## Out of scope

- SEC EDGAR facts, a founded year, sector, other officers, address, history, any analysis, run, strategy or filter
  reading these details, a list endpoint, removal of one ticker's details.
- Any change to instrument-profile storage, its version, or the run envelope. No new setting: the freshness window is
  `instrument_profile_ttl_seconds`.
- The desktop's panel (GUI.4d, AB12, AB13) and its re-vendoring.
- The first engine pre-release (API.26) is not started here.

## Allowed files

Plans and records:

- `docs/project/milestones/v0.2/api/specs/api-27.md` (this spec).
- `docs/project/milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md`: the sequence table (new row `API.27`, and the
  `Issue 328` row to `Complete` with date 2026-11-28, which merged), the new section API.27 in §3 after API.26, a dated
  note under A.13's table that I9's industry exclusion is amended by AB4, and the new record A.28.
- `docs/project/MASTER_PLAN.md`: one sentence in §2.5's engine row or the paragraph after the table, saying the engine
  may serve current descriptive company details, labelled as not evidence, that no analysis reads.

Code (new files named exactly):

- New `investment_analysis_engine/data/company_about.py`: the domain types, `COMPANY_ABOUT_SCHEMA_VERSION`, and the
  cleaning of Yahoo metadata (AB8).
- `investment_analysis_engine/data/yfinance/client.py`: one new public method `read_company_about` only.
- `investment_analysis_engine/data/repositories/schema.py`: the new table only.
- New `investment_analysis_engine/data/repositories/migration_scripts/versions/0007_company_about.py`.
- New `investment_analysis_engine/data/repositories/company_about.py`: the repository.
- New `investment_analysis_engine/application/company_about.py`: `get_company_about`, `lookup_company_about`,
  `CompanyAboutNotFoundError`.
- `investment_analysis_engine/core/failure_codes.py`: `COMPANY_ABOUT_NOT_FOUND` and its term id only.
- `investment_analysis_engine/api/responses.py` (status 404), `api/routes.py`, `api/handlers.py`: the two routes and
  handlers only. `api/term_references.py` only if the new document needs an entry.
- New `investment_analysis_engine/reporting/documents/company_about.py`: `CompanyAboutDocument`, its builder and the
  text renderer.
- `investment_analysis_engine/cli_instrument.py`: the `about` command only.
- Generated, by script only: `investment_analysis_engine/help/help_bundle.en.json`, `schemas/company-about.schema.json`
  (new), the other `schemas/*.json` that list failure codes, `schemas/openapi.json`; and
  `investment_analysis_engine/workspace_documents/json_documents.py`: one import and one `DOCUMENTS` entry only;
  `scripts/generate_schemas.py` needs no change.

Tests (new unless named):

- `tests/data/test_company_about.py`, `tests/data/repositories/test_company_about_repository.py`,
  `tests/application/test_company_about.py`, `tests/api/test_company_about.py`, `tests/test_cli_company_about.py`.
- Existing tests that pin a changed total or list, and nothing else: the migration revision `0006_run_watchlist_columns`
  in `tests/test_cli_database.py`, `tests/data/repositories/test_migrations.py`,
  `tests/data/repositories/test_readiness.py`, `tests/data/repositories/test_schema.py` (the `company_about` entry only),
  the eight stored outputs `tests/expected_output/workspace_commands/db-*.txt` (regenerated by
  `uv run python -m tests._workspace_command_output`); `tests/_failure_code_table.py`, `tests/api/test_errors.py`,
  `tests/specimen/specimen-test.schema.json`, `tests/api/test_routes_and_description.py`; the command-tree and help
  tests that list `ian instrument` commands.
- `tests/live/test_provider_response_shape.py`: one new live check beside the existing yfinance one.

Documents:

- `docs/user/GLOSSARY.md`: entries "About the Company" (current, not evidence, from the named source), "Industry (as the
  data source describes it)" and the failure entry "Company Details Not Found" (term id `failure-company-about-not-found`);
  links from "Instrument Profile". Investor wording (AB14): no "engine" or "provider"; no source name written into a
  sentence that the entry could not keep true when a source is added.
- `docs/project/ARCHITECTURE.md`: the list of migration revisions only.
- `docs/user/API.md`, `docs/user/USAGE.md`: the two endpoints, the command, the 404 code. `docs/user/DATABASE.md`: only
  if it lists tables or the expected revision.

Any other file is an escalation.

## Steps

1. Copy this spec to `specs/api-27.md`. Add to the API plan: the sequence row `API.27` (`In progress`, placed per the
   sequence-table rules) and `Issue 328` set to `Complete 2026-11-28`; the API.27 section (problem, decision, scope,
   branch `feat/api-company-about`, detail: this spec); the note under A.13; record A.28, which holds AB1 to AB18 from
   `.tmp/company-about-decision-list.md` with their wording unchanged, headed "Approved by the project owner on
   2026-11-29" and noting that AB12 and AB13 are recorded in the desktop plan as its next free D numbers. Add the
   MASTER_PLAN sentence. Check: documentation checks (`python3 scripts/check_doc_links.py`,
   `python3 scripts/check_sequence_tables.py`).
2. Domain and cleaning (`data/company_about.py`), with its tests: whitespace normalised (newlines kept, runs of spaces
   collapsed, ends trimmed); `website` kept only when it is an `http` or `https` URL with a host; `employees` a positive
   whole number; chief executive the first officer with a non-blank name whose title contains "chief executive" or the word
   "CEO" (any case), unless the title also contains the word "vice president", "VP", "deputy" or "assistant" (any
   case), name and title as written, or none (clarification of AB8, 2026-11-29); `country`, `industry`, `description` as written once cleaned; a blank value is
   `None`; `is_empty` is true when all six are `None` (AB8). Tests cover each rule, an officer list with no chief
   executive, a Yahoo mapping lacking every key, the titles "Vice President, CEO Office" and "Deputy CEO", which are
   not a chief executive's, the titles "Chairman & CEO", "President and CEO", "Co-CEO" and "Chief Executive
   Officer", which are, and an officer with a blank name (no match). Slice check.
3. Yahoo read: `YFinanceClient.read_company_about(ticker)` returns the cleaned `CompanyAbout` and the snapshot's
   `resolved_at`, raising as the Failures paragraph says. Tests with an injected metadata mapping, including a provider
   failure of each kind. Slice check.
4. Storage: the table, migration `0007_company_about`, the repository (`get`, `put` replacing the row whole, ignoring a
   row under another schema version). Update the pinned revision in the tests listed. Tests: round trip, replacement,
   another schema version counts as absent, the migration up and down on a database from `0006`, and a fresh database.
   This is the migration the project owner approved in AB6; running it against a user's database is not part of the
   unit (§11). Slice check.
5. Application: `get_company_about` (never contacts a provider; `CompanyAboutNotFoundError` with reason code
   `company_about_not_found`), `lookup_company_about` (stored while younger than `instrument_profile_ttl_seconds`, or
   always when that is `None`; otherwise Yahoo, then replace the row; works with no SEC identity). Failure code, term id
   and status 404. Tests as AB7 states, with a fake clock. Slice check.
6. Document, routes and command: `CompanyAboutDocument` (`schema_version` 1; `ticker`; `refreshed_at` as the profile
   document does; `provider_id`; the six fields, each nullable, `chief_executive` a part with `name` and nullable
   `title`; field descriptions in investor words), the two routes with the same response set as the instrument-profile
   routes, and `ian instrument about <ticker> [--lookup] [--json]` with a plain-text renderer in the style of
   `render_instrument_profile_text` (omitted lines for empty fields; source named with `provider_display_name`). Tests:
   an API test per route (stored, not found, lookup, no data, a lookup while a refresh job runs), the command's text and
   JSON, and the help tree. Slice check.
7. Glossary and user documents as listed. Regenerate with the repository's scripts, never by hand:
   `uv run python -m scripts.generate_help`, `uv run python -m scripts.generate_schemas`,
   `uv run python -m scripts.generate_openapi`. Slice check.
8. Live check: add the one check in `tests/live/test_provider_response_shape.py`, and run it locally for `KO`, `MSFT`,
   `NTR.TO` and `SPY` with the repository's live-check script. Record what each returned (which of the six fields were
   present) in the report. If `NTR.TO` returns no description, or `SPY` returns anything but `no_data` or a partial set,
   report it; do not change a rule to fit.
9. Run the slice check. Commit with the title from PR text, push the branch and report. After the spec author's clean
   review, open the pull request with the PR text.

## Norms and safeguards

- Escalation table: [`AGENTS.md` §11](../../../../../../AGENTS.md#11-user-approval-gates). No new dependency and no
  `pyproject.toml` or `uv.lock` change. No attribution of any tool in commits or PR text. The only stored shape added is
  the table of this spec; `instrument_profiles`, its version and the run envelope are unchanged.
- Nothing in an analysis, a strategy, a refresh or a run may import or call the new modules (AB1); a test asserts that no
  module under `strategies/`, `orchestrator/` or `analysis/` imports `data.company_about`.
- Investor wording: no "engine" or "provider" in any investor text; `scripts/check_help_content.py` checks the glossary.
- Particular escalation: any need to touch the profile cache, the identity resolution or a failure classification
  rule, or a Yahoo `industry` value that is a key, goes to the spec author.

## Acceptance checks

- Slice check green; `python3 scripts/check_help_content.py`, `uv run python -m scripts.generate_help --check`,
  `uv run python -m scripts.generate_schemas --check`, `uv run python -m scripts.generate_openapi --check`,
  `python3 scripts/check_sequence_tables.py` pass.
- With `IAN_CONFIG_DIR`, `IAN_DATA_DIR`, `IAN_LOG_DIR` under `.tmp/`, `uv run ian instrument about KO` before any lookup
  fails with `company_about_not_found`; after a lookup that the test double or live Yahoo answers,
  `uv run ian instrument about KO --json` prints the document and its `refreshed_at`.
- Through `ian serve` on a local port: `GET /v1/company-about/KO` answers 404 `company_about_not_found`, the `POST`
  `/lookup` answers the document, and the `GET` then answers the same document.
- `git --no-pager diff --stat origin/main...HEAD` lists allowed files only.

## Report

Commit hash, diff stat, last slice-check result, each acceptance check, the live results of step 8, the `origin/main`
commit started from, and every escalation with its table row.

## Handoff

The desktop unit GUI.4d (company details in the ticker details panel) starts after this merges. It re-vendors the desktop's engine copy to the engine commit this pull request merges as, shows the six details under the existing lines of the details panel, and reads them with GET /v1/company-about/{ticker} and POST /v1/company-about/{ticker}/lookup (decisions AB12 and AB13 in record A.28). Real Yahoo answers are often partial: NTR.TO has no employees count and SPY has only a description, so every field must be optional in the panel, and a lookup that finds nothing answers 404 provider_no_data. The first engine pre-release (API.26) should be cut after this merges, so the first installable engine already serves the endpoints. No desktop issue exists yet; the spec author files its text for the project owner when GUI.4d starts, naming engine issue #331.

## PR text

Title: `feat(api): serve current company details of a ticker (API.27)`

Description:

```
Closes #331

An investor can now see what a company does. The engine serves a ticker's description, website, country, employees,
chief executive and industry from Yahoo's metadata, stored per ticker and labelled as current details that are not
evidence. The desktop shows them in its next unit.

## User-visible changes

- `GET /v1/company-about/{ticker}` reads the stored details without asking a data source; it answers 404
  `company_about_not_found` when none are stored.
- `POST /v1/company-about/{ticker}/lookup` returns the stored details while they are younger than the profile
  freshness window, otherwise looks them up and replaces them.
- `ian instrument about <ticker> [--lookup] [--json]` does the same on the command line.
- Glossary entries "About the Company", "Industry (as the data source describes it)" and "Company Details Not Found".

## Not changed

- Analyses, runs, strategies, filters and instrument profiles never read these details. No saved run keeps them.
- No new dependency or setting. Sector stays out; industry is shown as Yahoo writes it (A.13 I9 amended, record A.28).

## Database

One new table, `company_about`, created by migration `0007_company_about`. A database at `0006` upgrades as before.

## Checks

Slice check green; help bundle, schemas and OpenAPI regenerated and checked; live check run for KO, MSFT, NTR.TO, SPY.
```

## Change log

2026-11-29: step 2's chief executive rule made consistent (it contradicted its own test): an officer needs a
non-blank name, and a title that also holds "vice president", "VP", "deputy" or "assistant" never counts. Record
A.28 keeps AB8 verbatim and gets one dated clarification line under it.

2026-11-29: the document registry is `workspace_documents/json_documents.py`, not `scripts/generate_schemas.py`; it is added to the allowed files and `generate_schemas.py` is removed from them (spec author, U1).
