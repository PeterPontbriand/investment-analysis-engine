# Spec CAN.1: Link a Canadian ticker to its SEC filer

- **Owning plan:** [CAN plan, CAN.1](../CAN_CONTRACT_AND_SLICE_PLAN.md#can1--link-a-canadian-ticker-to-its-sec-filer).
- **Branch:** `feat/can-figi-link`, started from `main` (d174c63). Its first commits, already on the branch, are the capture script, its capture ([CAN1_FIGI_CAPTURE.md](../CAN1_FIGI_CAPTURE.md)) and this spec.
- **Decisions approved:** 2026-12-06: CL1 to CL15 as recommended, with CL7 and CL9 amended the same day (decision list `can-1/decision-list.md`; recorded in plan record A5 by step 11).
- **Lane:** normal.
- **Length:** over 15 KB because one unit specifies a stored record, a reader, an adapter change and four glossary entries.

## Goal

A ticker on a Canadian venue (`NTR.TO`) is read as the SEC filer of the same share class (Nutrien, CIK 1725964), so every strategy that reads company facts gives for it what it gives for the US ticker. The link is stored as a record of its own beside the instrument profile, found by the share-class FIGI and never by company name.

## Decisions

- CL1, CL3: four venue suffixes only; the order is override, then SEC's list, then the link; US tickers are never looked up.
- CL2: a reader of OpenFIGI in the data layer, injected into the SEC adapter; strategies do not change.
- CL4, CL5: the ticker is written for OpenFIGI by fixed rules; two lookups; exactly one US listing, whose ticker SEC's list must hold under exactly one CIK.
- CL6: no exception table; a pair the match cannot settle goes in the shipped `[ticker_overrides]` (empty).
- CL7 (amended): the link is a stored record of its own, not part of the profile; each fact's notes still name the link.
- CL8, CL10, CL11: currency handling unchanged; failures and wording; only ticker, venue and security type go to OpenFIGI.
- CL9 (amended): the record is the cache: 30 days when linked, 1 day when not; a superseded row is kept.
- CL13, CL14, CL15: entry warning, documents (with glossary entries for CIK, share class and FIGI, a done-condition), acceptance.

Evidence: the capture. Findings the steps rely on: **F1** `micCode` accepts XTSE, XTSX, NEOE and XCNQ. **F2** only the `/` class marker is found (`TECK/B`; not `TECK-B`, `TECK.B`, `TECK B`). **F3** ticker plus venue plus common stock gives exactly one share-class FIGI for all 14 Toronto tickers. **F4** the share-class lookup returns every listing of the class (52 to 198) with exactly one whose exchange code is `US` for all 14 Toronto tickers and 7 of 9 small-venue samples, none for the other two. **F5** the US ticker can differ (`CNR` gives `CNI`, `T` gives `TU`, `TECK/B` gives `TECK`, `CTC/A` gives the OTC symbol `CDNAF`). **F6** Toronto `T` must never be looked up in SEC's list as `T`, which is AT&T.

## Out of scope

- Other countries, currency conversion, companies that file only in Canada, Nutrien's authorised share classes.
- Any change to a strategy, a formula, a reason code, the instrument profile or its version, the run shapes, or the local HTTP API.
- A US ticker whose OpenFIGI form uses `/` (it is looked up as written and, if absent from SEC's list, not linked).
- A provider check for OpenFIGI (it reports not checked).
- Opening a database where none is open today (entry check, storage-free direct analysis).

## Allowed files

Code (new unless stated):

- `investment_analysis_engine/data/listing_link.py`; `investment_analysis_engine/data/openfigi/__init__.py` (docstring only), `.../openfigi/client.py`.
- `investment_analysis_engine/data/repositories/listing_links.py`; `.../repositories/schema.py` (the new table only); `.../repositories/migration_scripts/versions/0010_listing_links.py`.
- `investment_analysis_engine/data/http_json.py` (a `post_json` beside `fetch_json` only); `investment_analysis_engine/data/provider_names.py` (one entry).
- `investment_analysis_engine/data/sec_edgar/financial_facts.py` (adapter: the link, the override checks, `lists_ticker`).
- `investment_analysis_engine/application/context.py` (one optional field), `.../application/providers.py`, `.../application/analysis.py` and `.../application/refresh.py` (where each opens its database), `.../application/entry_check.py` (docstrings only).

Tests: `tests/data/test_listing_link.py`, `tests/data/test_openfigi_client.py`, `tests/data/repositories/test_listing_links.py`, `tests/data/test_sec_listing_link.py` (new); `tests/data/repositories/test_schema.py`, `test_migrations.py`, `test_readiness.py` and every other test file or expected-output file under `tests/` that contains `0009_sec_identity` (the revision text only).

Documents: `docs/user/GLOSSARY.md` (new entries; the "SEC EDGAR Ticker List" entry), `docs/user/DATABASE.md` (the revision count and range), `docs/user/SMOKE_TESTING.md` (step A8's NTR line), `docs/project/ARCHITECTURE.md` (§7's SEC paragraph and its security-identity text only), `docs/project/EVIDENCE_PROVIDER_ROADMAP.md` (the security-identity row), `docs/project/PROVIDER_DEBUGGING.md` (the registrant section), `investment_analysis_engine/help/help_bundle.en.json` (regenerated, never by hand), the CAN plan (CAN.1 and CAN.2 rows and sections, record A5), and this spec's Change log and Handoff. `MASTER_PLAN.md` is not touched. Already committed: `scripts/can_figi_capture.py`, `CAN1_FIGI_CAPTURE.md`.

## Steps

1. **Read.** `ARCHITECTURE.md` §2, §6 and §7, `data/repositories/company_about.py` and migration `0007` (the model for steps 4 and 5), `data/instrument_profile_cache.py` (supersession), `financial_facts.py` around `_resolve_cik`, `lists_ticker` and every use of `_ticker_overrides`. No check.
2. **Domain module** `data/listing_link.py`:
   - `LISTING_LINK_SCHEMA_VERSION = 1`, `LINKED_TTL = timedelta(days=30)`, `NO_LINK_TTL = timedelta(days=1)`, each with a comment saying why.
   - `ListingLinkOutcome` (StrEnum): `linked`, `ticker_not_found`, `share_class_ambiguous`, `no_us_listing`, `us_listing_ambiguous`, `not_in_sec_list`, `sec_filer_ambiguous`.
   - `ListingLookup` (frozen): `venue_ticker`, `share_class_figi: str | None`, `us_tickers: tuple[str, ...]`, `outcome` limited to the first four non-linked values, from OpenFIGI alone.
   - `ListingLinkRecord` (frozen): `ticker`, `outcome`, `cik: str | None` (ten digits, only when linked), `share_class_figi`, `us_ticker`, `resolved_at` (aware).
   - `venue_request(ticker) -> tuple[str, str] | None`: matches `^([A-Z0-9]+)(?:-([A-Z]))?\.(TO|V|NE|CN)$` on the upper-cased ticker and returns the OpenFIGI ticker (`TECK-B` becomes `TECK/B`) and the market identifier code (`TO` XTSE, `V` XTSX, `NE` NEOE, `CN` XCNQ); anything else is `None` and is never looked up.
   - Protocols `ListingSource` (`find(ticker) -> ListingLookup`) and `ListingLinkStore` (`current(ticker) -> ListingLinkRecord | None`, `put(record) -> None`), and `InMemoryListingLinkStore`.
   - `is_fresh(record, now)`: `linked` within `LINKED_TTL`, any other outcome within `NO_LINK_TTL`.
   Check: slice check after step 6.
3. **OpenFIGI reader.** Add `post_json(url, body, *, headers, provider_id)` to `http_json.py` with `fetch_json`'s failure rules and a 20-second timeout. `data/openfigi/client.py`'s `OpenFigiClient(poster=post_json)` implements `ListingSource` with two POSTs to `https://api.openfigi.com/v3/mapping`, a generic `User-Agent` of `investment-analysis-engine`, no contact and no key:
   1. `[{"idType": "TICKER", "idValue": <figi ticker>, "micCode": <code>, "securityType2": "Common Stock"}]`. An answer with a `warning` or no data is `ticker_not_found`; more than one distinct `shareClassFIGI` is `share_class_ambiguous`; an item with an `error`, a non-list answer or a listing without `shareClassFIGI` is a `unexpected_response` failure.
   2. `[{"idType": "ID_BB_GLOBAL_SHARE_CLASS_LEVEL", "idValue": <figi>}]`. The distinct `ticker` of the listings whose `exchCode` is `US` is the US set: none is `no_us_listing`, more than one is `us_listing_ambiguous`.
   Only `ticker`, `exchCode` and `shareClassFIGI` are read. Provider id `openfigi`; add `"openfigi": "OpenFIGI"` to `PROVIDER_DISPLAY_NAMES`. A 429 is `rate_limited`, any other transport fault `unreachable`. Check: slice check after step 6.
4. **Table and migration.** `listing_links` in `schema.py` and `0010_listing_links` (revises `0009_sec_identity`; frozen snapshot, downgrade drops the table). Columns: `link_id` INTEGER primary key, `ticker`, `outcome`, `cik` (null unless linked), `share_class_figi`, `us_ticker` (both null-able), `resolved_at` (the UTC text form `company_about` uses), `superseded_at` (null while current), `schema_version`. Checks: upper-case non-blank ticker, UTC text, `outcome` in the seven values, `(outcome = 'linked') = (cik IS NOT NULL)`, a linked row holds figi and us_ticker, version at least 1, `superseded_at` null or UTC text. A plain index `ix_listing_links_ticker` on `ticker` (the readiness check rejects partial indexes; the repository enforces one current row per ticker). Update the tests that name the head revision. Check: `tests/data/repositories` after step 5.
5. **Repository.** `SQLiteListingLinkRepository(database)` with `current(ticker)` (the unsuperseded row of the current schema version, else `None`) and `put(record)`: in one transaction, a current row with the same outcome, CIK, FIGI and US ticker only gets its `resolved_at` moved; otherwise it is superseded (`superseded_at` = the new `resolved_at`, never deleted) and the new row is inserted. `put` first takes the write lock with a no-op update, then reads and settles, so two writers cannot both insert a current row. Check: slice check.
6. **Adapter.** In `financial_facts.py`:
   - Constructor takes `listing_source: ListingSource | None = None` and `listing_links: ListingLinkStore | None = None` (default `InMemoryListingLinkStore()`).
   - `_resolve_cik`: after the override and SEC's list miss, and when a source exists and `venue_request` matches, call `_link_for(ticker)`; a `linked` record returns its CIK, any other outcome raises `_MissingCikError` (`ticker_unlisted=True`, `message_is_shown=True`) whose text is: `SEC EDGAR's ticker list does not include {t}, and {t} could not be linked to a US listing: {detail} SEC EDGAR lists companies under their US ticker symbols only. To read {t} as a registrant you name, set an override in {_OVERRIDE_FILE}: {_OVERRIDE_EXAMPLE}.` with `{detail}` one sentence per outcome (OpenFIGI knows no common stock under `{t}`; gives `{t}` more than one share class; shows no US listing of its share class `{figi}`; shows more than one; its US listing `{us}` is not in SEC EDGAR's ticker list; SEC EDGAR's ticker list names `{us}` under more than one CIK).
   - `_link_for(ticker)`: the store's current record if `is_fresh`; else `source.find`, then the verdict from SEC's list (`not_in_sec_list`, `sec_filer_ambiguous`, else `linked` with that CIK), stored with `put`. A source failure propagates as the `openfigi` provider failure and stores nothing.
   - One helper `_names_registrant(ticker)` (override or linked) replaces the five override tests at the former lines 1149, 1187, 1504, 1551 and 1592; `_cik_source` returns `figi_link` (new constant `CIK_SOURCE_FIGI_LINK`) for a linked ticker. A linked ticker is treated exactly as an override everywhere else.
   - `_with_override_note` also appends, for a link, `listing_link_share_class_figi={figi}`, `listing_link_us_ticker={us}` and `listing_link_resolved_at={iso}`.
   - `lists_ticker` is true for a linked ticker.
   Check: slice check, once after steps 2 to 6.
7. **Composition.** Add `listing_links: ListingLinkStore | None = None` to `ApplicationContext`. `build_sec_edgar_adapter` passes `OpenFigiClient()` and `context.listing_links`. In `_run_and_save` and in refresh, once the database is open, continue with `dataclasses.replace(context, listing_links=SQLiteListingLinkRepository(database))`. The entry check, the storage-free direct analysis and the profile lookup keep the per-adapter in-memory store. Check: slice check.
8. **Tests** (no network; the transport and SEC's list are stubs): `venue_request` for `NTR.TO`, `TECK-B.TO`, `CNR.TO`, `ADK.V`, `GRGD.NE`, `RFR.CN`, and `None` for `NTR`, `BIP-UN.TO`, `T`, `NTR.L`; the reader against responses shaped as in the capture for NTR, CNR (`CNI`), T (`TU`), TECK/B (`TECK`), CTC/A (`CDNAF`), plus no data, two share classes, no US listing, two US listings, an item error, 429 and a timeout; the repository (get, put, same-link refresh, supersession, current-version filter, constraints); the adapter: NTR.TO yields the same facts as an override of NTR.TO to Nutrien's CIK, with the notes, for a fresh record no `find` call, for a 31-day-old linked record and a 2-day-old no-link record one call, an override and an SEC-listed ticker never reach the source, Toronto `T` never resolves to AT&T, each non-linked outcome's message, `lists_ticker`, and a source failure leaving no record. Check: slice check.
9. **Glossary** in `GLOSSARY.md` (investor wording; ids permanent): `cik` "CIK (Central Index Key)": "The number the SEC gives each company that files with it, such as 1725964 for Nutrien. It identifies the company however many tickers it trades under." with a paragraph saying the application finds a company's SEC filings by CIK and finds the CIK from the ticker in the SEC EDGAR Ticker List or a linked listing, each linked by its id (`sec-ticker-list`, `listing-link`); `share-class` "Share Class": "A group of a company's shares that carry the same rights, such as its Class A shares or its Class B shares. One share class can trade on several exchanges under different tickers." with Teck's Class B shares (TECK.B in Toronto, TECK in New York) as the example and the note that two classes of one company are never treated as the same; `figi` "FIGI (Financial Instrument Global Identifier)": "A free, public identifier for a financial instrument that does not change when its ticker does. There is one for each listing and one for each share class." with the paragraph that every listing of a share class carries the same share-class FIGI, which ties a company's Toronto and New York listings together without comparing company names, and that this application asks OpenFIGI for it; `listing-link` "Linked Listing": "A Canadian-listed ticker such as NTR.TO tied to the US ticker of the same share class, so the company's SEC filings can be read for it. The tie is made from share-class identifiers, never from company names." with: how it is made in three plain sentences, that a link you set yourself in the settings folder wins, that a link is current only and rechecked after 30 days (1 day when none was found), that currencies are not converted so a price comparison stays off when the quote and the statements differ in currency, and the cross-links. Update "SEC EDGAR Ticker List" to say a Canadian ticker is read through a linked listing, and add a link to `listing-link` from each of the four Canadian venue entries. No entry uses the words engine or provider. Regenerate the bundle: `uv run python -m scripts.generate_help`. Check: `python scripts/check_help_content.py`, `python scripts/check_doc_links.py`, `uv run pytest tests/scripts/test_served_content.py tests/test_term_references.py`.
10. **Other documents:** `ARCHITECTURE.md` §7 (the order override, file, link; `cik_source=figi_link`; the record; current only), the roadmap row, `PROVIDER_DEBUGGING.md` (the new message and where a stored link is), `DATABASE.md` (ten revisions, `0010_listing_links`), `SMOKE_TESTING.md` (A8 gains `ian graham-number NTR.TO`, expected to give the result of `ian graham-number NTR`). Check: documentation checks.
11. **Plan.** Mark CAN.1 Complete with the date of the work, make CAN.2 `Next`, fill the CAN.1 section (branch, detail link to this spec), and add record A5: the capture findings F1 to F6, CL1 to CL15 and the amendments. Check: `python scripts/check_sequence_tables.py`, `python scripts/check_doc_links.py`.
12. **Finish.** Slice check, commit with the title from PR text, push, report.

## Norms and safeguards

[Escalation table](../../../../../../AGENTS.md#escalation-in-a-spec-driven-unit). No new dependency and no edit to `pyproject.toml` or `uv.lock`. No attribution of any kind. No real network call in a test. The new table is the only stored-shape change and is additive; the profile and its version, every run shape and the API schema are unchanged, and `generate_openapi --check` must pass unchanged. Escalate, naming the row, if the adapter's override checks differ from the five listed, if `ApplicationContext` cannot carry the field, or if an expected-output file needs more than the revision text.

## Acceptance checks

1. `git --no-pager diff --stat origin/main...HEAD` lists only allowed files.
2. The slice check passes; CI is green.
3. On a PC with `SEC_USER_AGENT` set to a real name and email, `ian graham-number NTR.TO` gives the same status and reason as `ian graham-number NTR`, and `ian graham-number CTC-A.TO` is unavailable with a reason naming `CDNAF` and the override file.
4. `python scripts/check_help_content.py` passes, and `GLOSSARY.md` has entries for CIK, Share Class and FIGI.

## Report

Commit hash, diff stat, last slice-check result, each acceptance check, and every escalation with its table row.

## Handoff

- Next unit: CAN.2 (currency conversion for price comparisons); its first work is the decision list for the Bank of Canada host and wording (CD5). The pull request closes #301, the umbrella, as plan C22 says; CAN.2 needs an issue of its own, which the project owner files when this merges.
- The stored link record is read only by the SEC adapter. Exposing it through the local HTTP API or the desktop is a separate additive unit; it needs no change to the instrument profile.
- Not covered, by design: US tickers OpenFIGI writes with `/`, Yahoo unit-trust forms such as `BIP-UN.TO`, other countries, and a provider check for OpenFIGI.
- The persisted link cache makes `ian database` upgrades add revision `0010_listing_links`; the shipped sample is migrated on use, as for earlier revisions.

## PR text

Title: `feat(can): link Canadian tickers to their SEC filer by share-class FIGI (can.1)`

Description:

```markdown
## Summary

A ticker on a Canadian venue (`NTR.TO`, `TECK-B.TO`, `ADK.V`, `GRGD.NE`, `RFR.CN`) is now read as the SEC filer of the same share class, so every strategy that reads company facts gives for it what it gives for the US ticker. The match is made from share-class FIGI identifiers asked of OpenFIGI, never from company names, and it fails closed: a share class that is ambiguous, has no US listing, or whose US ticker SEC's list does not hold under exactly one CIK is not linked, and the reason names which.

Order of resolution: a declared override, then SEC's ticker list, then the link. A link is treated exactly as an override everywhere in the SEC adapter; the facts it reads carry `cik_source=figi_link`, the share-class FIGI, the US ticker and the time it was resolved.

The link is a stored record of its own, beside the instrument profile and not part of it (new table `listing_links`, migration `0010_listing_links`). It is also the cache: 30 days when linked, 1 day when no link was found; a changed link supersedes the old row, which is kept.

Closes #301

## User-visible changes

- `ian graham-number NTR.TO` and the other fact-reading strategies run for Canadian tickers whose company has a US listing in SEC's list.
- A Canadian ticker that cannot be linked says why, and mentions the override file.
- The add-entries check no longer warns that a linkable Canadian ticker is missing from SEC's list.
- New glossary entries: CIK, Share Class, FIGI and Linked Listing.
- Database revision `0010_listing_links` is added (additive). No run, profile or API shape changes, and no version bump.
- Only the ticker, venue code and security type are sent to OpenFIGI, with a generic client name and no contact.

## Not in this change

Currency conversion (next), companies that file only in Canada, other countries, exposing the link through the local HTTP API, and a provider check for OpenFIGI.

## Checks

The slice check and CI pass. The OpenFIGI evidence is captured in `CAN1_FIGI_CAPTURE.md` and used for the fixtures; no test makes a network call. Live smoke checks (`ian graham-number NTR.TO`, `ian graham-number CTC-A.TO`) were run by the project owner.
```

## Change log

- 2026-12-06: steps 4 and 5 corrected. The unique partial index is a plain index, because the database readiness check rejects partial and expression indexes. One current row per ticker is enforced by the repository, which takes the write lock before it reads, as the instrument profile store does.
