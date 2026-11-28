# Spec API.24: explain why a result has no number

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), slice API.24, records A.21 and A.24 (A.24 written by
  step 1 of this spec).
- **Branch:** `feat/api-no-answer-explanations`, from `main` at `ff77735` (`docs(ph): served guides in investor words
  (issue 310) (#312)`).
- **Decisions approved:** 2026-11-25 (C23 to C31, record A.21) and 2026-11-28 (X1 to X15, recorded as A.24 by step 1;
  folding engine issue 293 into this slice), both by the project owner.
- **Lane:** normal.

## Goal

A run whose result has no number tells the investor, beside its short reason, what the analysis needs, what was found,
why giving no number is the right outcome, and what they can do, in every strategy, in the API documents and on the
command line, for new and saved runs alike. A company that reports under IFRS gets a true reason for its missing book
value instead of "no data".

## Decisions

Each X line is recorded verbatim, with its approval date, in record A.24 by step 1. C23 to C31 are in
[A.21](../API_CONTRACT_AND_SLICE_PLAN.md#a21-explain-why-a-result-has-no-number-2026-11-25).

- **C23 to C30** The explanation's four parts, built from stored structure, investor wording, the glossary entry and
  the desktop follow-up.
- **X1** Spec, branch and record as in this header; closes #306 and #293.
- **X2** Run-level only: status `input_unavailable`, `not_applicable` or `provider_error`. Not `invalid_input`, and not
  single metrics or tests inside a run that has a number (a new issue, filed by step 1).
- **X3** `explanation` part beside `reason`; every strategy document's `schema_version` goes up by one; no stored,
  codec, method or result-schema version changes.
- **X4** Four labeled lines on the command line.
- **X5** Strategy-owned catalogues; shared type, fallbacks and lookup; the generator emits an empty catalogue.
- **X6** A fallback for every reason code, every provider-failure kind and a run with no code.
- **X7** Declared cases per strategy and a conformance test, including the evaluation cases.
- **X8** "Found" says what the data source gave this analysis, never what the filings contain.
- **X9** Company name from the stored profile, else the ticker; data source by display name; input by investor label.
- **X10** The texts are verbatim in this spec.
- **X11** The resolver's "Provider returned no data for the requested field." is reworded for new runs.
- **X12** IFRS book value: `unsupported_mapping`, status `input_unavailable`, override offered.
- **X13** Glossary entries `unavailable-by-design` and `reason-unsupported-mapping`.
- **X14** Record A.24, the dated C14 note, the per-test issue.
- **X15** One desktop issue after merge.

## Out of scope

- Explanations for single metrics or tests inside a run that has a number (the issue step 1 files).
- `invalid_input` runs, whose message says what to correct.
- Rewording any other reason message, warning or entry-warning text, except X11's resolver message and X12's IFRS
  reason.
- Reading book value from IFRS filings (engine issue 294, placed by CAN.0); this slice only says truthfully that it is
  not read.
- Any change to what a strategy calculates, to a status or reason code it gives (except X12), or to a stored shape.
- Linking Canadian tickers, preferred-share evidence (issue 307), the desktop repository.

## Allowed files

Plans and records:

- `docs/project/milestones/v0.2/api/specs/api-24.md` (this spec).
- `docs/project/milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md`: §2's API.24 and API.20 rows, the API.24 section in
  §3, a dated note under A.20's table, the new record A.24.
- `docs/project/milestones/v0.2/IMPLEMENTATION_PLAN.md`: the `CAN` bullet's "and folds in #293" only.

Code:

- New `investment_analysis_engine/reporting/explanations.py`.
- `investment_analysis_engine/reporting/documents/shared_parts.py`: the new `ExplanationPart` only.
- `investment_analysis_engine/core/metric_result.py`: `REASON_CODE_TERMS` entry for `unsupported_mapping` only.
- `investment_analysis_engine/data/financial/facts.py`: the new `UnsupportedMappingError` only.
- New `investment_analysis_engine/data/provider_names.py`; `investment_analysis_engine/reporting/presentation.py`:
  removing the two moved names only; and the import line only of each module that imports them:
  `reporting/provider_messages.py`, `reporting/evidence_presentation.py`, `reporting/valuation_presentation.py`,
  `reporting/input_provenance.py`, `reporting/documents/instrument_profile.py`, `strategies/piotroski/presenter.py`,
  `strategies/fcf_growth/presenter.py`, `strategies/momentum/presenter.py`, `api/documents.py`,
  `application/provider_check.py`, `application/instrument_profiles.py`, `tests/reporting/test_display_labels.py`,
  `tests/api/test_endpoints.py`, `tests/test_provider_display_names.py`.
- `investment_analysis_engine/data/financial/resolver.py`: the two "Provider returned no data" messages (X11), the
  handling of `UnsupportedMappingError`, and `_bvps_component_failure` for it (X12).
- `investment_analysis_engine/data/sec_edgar/financial_facts.py`: raising `UnsupportedMappingError` (X12) only.
- For each strategy under `investment_analysis_engine/strategies/` (momentum, graham_number, graham_growth, fcf_growth,
  piotroski): a new `explanations.py`; `envelope.py` (the `explanation` field and `DOCUMENT_SCHEMA_VERSION`);
  `presenter.py` (building the part and printing the lines).
- `investment_analysis_engine/api/term_references.py`: only if the new `term` field needs an entry or exemption.
- `investment_analysis_engine/help/help_bundle.en.json`, `schemas/*.json` (regenerated only).
- `scripts/new_strategy.py`, new `scripts/strategy_templates/explanations.py.tmpl`, `scripts/strategy_templates/envelope.py.tmpl`,
  `scripts/strategy_templates/presenter.py.tmpl`, `scripts/strategy_sites.toml`, `scripts/strategy_conformance.py`:
  only what the generator and the conformance check need for the new module and field.
- `tests/specimen/**`: only what the new module and field need.

User and contributor documents:

- `docs/user/GLOSSARY.md`: the two new entries, the link from Unavailable, Debt Not Visible's short definition, and the US GAAP and IFRS entries with the links to them.
- `docs/user/FINANCE_MATH.md`, `docs/user/strategies/GRAHAM_NUMBER.md``, `docs/user/strategies/GRAHAM_GROWTH.md` and `docs/user/strategies/FCF_GROWTH.md`: the first mention of US-GAAP or IFRS linked to its glossary entry.
- `docs/user/API.md`, `docs/user/USAGE.md`, `docs/user/FINANCE_MATH.md`: places that quote the reworded messages, list
  a document's keys or show a no-number run.
- `docs/project/STRATEGY_DEVELOPMENT.md`: the strategy checklist, one item for the explanations catalogue.

Tests:

- New `tests/reporting/test_explanations.py` and new `tests/test_explanation_conformance.py`.
- `tests/data/test_financial_messages.py`, `tests/data/test_annual_series_resolver.py`, and a new
  `tests/data/test_sec_ifrs_book_value.py`.
- `tests/analysis/fcf_earnings_growth/test_sec_edgar_ifrs_duration_facts.py`: in `test_ifrs_mapping_does_not_enable_instant_bvps_components`, the `== ()` assertion becomes `pytest.raises(UnsupportedMappingError)` only.
- `tests/scripts/test_strategy_sites.py` and `tests/analysis/fcf_earnings_growth/test_fcf_earnings_growth_models.py`: the new site and the no-number test.
- `tests/_strategy_roles.py`: the `explanations` role, rank 2, in `ROLE_RANK` only.
- Each strategy's presenter and document tests under `tests/` that pin the document's keys, `schema_version` or text.
- `tests/scripts/test_new_strategy.py`, `tests/scripts/test_new_strategy_end_to_end.py`, new
  `tests/scripts/generator_fills/explanations.py.fill`.
- Any other test file that fails only because it pins the reworded resolver message, a document's key list or
  `schema_version`, or the term of `unsupported_mapping`: listed by name in the report.

## Design

### The shared module, `reporting/explanations.py`

- `ExplanationCase` (frozen dataclass): `status: CalculationStatus`, `reason_code: ReasonCode | None`,
  `input: str | None` (a key of the strategy's catalogue), `part: str | None` (a component, for book value per share:
  `stockholders_equity`, `common_shares_outstanding` or `preferred_shares_outstanding`),
  `provider_kind: ProviderFailureKind | None`, `source_id: str | None` (a provider id; the input's own source when the
  case does not name one), `company: str`.
- `InputTexts` (frozen): `label: str` (investor words, lower case mid-sentence), `needs: str`,
  `you_can: str | None`, `source_id: str | None`.
- `CaseTexts` (frozen): `found: str | None`, `why_no_number: str | None`, `you_can: str | None`; a non-null field
  replaces the code-level text.
- `DeclaredCase` (frozen): `status`, `reason_code: ReasonCode | None`, `input: str | None`.
- `StrategyExplanations` (frozen): `inputs: Mapping[str, InputTexts]`, `general_needs: str` (used when the case has no
  input), `cases: Mapping[tuple[str | None, str | None, ReasonCode | None], CaseTexts]` keyed by (input, part, code),
  `declared: frozenset[DeclaredCase]`.
- `Explanation` (frozen): `needs`, `found`, `why_no_number`, `you_can`, each `str | None`.
- `explain(case: ExplanationCase, catalogue: StrategyExplanations) -> Explanation`:
  1. `needs` = the input's `needs`, else `general_needs`.
  2. Code-level texts: for `provider_error`, the provider-kind texts (unclassified when `provider_kind` is None); for
     `input_unavailable` with no code, the no-code texts; otherwise the reason code's texts; a code with no entry
     takes the default texts.
  3. Case texts: the first of (input, part, code), (input, None, code), (None, None, code) found in `cases` replaces
     each of its non-null fields.
  4. `you_can`: the case text's when set; else the input's `you_can` when set and the code is one of
     `missing_fact`, `provider_no_data`, `ambiguous_fact`, `unsupported_mapping`; else the code-level text.
  5. Placeholders `{company}`, `{input}` (the input's label, or "the data it needs" when there is no input) and
     `{source}` (`provider_display_name(source_id)`, or "the data source" when it is None) are filled. Each filled
     text starts with a capital letter. A text with no placeholder is used as written.
- The text tables below are module constants. `explain` never reads a reason or message string (C24).
- A test asserts that no text in this module or in any strategy catalogue contains the whole words "provider",
  "engine", "resolved" or "field", in any case, and that every `ReasonCode` and every `ProviderFailureKind` has an
  entry.

### `ExplanationPart` and the documents

- `ExplanationPart(DocumentPart)` in `reporting/documents/shared_parts.py`: `needs`, `found`, `why_no_number`,
  `you_can` (`str | None`) and `term: Literal["unavailable-by-design"]`, each with a field description.
- Each strategy body gains `explanation: ExplanationPart | None` directly after `reason` (FCF Growth: after
  `classification_reason`). It is null exactly when the run's status is `ok` or `invalid_input`.
- `DOCUMENT_SCHEMA_VERSION`: Momentum 14 to 15, Graham Number 15 to 16, Graham Growth 15 to 16, FCF Growth 15 to 16,
  Piotroski 6 to 7. Regenerate the schemas and openapi.
- Text output: after the reason line, the non-null parts as
  `What the analysis needs: ...`, `What was found: ...`, `Why there is no number: ...`, `What you can do: ...`, each on
  its own line, indented as the reason line is.

### Each strategy's `explanations.py`

Each holds `EXPLANATIONS: StrategyExplanations` and `explanation_case(analysis) -> ExplanationCase | None`, reading
only stored structure. It returns None for `ok` and `invalid_input`. `company` is the stored instrument profile's
`instrument_name` when present and not blank, else the ticker. `provider_kind` and `source_id` come from the stored
provider failure when there is one. Per strategy:

- **Momentum.** `input` = `price_history`. A no-code `input_unavailable` is the data-quality case.
- **Graham Number.** `instrument_kind_not_applicable` and `override_only`: no input. A stored provider failure names
  its input (`anchor_year_end` maps to `anchor_filing`, `eps`, `bvps`). `nonpositive_input`: `eps` when the stored
  EPS value is zero or less, else `bvps`. Otherwise: `eps` when the assembly has no EPS and its trace has an event for
  the EPS input, `anchor_filing` when it has no EPS and no such event, `bvps` when it has EPS but no book value. For
  `bvps`, `part` is the field of the last trace event among the three components whose outcome is not a success, else
  None.
- **Graham Growth.** As Graham Number for `anchor_filing` and `eps`; `current_aaa_yield` when EPS is present and the
  yield is not.
- **FCF Growth.** `instrument_kind_not_applicable`: no input. A stored provider failure names its input. Otherwise the
  field of the last trace event whose outcome is unavailable, rejected or invalid, when it is one of
  `operating_cash_flow`, `capital_expenditures`, `eps`, `weighted_average_diluted_shares`; else `annual_history`.
- **Piotroski.** `instrument_kind_not_applicable`: no input. A stored input failure names its input (`anchor_year_end`
  maps to `anchor_filing`). `insufficient_tests`: `score`. A run with no anchor filing: `anchor_filing`. Any other
  case: no input.

A rule here that the stored structure cannot follow is an escalation, never settled by reading a message.

### Code-level texts (shared)

| Code | found | why_no_number | you_can |
| :--- | :--- | :--- | :--- |
| `missing_fact` | {source} gave no {input} for {company} that this analysis can use. | A missing value is never replaced by zero or an estimate: a guessed figure would give a number that looks precise but is not. | Check that the ticker names the company you mean. |
| `provider_no_data` | {source} gave no {input} for {company} under this ticker. | A missing value is never replaced by zero or an estimate: a guessed figure would give a number that looks precise but is not. | Check the ticker. When the source is SEC EDGAR, `explain` adds: "SEC EDGAR lists companies under their US ticker symbols only, so a company listed outside the United States is found there only by its US ticker." |
| `not_available_as_of` | {source} gave no {input} for {company} that was public at the analysis date. | Information published after the analysis date is never used, because the result would then see the future. | Choose a later analysis date, or leave the date empty to analyze as of today. |
| `insufficient_history` | The {input} that {source} gave for {company} covers less time than the method needs. | A shorter history would measure something other than what the method is defined on. | Choose a later analysis date, or a setting that needs less history where the strategy has one. |
| `non_contiguous_history` | The years of {input} for {company} have a gap. | A growth rate across a gap would compare years that are not consecutive. | Nothing for this run; a number becomes possible once the missing year is available. |
| `incompatible_period` | The values of {input} for {company} cover different periods. | Combining them would need an adjustment this analysis never makes. | Nothing for this run. |
| `incompatible_units` | The values of {input} for {company} are in different units. | Combining them would need a conversion this analysis never makes. | Nothing for this run. |
| `incompatible_currency` | The values of {input} for {company} are in different currencies. | Combining them would need a currency conversion this analysis does not make. | Nothing for this run. |
| `incompatible_scope` | The values of {input} for {company} come from different accounting scopes or reporting standards. | Mixing them would compare figures that are not defined the same way. | Nothing for this run. |
| `ambiguous_fact` | {source} gave conflicting values of {input} for {company}, or one that could not be identified reliably. | Picking one of them would be a guess, so none is used. | Check that the ticker names the company you mean. |
| `stale_anchor` | {company}'s latest annual report was overdue at the analysis date. | The figures in the older report may no longer describe the company. | Choose an earlier analysis date, or wait for the next annual report. |
| `earlier_basis` | Some years of {input} for {company} are on an earlier basis, such as before a stock split, and too few years remain on the latest basis. | Converting between the two bases would need arithmetic on reported figures that this analysis never does. | Nothing for this run; each new annual report adds a year on the latest basis. |
| `nonpositive_beginning`, `nonpositive_ending`, `sign_change`, `nonpositive_denominator` | {input} for {company} is zero or negative where the method needs a positive value. | A growth rate or ratio built on a zero or negative value has no meaning. | Nothing to do: this describes the company's own figures, not missing data. |
| `fcf_not_growing`, `eps_not_growing`, `fcf_and_eps_not_growing` | {company}'s figures did not grow over the period. | The method's growth test is not met. | Nothing to do: this describes the company's own figures. |
| `forward_growth_not_confirmed`, `consensus_unavailable` | No source of analyst consensus estimates is connected. | Forward growth is never assumed without evidence. | Nothing for now. |
| `market_cap_unavailable` | Market capitalization for {company} could not be determined at the analysis date. | A yield or ratio on an unknown market value would be a guess. | Run the analysis again later. |
| `quote_timing_unusable` | The price from {source} could not be tied to the analysis date. | A price from another time would compare the value with the wrong price. | Run the analysis again, or enter the price as an override where the strategy accepts one. |
| `invalid_request` | A value given to the analysis was not valid. | An invalid value cannot be calculated with. | Correct the value and run the analysis again. |
| `instrument_kind_not_applicable` | {company} is a fund or another security that is not an operating company. | The method reads one company's financial statements, which a fund does not have. | Use a strategy that reads prices only. |
| `industry_class_not_applicable` | {company} is in an industry the method excludes. | The method's tests do not mean the same thing in that industry. | Use another strategy for this company. |
| `industry_class_unknown` | {company}'s industry could not be determined. | The method needs to know whether its tests apply to the industry. | Run the analysis again later. |
| `unsupported_mapping` | {company} prepares its filings under a standard, such as IFRS, from which this application does not yet read {input}. | The figure is in the filing, but reading it without a reviewed mapping could pick the wrong line and give a wrong value. | Enter the value yourself where the analysis accepts it as an override. |
| `debt_not_visible` | {company}'s filings mention debt but give no usable debt figure. | Treating the debt as zero could overstate the result. | Nothing for this run. |
| `insufficient_tests` | Too few of the tests could be decided for {company}. | A score from too few tests would not be comparable with a full score. | Nothing for this run; see which tests were unavailable and why. |
| `nonpositive_input` | {input} for {company} is zero or negative. | The method needs a positive value here. | Nothing to do: this describes the company's own figures. |
| `override_only` | Every input was entered as an override; none came from a data source. | Without any data from a data source, nothing confirms which company the ticker names. | Leave at least one input to come from the data source. |
| `provider_error` (as a reason code) | Same as an unclassified provider failure below. | | |

Provider-failure kinds (status `provider_error`), and the no-code and default texts:

| Case | found | why_no_number | you_can |
| :--- | :--- | :--- | :--- |
| `unreachable` | {source} could not be reached when the analysis ran. | Without {input} the analysis cannot be calculated, and no older or estimated value is used in its place. | Run the analysis again later. If it keeps happening, check your internet connection. |
| `rate_limited` | {source} was limiting how many requests it accepts. | Without {input} the analysis cannot be calculated, and no older or estimated value is used in its place. | Wait a few minutes and run the analysis again. |
| `unexpected_response` | {source} answered in a form this application does not read, so its answer was not used. | Using an answer that cannot be read reliably could give a wrong number. | Run the analysis again later. If it keeps happening, the data source may have changed its format. |
| unclassified (no kind) | {source} failed while {input} was being read. | Without {input} the analysis cannot be calculated, and no older or estimated value is used in its place. | Run the analysis again later. |
| `no_data` (with status `provider_error` never occurs; listed for completeness) | As `provider_no_data`. | | |
| no code, `input_unavailable` | The data from {source} for {company} failed this application's data-quality checks. | Data that fails those checks, such as missing days or impossible values, would give a misleading result. | Run the analysis again later. |
| default | The analysis could not use the data it was given. | No number is given rather than one built on a guess. | (null) |

### Strategy catalogues

**Momentum** (`general_needs`: "Momentum compares a stock's recent prices with its longer-term trend.")

| Input | label | source | needs | you_can |
| :--- | :--- | :--- | :--- | :--- |
| `price_history` | daily price history | `yfinance` | Momentum compares a stock's recent prices with its longer-term trend, so it needs a daily price history at least as long as the longest window in its settings. | (null) |

Declared: `input_unavailable` with `insufficient_history`, `not_available_as_of`, `provider_no_data` or no code;
`provider_error` with `provider_error`; all with `price_history`.

**Graham Number** (`general_needs`: "The Graham Number values an operating company from its earnings per share and
book value per share.")

| Input | label | source | needs | you_can |
| :--- | :--- | :--- | :--- | :--- |
| `anchor_filing` | latest annual report | `sec_edgar` | The Graham Number reads earnings and book value from the company's latest annual report filed by the analysis date, so it first needs that report. | (null) |
| `eps` | earnings per share | `sec_edgar` | The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years. | If you know the figure, enter earnings per share as an override and run the analysis again. |
| `bvps` | book value per share | `sec_edgar` | The Graham Number needs book value per share: stockholders' equity, less any preferred stock, divided by the common share count. | If you know the figure, enter book value per share as an override and run the analysis again. |

Cases:

| (input, part, code) | found | why_no_number | you_can |
| :--- | :--- | :--- | :--- |
| (`bvps`, `preferred_shares_outstanding`, `missing_fact`) | SEC EDGAR gave no preferred share count for {company} that this analysis can use. | A company with no preferred stock often does not report the count at all, but a missing count can also hide preferred stock that should be subtracted. Assuming zero could overstate book value, so the Graham Number is not calculated. | (input's) |
| (`bvps`, None, `unsupported_mapping`) | {company} reports under IFRS, and this application does not yet read book value per share from IFRS filings. | The figures are in the filing, but no reviewed mapping says which IFRS lines make up book value per share, and a wrong line would give a wrong value. | (input's) |
| (None, None, `nonpositive_input`) | (code-level) | The Graham Number is the square root of 22.5 times earnings per share times book value per share, so both must be positive. A company with losses or negative equity is outside what the method values. | (code-level) |

Declared: `not_applicable` with `instrument_kind_not_applicable` (no input) and `nonpositive_input` (`eps`, `bvps`);
`input_unavailable` with `override_only` (no input); `input_unavailable` with each of `missing_fact`,
`provider_no_data`, `not_available_as_of`, `insufficient_history`, `ambiguous_fact`, `earlier_basis`,
`incompatible_period`, `incompatible_units`, `incompatible_currency`, `incompatible_scope` for `anchor_filing`, `eps`
and `bvps`, and `unsupported_mapping` for `bvps`; `provider_error` with `provider_error` for each of the three inputs.

**Graham Growth** (`general_needs`: "Graham's growth formula values an operating company from its earnings per share,
an expected growth rate and the current AAA corporate bond yield.")

| Input | label | source | needs | you_can |
| :--- | :--- | :--- | :--- | :--- |
| `anchor_filing` | latest annual report | `sec_edgar` | The formula reads earnings from the company's latest annual report filed by the analysis date, so it first needs that report. | (null) |
| `eps` | earnings per share | `sec_edgar` | Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings. | If you know the figure, enter earnings per share as an override and run the analysis again. |
| `current_aaa_yield` | current AAA corporate bond yield | None | The formula scales the value by the ratio of a baseline AAA corporate bond yield to the current one, so it needs the current yield. | Enter the current AAA corporate bond yield and run the analysis again. |

Cases:

| (input, part, code) | found | why_no_number | you_can |
| :--- | :--- | :--- | :--- |
| (`current_aaa_yield`, None, `missing_fact`) | No current AAA corporate bond yield was entered for this run. | No data source for the yield is connected yet, and the formula is never run with an assumed yield. | (input's) |

Declared: `not_applicable` with `instrument_kind_not_applicable` (no input); `input_unavailable` with `override_only`
(no input); `input_unavailable` with each of `missing_fact`, `provider_no_data`, `not_available_as_of`,
`insufficient_history`, `ambiguous_fact`, `earlier_basis`, `incompatible_period`, `incompatible_units`,
`incompatible_currency`, `incompatible_scope` for `anchor_filing` and `eps`; `input_unavailable` with `missing_fact`
for `current_aaa_yield`; `provider_error` with `provider_error` for `anchor_filing` and `eps`.

**FCF Growth** (`general_needs`: "FCF Growth measures how a company's free cash flow and earnings grew over recent
fiscal years.")

| Input | label | source | needs | you_can |
| :--- | :--- | :--- | :--- | :--- |
| `operating_cash_flow` | operating cash flow | `sec_edgar` | Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span. | (null) |
| `capital_expenditures` | capital expenditures | `sec_edgar` | Free cash flow is operating cash flow less capital expenditures, so the analysis needs capital expenditures for each year of the span. | (null) |
| `eps` | diluted earnings per share | `sec_edgar` | The analysis compares free cash flow growth with earnings growth, so it needs diluted earnings per share for each year of the span. | (null) |
| `weighted_average_diluted_shares` | diluted share count | `sec_edgar` | Free cash flow per share needs the weighted average diluted share count for each year of the span. | (null) |
| `annual_history` | annual history | `sec_edgar` | The analysis needs consecutive fiscal years in which free cash flow and earnings line up, as many as the span in its settings. | (null) |

Declared: `not_applicable` with `instrument_kind_not_applicable`; `input_unavailable` with `missing_fact`,
`provider_no_data`, `not_available_as_of`, `ambiguous_fact`, `earlier_basis`, `incompatible_period`,
`incompatible_units`, `incompatible_currency`, `incompatible_scope` for each of the four fields; `input_unavailable`
with `insufficient_history`, `non_contiguous_history`, `earlier_basis`, `incompatible_scope`, `incompatible_currency`,
`ambiguous_fact` for `annual_history`; `provider_error` with `provider_error` for each of the four fields.

**Piotroski** (`general_needs`: "The Piotroski F-Score adds up nine pass-or-fail tests that compare two consecutive
years of a company's annual reports.")

| Input | label | source | needs | you_can |
| :--- | :--- | :--- | :--- | :--- |
| `anchor_filing` | latest annual report | `sec_edgar` | The F-Score's tests compare the company's latest annual report filed by the analysis date with the one before, so it first needs that report. | (null) |
| `score` | tests | `sec_edgar` | The F-Score needs enough of its nine tests to be decided for the score to compare with a full one. | (null) |
| each input the analyzer reads (its balance-sheet fields, annual fields and share count), keyed by the name its input failure stores | the field's `FINANCIAL_FIELD_LABELS` entry, or `input_label(name)` for a name that is not a field | `sec_edgar` | The F-Score's tests read {input} from two consecutive annual reports. | (null) |

Declared: `not_applicable` with `instrument_kind_not_applicable`; `input_unavailable` with `insufficient_tests`
(`score`); `input_unavailable` with `missing_fact`, `not_available_as_of` for `anchor_filing`; `input_unavailable` with
`provider_no_data` and `provider_error` with `provider_error` for every input the analyzer reads.

A declared list here that the code shows to be wrong (a case that cannot occur, or one that occurs and is missing) is
an escalation with the evidence.

## Steps

1. **Spec and records.** Commit this spec first. Then, in one commit:
   - API plan §2: API.24's status stays `Next`. §3's API.24 section: Decision becomes "every run whose result has no
     number gets an explanation built from stored structure; a company reporting under IFRS gets a true reason for its
     missing book value (`[A.21](#a21-explain-why-a-result-has-no-number-2026-11-25)`, C23 to C30;
     `[A.24](#a24-explanations-and-the-ifrs-book-value-reason-2026-11-28)`, X1 to X15)"; Problem adds "and engine issue
     293"; Scope becomes "the shared explanations module and document part, each strategy's explanations, envelope and
     presenter, the strategy generator, the resolver's no-data message, the SEC adapter's IFRS book value, the
     glossary, the regenerated help bundle and schemas, tests"; Detail becomes "this slice's spec:
     `[specs/api-24.md](specs/api-24.md)`".
   - Under A.20's table, one line: "Note (2026-11-28): the project owner moved engine issue 293 from CAN.1 to API.24;
     see `[A.24](#a24-explanations-and-the-ifrs-book-value-reason-2026-11-28)` X14. C18's order is unchanged."
   - Implementation plan `CAN` bullet: replace "CAN.1 links a Canadian ticker to its SEC filer and folds in #293;" with
     "CAN.1 links a Canadian ticker to its SEC filer;".
   - Appendix A, after A.23: the record under [Record to add](#record-to-add), verbatim.
   - File the per-test issue (X2, X14) with `gh issue create` (title "Explain unavailable tests and metrics inside a
     scored run"; body: "API.24 explains runs that have no number. A run that has a number can still hold single
     tests or metrics that are unavailable, such as one Piotroski test or FCF Growth's FCF yield; each shows only its
     short reason. Expected: each gets the same four-part explanation, from stored structure, with a declared-case
     conformance check. Placed after API.24 (decision X2, API plan record A.24)."), and put its number in the report.
   - Check: the documentation checks.
2. **Resolver message (X11).** `data` may not import `reporting`, so first move `PROVIDER_DISPLAY_NAMES` and
   `provider_display_name` verbatim from `reporting/presentation.py` to a new module
   `investment_analysis_engine/data/provider_names.py` (module docstring: "The display name of each data source, for
   investor text."), delete them from `reporting/presentation.py`, and change every importer's import line to the new
   module (no re-export: `tests/test_one_home_per_name.py`). Then in `data/financial/resolver.py`, both "Provider
   returned no data for the requested field." messages become
   `f"{provider_display_name(request.provider_id)} gave no {label} for this company."`, with
   `label` = `FINANCIAL_FIELD_LABELS[request.field_name]`. Update the tests and documents that quote the old text.
   Check: slice check.
3. **IFRS book value (X12).** In `data/financial/facts.py` add
   `class UnsupportedMappingError(Exception)` with `field_name: FinancialField` and `taxonomy: str`, docstring saying
   the provider holds the filing but this application has no reviewed mapping for the field under its taxonomy. In
   the SEC adapter, every path that reads `stockholders_equity` or `preferred_shares_outstanding` on the
   `fiscal_year_end` basis raises it when the snapshot's taxonomy is `ifrs-full`, before reading facts. In the
   resolver, catching it gives `INPUT_UNAVAILABLE`, `ReasonCode.UNSUPPORTED_MAPPING`, no provider failure, and reason
   `f"This application does not yet read {label} from IFRS filings."`, with an unavailable trace event for the field.
   `_bvps_component_failure`, for `UNSUPPORTED_MAPPING`, uses the reason "This application does not yet read book
   value from IFRS filings." without the component prefix, so the run reads "Book value per share is unavailable:
   This application does not yet read book value from IFRS filings.". New `tests/data/test_sec_ifrs_book_value.py`:
   the adapter on the Nutrien company-facts fixture (`evaluation/fixtures/sec_edgar/step_2_5a_d0/ntr_companyfacts.json`)
   raises for both fields and still answers common shares; a resolver test gives the code, status and reason; a
   us-gaap fixture is unchanged. Check: slice check.
4. **Shared module and part (X3, X5, X6, X8, X9).** Add `reporting/explanations.py` and `ExplanationPart` as the
   Design section says, with `tests/reporting/test_explanations.py`: every code and kind has texts; the wording test;
   placeholder filling; the lookup order; the you_can rule; no-code and default. Check: slice check.
5. **Glossary (X13, C28).** Add to `docs/user/GLOSSARY.md`, in "Outcomes, statuses and reasons", after the Unavailable
   entry:

   ```markdown
   <a id="unavailable-by-design"></a>
   ### Why a Result Can Be Unavailable
   An analysis gives no number rather than one built on a guess. An unavailable result tells you something about the company's data, and is not a fault.

   Each unavailable result explains itself in up to four parts: what the analysis needs, what was found, why there is no number, and what you can do. A missing value is never replaced by zero or an estimate, and information published after the analysis date is never used. Where an analysis accepts an override, entering a value you know can give a number. See [unavailable](#outcome-unavailable) and [not applicable](#not-applicable).
   ```

   and, after Debt Not Visible:

   ```markdown
   <a id="reason-unsupported-mapping"></a>
   ### Not Supported for This Filing Basis
   This application cannot yet read the value from filings prepared under the company's reporting standard, such as IFRS. The figure is in the filing but is not read.

   Many companies outside the United States report under IFRS, whose statements are tagged differently from US filings. A value is read only where a reviewed mapping says which line holds it, so book value per share and long-term debt are not yet read from IFRS filings. Where the analysis accepts an override, you can enter the value yourself. See [why a result can be unavailable](#unavailable-by-design).
   ```

   In the Unavailable entry's body, append `See [why a result can be unavailable](#unavailable-by-design).` after a space In Debt
   Not Visible's short definition, replace ", or the filing's debt mapping is not supported." with ".". In
   `core/metric_result.py`, `unsupported_mapping` maps to `reason-unsupported-mapping`. Regenerate the help bundle.
   Check: `python scripts/check_help_content.py`, then the slice check.
6. **Strategy catalogues and documents (X2, X3, X4, X7, X10).** For each strategy: `explanations.py` with its
   catalogue and `explanation_case` as the Design section says; the envelope field and version; the presenter builds
   the part with `explain` and prints the lines. Update the strategy tests that pin keys, versions or text, and add
   per strategy one test of a no-number run's document and text, including Graham Number's preferred-share and IFRS
   cases. Regenerate the schemas and openapi. Check: slice check after each strategy.
7. **Generator and conformance (X5, X7).** The generator emits `explanations.py` with an empty catalogue and an
   `explanation_case` body marked by `unfilled_stub(...)`, the envelope field and the presenter call; the conformance
   check requires the module, `EXPLANATIONS` and `explanation_case`. New `tests/test_explanation_conformance.py`: for
   every strategy, every declared case gives an explanation whose `found` and `why_no_number` are not the default
   texts; and every evaluation case of every strategy that ends with a run in X2's statuses gives a case that is
   declared. Update `docs/project/STRATEGY_DEVELOPMENT.md`'s checklist. Check: slice check.
8. **User documents.** `docs/user/API.md` (the `explanation` part in each document's key list and the versions),
   `docs/user/USAGE.md` (one example of the four lines, from a Graham Number run), `docs/user/FINANCE_MATH.md` (the
   reworded message where quoted). Check: the documentation checks.
9. **Close the row.** API plan §2: API.24 `Complete` with today's date, API.20 `Next`. Check: the documentation
   checks.
10. **Finish.** Slice check once, commit with the PR text's title, push (`git push -u origin
    feat/api-no-answer-explanations`) and report. Open the pull request only after the spec author's clean review,
    with the PR text, assigned to the project owner.

## Norms and safeguards

- The [escalation table in AGENTS.md §11](../../../../../../AGENTS.md#escalation-in-a-spec-driven-unit) applies.
- No attribution of any kind; no new dependency; no `pyproject.toml` or `uv.lock` change.
- No stored shape, evidence codec, method or result-schema version changes; only the document versions listed.
- An explanation is built from stored fields only; reading a message string to decide a case is never allowed.
- The texts are verbatim from this spec; a text that reads wrongly for a real case is reported, not rewritten.
- Strategy independence (AGENTS.md §9): each strategy's case derivation and catalogue live in its own package; only
  the type, fallbacks and lookup are shared.
- Issue #116 evidence: stop and keep the run directory.

## Acceptance checks

Run `ian` with `IAN_CONFIG_DIR`, `IAN_DATA_DIR` and `IAN_LOG_DIR` under `.tmp/api24/` and a SEC identity in that
settings folder's `.env`.

1. Slice check passes.
2. `uv run ian graham-number MSFT` prints the reason and the four lines; "What was found:" names Microsoft (or MSFT)
   and the preferred share count; "Why there is no number:" is the C29 text. With `--json`, `explanation` has the four
   parts and `term` `unavailable-by-design`, and `schema_version` is 16. (If MSFT now has a number, report it and show
   another ticker whose book value fails, by name.)
3. `uv run ian graham-number NTR` (Nutrien, IFRS, files with the SEC): reason "Book value per share is unavailable:
   This application does not yet read book value from IFRS filings.", `reason_code` `unsupported_mapping`, status
   `input_unavailable`, and the IFRS explanation.
4. `uv run ian graham-number NTR.TO`: the API.23 reason, and an explanation whose "What you can do:" names US ticker
   symbols.
5. `uv run ian momentum AAPL --as-of 1970-01-02` (or another date before any price): an explanation for
   `not_available_as_of`.
6. A stored run from before the change, replayed with `runs show --json`, has an `explanation` (show one).
7. `uv run python -m scripts.generate_help --check` and the schema check pass; `python scripts/check_help_content.py`
   exits 0.
8. `git --no-pager diff --stat origin/main...HEAD` lists only allowed files.

## Report

Final commit hash; diff stat; last slice-check result with its `gate-output.txt` path; each acceptance check with its
output; the per-test issue's number; any test file changed under the last allowed-files line, with why; every
escalation with its table row; "Pilot measures: escalations N, of which spec defects N; owner actions N".

## PR text

Title: `feat(api): explain why a result has no number (API.24)`

```markdown
## Summary

A run whose result has no number now explains itself: what the analysis needs, what was found, why giving no number
is the right outcome, and what you can do. A company reporting under IFRS gets a true reason for its missing book
value instead of "no data".

## User-visible changes

- Every strategy document has an `explanation` part beside `reason` (needs, found, why_no_number, you_can, and the term
  `unavailable-by-design`); each document's `schema_version` goes up by one. Saved runs get explanations too, since
  they are built from stored fields.
- The command line prints the explanation under the reason as four labeled lines.
- New runs read "SEC EDGAR gave no <input> for this company." instead of "Provider returned no data for the requested
  field."
- Graham Number for a company reporting under IFRS, such as Nutrien, is unavailable with `unsupported_mapping` and the
  reason "This application does not yet read book value from IFRS filings."
- New glossary entries: Why a Result Can Be Unavailable, Not Supported for This Filing Basis (now the term of `unsupported_mapping`), US GAAP and IFRS.
- No stored shape, evidence codec, method or result-schema version changes.

## For contributors

- `reporting/explanations.py` holds the explanation type, the code-level texts and the lookup; each strategy owns
  `explanations.py` with its catalogue and case derivation, which the generator emits and the conformance check
  requires.
- `UnsupportedMappingError` lets an adapter say it holds a filing but has no reviewed mapping for a field.

## Records

- API plan: API.24 complete, record A.24; issue 293 moved from CAN.1 to this slice. Explanations for single tests and
  metrics follow in their own issue.

Closes #306
Closes #293
```

## Record to add

Step 1 appends this record to the API plan's Appendix A, after A.23, exactly as written here.

```markdown
### A.24 Explanations and the IFRS book value reason (2026-11-28)

Approved by the project owner on 2026-11-28, as decisions X1 to X15, which settle what API.24 needs beyond
[A.21](#a21-explain-why-a-result-has-no-number-2026-11-25). On the same day the project owner moved engine issue 293
(IFRS Graham Number says "no data") from CAN.1 into this slice. Closes engine issues 306 and 293.

| # | Decision |
| :--- | :--- |
| X1 | API.24's spec is `specs/api-24.md`, its branch `feat/api-no-answer-explanations`, and this record holds X1 to X15. |
| X2 | A run whose headline has no number gets an explanation: status `input_unavailable`, `not_applicable` or `provider_error` with any of its kinds. Not `invalid_input`, whose message already says what to correct. Not single metrics or tests inside a run that has a number; a separate issue, placed after this slice, covers them. |
| X3 | A new `explanation` object beside `reason` in each strategy's run document, with `needs`, `found`, `why_no_number` and `you_can` (each a sentence or null) and `term` `unavailable-by-design`; null when the run has a number. Each strategy document's `schema_version` goes up by one and openapi is regenerated. No stored result, evidence codec, method or result-schema version changes. |
| X4 | The command line prints the explanation under the reason as four labeled lines, leaving out a null part. |
| X5 | Each strategy owns a catalogue of its cases, keyed by input, reason code and, for book value per share, the failed part. A shared module holds the explanation type, the reason-code-level fallbacks and the lookup that tries the strategy's catalogue first. The strategy generator emits an empty catalogue for a new strategy. |
| X6 | Every reason code and every provider-failure kind has a fallback explanation, so no run is left without one, including runs stored before this change; a test enumerates both code sets. |
| X7 | Each strategy declares the (status, reason code, input) cases it can produce, and its catalogue covers each. A conformance test fails when a declared case has no entry, and checks that every no-number outcome of the strategies' evaluation cases is declared. |
| X8 | "Found" states what the data source gave this analysis, never what the company's filings contain, so that an explanation is true for an older stored run and for a filing whose data is not read. |
| X9 | The text names the company from the run's stored instrument profile, else the ticker; the data source by its display name; the input by its investor label. |
| X10 | The spec carries every catalogue text verbatim; the project owner reviews them in the pull request, and a later wording change is a plain edit. |
| X11 | For new runs the resolver's "Provider returned no data for the requested field." becomes "{source} gave no {input} for this company."; stored runs keep their reason. |
| X12 | When the filing that anchors the analysis is tagged in IFRS, the SEC EDGAR adapter reports stockholders' equity and the preferred share count as not supported instead of answering with no data, and the run's reason code is the existing `unsupported_mapping`. The status stays `input_unavailable`, because the method applies to the company and this application lacks the mapping. The reason says this application does not yet read book value from IFRS filings, and the explanation offers the book-value-per-share override. Reusing an existing code changes no stored shape. |
| X13 | New investor glossary entries: Why a Result Can Be Unavailable (`unavailable-by-design`), linked from Unavailable and from every explanation; and Not Supported for This Filing Basis (`reason-unsupported-mapping`), which `unsupported_mapping` now names instead of Debt Not Visible. |
| X14 | This record; a dated note under A.20 that issue 293 moved from CAN.1 to this slice, with C18's order unchanged; the per-test explanations issue filed and placed after this slice. |
| X15 | After merge, one desktop issue: re-vendor, and show the explanation under the reason with its term help; it may be combined with the desktop's re-vendor to API.23 if that has not started. |
```

## Change log

- 2026-11-28: the record is A.24, not A.23, because A.23 went to the served-guides record (issue 310) after the decision list was drafted (implementer escalation, step 1).
- 2026-11-28: allowed files gain one existing test that pinned the IFRS equity answer as empty, which X12 changes to `UnsupportedMappingError` (implementer escalation, step 3).
- 2026-11-28: allowed files gain `tests/_strategy_roles.py`, for the new `explanations` role at rank 2 (above the analyzer-level files it imports, below the presenter), which the import-layering test requires (implementer escalation, step 6).
- 2026-11-28: `explanation_case` takes the stored fields as keyword arguments, or the strategy's result type, instead of one analysis object, because the presenters import it (implementer note, step 6).
- 2026-11-28: Two code-level found texts reworded and a doubled period avoided after review; two test files added to allowed files.
- 2026-11-28: US GAAP and IFRS glossary entries added at the owner's request during PR review.
