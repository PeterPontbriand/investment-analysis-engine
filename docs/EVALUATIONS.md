# Evaluations & Golden Suite

This guide explains the reproducible benchmark, its scoring and fixture-maintenance rules.

Implementation sequence and status live in the [slice plan](project/milestones/v0.2/step-2.5/STEP_2_5_GOLDEN_SUITE_SLICE_PLAN.md#sequence-and-status).

## 1. Purpose

The Golden Suite is the project's reproducible benchmark for the approved v0.2 analytical strategies:

- Momentum;
- Graham Number;
- Graham Growth Value; and
- Free Cash Flow & Earnings Growth.

It evaluates deterministic financial behavior only: the engine has no interaction with language models, so the suite never measures how a model chooses a strategy. It is an evaluation system, not a production data store, production cache, or investor-facing Analysis Run library.

Step 2.5 implementation lives under `investment_analysis_engine/evaluation/`. The package consumes the existing strategy, market-data, financial-fact, provenance, resolution, and tool-dispatch boundaries. It must not create a parallel strategy framework or force heterogeneous strategy results into one production result model.

## 2. Implementation boundaries

The tracked `investment_analysis_engine/evaluation/` package now contains typed Golden cases and expectation models, independently reviewed expected-value evidence, numerical and status evaluators, aggregate result/report models, deterministic fixture composition, an evaluator self-test, and a deterministic runner. Existing deterministic market-data, Graham financial-fact, annual FCF financial-fact providers and the captured SEC statement documents served to the real SEC adapter live in `investment_analysis_engine/evaluation/fixtures/` without becoming production cache data.

Fixture composition is strategy-owned and strategy-neutral at the entry point. A case selects fixtures only by identifier, and each identifier is defined once, in the fixture module of the evidence it names (`investment_analysis_engine/evaluation/fixtures/market_data.py`, `graham.py`, `fcf_earnings_growth.py`, `instrument_profiles.py`, `sec_edgar_fpi.py` and `sec_edgar_statements.py`). The generic `investment_analysis_engine/evaluation/composition.py` validates the execution clock and the case's identifiers, builds the cross-strategy context in `investment_analysis_engine/evaluation/fixture_context.py` (the selected identifiers, the clock and the frozen SEC foreign-private-issuer provider), and asks the evaluation tier for each declared strategy's dependency class and fixture requirement. Each tier entry also declares the identifiers its composition understands, and the supported set is derived from the entries, so an identifier no declared strategy understands is rejected. The tier is the closed tuple `EVALUATION_STRATEGIES` in `investment_analysis_engine/evaluation/strategy_fixtures.py`. Each strategy states its own fixture composition and requirement in its package's `evaluation.py`; the two Graham strategies share `investment_analysis_engine/strategies/_graham/evaluation.py` for the provider, precedence cache and provider identity they read from one case. The tier pairs each entry with the strategy's core bundle by dependency type, so a composition that builds another strategy's dependency class fails type checking. A requirement names the fixtures its tool needs, its error label, and whether affirmative ETF profile evidence for the exact ticker satisfies it. A declared tool with no tier entry fails closed with `UndeclaredStrategyError`, naming the tool; a case that selects none of the fixtures its tool requires fails with `FixtureCompositionError`.

Production strategy handlers are registered outside the evaluation and test packages through `register_analysis_tools(...)` in `investment_analysis_engine/tool_dispatch/analysis_tools.py`. The explicit tool names are `analyze_momentum`, `analyze_graham_number`, `analyze_graham_growth_value`, `analyze_fcf_earnings_growth`, and `analyze_piotroski`, declared once as the `ToolName` enum in `investment_analysis_engine/tool_dispatch/tool_names.py`. Their Pydantic argument models subclass `AnalysisToolArguments` (`investment_analysis_engine/tool_dispatch/analysis_tool_arguments.py`), live in each strategy's `tool.py` under `investment_analysis_engine/strategies/` beside that strategy's dependency class and handler, and are bound to their tool by the strategy descriptors in `investment_analysis_engine/strategy_wiring.py`. Evaluation reads the argument-model-to-tool routing and each result's status from those descriptors, so the runner and the production commands cannot disagree about which tool a set of arguments belongs to. `register_analysis_tools(...)` attaches an injected mapping of dependency-injected handlers to the existing `AsyncToolDispatcher`; the same seam accepts production adapters or deterministic fixture-backed analyzers and resolvers. Each handler preserves its strategy's native typed result rather than introducing a generic strategy-result model, and a result of a type no strategy declares is reported as a result-contract failure.

The current versioned deterministic suite contains twenty-eight stable case IDs across Momentum, the Graham Number and Graham Growth Value strategies, Graham resolution, FCF/Earnings Growth, the Piotroski F-Score, the Altman Z-Score, Market beta, and the reviewed SEC FPI/IFRS boundaries. The approved fifteen-case `h1-v2` suite remains historical benchmark evidence; Step 2.5A Slice D deliberately advanced the suite and fixture set to `h1-v3` by adding four cases without rewriting earlier case IDs or fixtures. IR.2.2 advanced the suite version again, to `h1-v4`: removing the separate Graham-method-selection report category changed what a report contains, even though the nineteen case IDs and fixture set were unchanged — the fixture-set version stayed `step-2.5-h1-v3`. Removing the unreachable TTM EPS basis advanced the suite to `h1-v5` and the fixture set to `step-2.5-h1-v4`: the Graham Number TTM case (GRN-02) and the fixture provider's TTM fact are gone, so the suite has eighteen cases, and GRG-01 now discriminates the growth method from the Graham Number on the three-year-average EPS. Giving Momentum a result-level status advanced the suite to `h1-v6`: MOM-02 now expects Momentum's `input_unavailable` status for its short history. The case IDs and the fixture set (`step-2.5-h1-v4`) did not change. Adding the Piotroski F-Score advanced the suite to `h1-v7` and the fixture set to `step-2.5-h1-v5`: PIO-01 (Apple, a complete score) and PIO-02 (Monster, a partial score) are composed from the packaged captured SEC documents through the real SEC adapter, so the suite has twenty cases. Removing the model-selection scoring advanced the suite to `h1-v8`: reports no longer carry an execution mode, a model configuration or a strategy-selection component, and each case declares the tool it exercises. The case IDs and the fixture set did not change. Adding the Altman Z-Score advanced the suite to `h1-v10` and the fixture set to `step-2.5-h1-v6`: ALT-01 (Duke Energy, a Z'' score in the distress zone), ALT-02 (SAP, an IFRS filer in the safe zone) and ALT-03 (Prologis, a financial issuer that is not applicable) are composed from the packaged captured SEC documents, so the suite has twenty-three cases. Adding Market beta advanced the suite to `h1-v11` and the fixture set to `step-2.5-h1-v7`: BETA-01 (a beta known exactly), BETA-02 (a noisy series), BETA-03 (a Canadian-dollar series converted with synthetic rates), BETA-04 (a broken month chain) and BETA-05 (too few months) read synthetic price histories, so the suite has twenty-eight cases.

Its evidence, mappings, implementation decisions, and review record are in the [P1 Instrument Applicability Mapping Record](project/milestones/v0.2/step-2.5/STEP_2_5_P1_INSTRUMENT_APPLICABILITY_MAPPING_RECORD.md). A known ETF remains applicable to Momentum but is `not_applicable` to both the Graham Number and Graham Growth Value strategies and the existing company-level FCF Growth strategy. Unknown kind remains fail-open; it is never guessed from missing facts, a ticker, or a name.

P1 does not add persistence or another strategy. Durable profiles and ETF aggregation are separate production capabilities; benchmark extensions must preserve existing case definitions and fixture independence.

The CLI runs the suite through `ian evaluate`, with explicit report-file handling and exit semantics. [Verification evidence](project/milestones/v0.2/step-2.5/STEP_2_5_CLOSEOUT_RECORD.md) records the deterministic results.

The suite once also had an optional mode that ran a local language model through the same dispatch path and scored its strategy and tool selection. It was removed on 2026-12-06 (suite version `h1-v8`) when the engine stopped interacting with models; its code is kept at the tag [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot) and in the [Investment Analysis Assistant repository](https://github.com/PeterPontbriand/investment-analysis-assistant/tree/main/reference/ian-loop).

## 3. Execution

The suite runs one way. It validates fixture loading, shared data contracts, strategy calculations, expected numerical values, evaluator behavior, aggregation, and report serialization, through the production tool dispatcher and without calling a model or a live market-data provider. This is the headless CI boundary.

## 4. Evaluation components

Reports distinguish:

- deterministic numerical correctness;
- fixture/data failures;
- other execution failures; and
- overall case pass/fail.

Expected native domain outcomes are benchmark results, not exceptions to the
benchmark. A case designed to prove `input_unavailable` or `not_applicable`
passes only when the exact expected status and material reason/availability
contract is observed. The same observed status is a classified failure when the
case expected success. Correct non-success domain outcomes must not be converted
automatically into fixture or execution failures.

Component denominators include only cases for which the component is actually measurable and applicable. A `not_applicable` outcome, such as numerical correctness for a case that defines no numerical expectations, is not silently converted to pass or fail.

The aggregate pass rate is the number of executed cases satisfying all required case-level criteria divided by the total number of executed benchmark cases. The milestone's ≥90% target is a measurement target and must not be used to weaken expectations, remove useful failing cases, or tune the benchmark instrument until cases pass.

## 5. Golden cases and fixtures

Every Golden Case is typed and identifies its case ID, description, task, the tool it exercises, fixture IDs, expected deterministic outputs and tolerances, expected domain outcomes, and optional tags.

Golden fixtures are tracked, deterministic, reviewable benchmark evidence. They must:

- use the shared market-data and financial-fact contracts;
- include only evidence required by their cases;
- retain relevant provider, source, retrieval, period, currency, timezone/date, transformation, schema-version, and reference metadata;
- fail explicitly when requested evidence is absent;
- never fall back to a live provider or mutable production cache;
- remain independent of SQLite and later production persistence; and
- preserve explicit `as_of` boundaries wherever dates affect eligibility.

Instrument-profile fixtures retain the normalized kind, raw provider classification, provider identity, and resolution timestamp required to audit applicability. A deterministic known-ETF case must obtain ETF status from that fixture evidence; absence of company facts alone is not ETF evidence.

Reviewed cases live in `investment_analysis_engine/evaluation/cases/`, one module per strategy package (`momentum`, `graham_number`, `graham_growth`, `fcf_growth`, `piotroski` and `altman`). Each module lists every case it defines and exposes the reviewed production arguments of each case, keyed by case ID and built with its own strategy's arguments model, so the module is the one place that names that strategy's tool role. `investment_analysis_engine/evaluation/catalog.py` fixes the order of the cases and the suite and fixture-set versions, imports each case and table from its module (the `investment_analysis_engine/evaluation/cases/` package initializer is empty) and looks the arguments up in those tables; a case ID with no reviewed arguments fails closed. Cases for the SEC foreign-private-issuer boundaries sit with the strategy they exercise.

Benchmark fixture implementations belong to the importable `investment_analysis_engine/evaluation/fixtures/` boundary rather than under `tests/`. Test modules may construct additional small fakes, but the runtime evaluation package must not import test code. The extracted deterministic providers preserve the approved provider-neutral contracts and remain separate from production cache data.

Expected numerical values are benchmark contract data. They must be verified using transparent reference calculations, a separate reference implementation, or sufficiently simple manual calculations. Production functions under test must never generate their own expected values. Tolerances are case-appropriate absolute and/or relative tolerances rather than one universal constant.

## 6. Benchmark composition

The original corrected fifteen-case set includes Momentum success and boundary behavior; the default and TTM Graham Number variants (the TTM variant was later removed with the TTM EPS basis); Graham Number `not_applicable`, growth-value, missing-price, and input-resolution behavior; FCF/Earnings Growth success, nonmeaningful growth, period alignment, and historical `as_of` behavior; and the three additional ETF routes below.

The Gate M review established that one Graham-only ETF case did not prove the
cross-strategy applicability contract. Slice H added three cases against the same
reviewed ETF profile boundary: Momentum remains applicable, while Graham growth
value and company-level FCF Growth return their native `not_applicable` outcomes.
Together with the existing Graham Number case, the scenario covers all four
routes without treating the ticker as invalid or substituting an aggregate ETF
strategy.

The current `h1-v11` suite contains twenty-eight cases (fixture set `step-2.5-h1-v7`). Its four Step 2.5A additions
cover a US-GAAP `20-F` success, an exact IFRS duration-fact success, an exact
IFRS CapEx-concept negative, and a security-unit negative. Further expansion remains
review-driven, not automatic; each addition must version the suite/fixture set
and document the failure mode or signal it contributes.

## 7. Reporting

The machine-readable report contains:

- `suite_id`, `suite_version`, and `fixture_set_version` identities;
- a timezone-aware `executed_at`;
- the `required_component_kinds`;
- case totals, executed/passed/failed/skipped counts, and `overall_pass_rate`;
- one metric for every component, including measured/applicable denominators;
- ordered per-case results, component evidence, and classified failure reasons; and
- a `run_id` that identifies the run.

Generated reports are local execution artifacts unless a separately reviewed sanitized result record is intentionally added. Secrets, API keys and raw operational logs must never be committed.

## 8. Evaluator self-test

The evaluator includes a regression test proving that an intentionally incorrect observed result is detected. The synthetic incorrect result is test input, not a normal benchmark case, and remains outside the benchmark denominator so a correctly detected failure does not make CI fail.

## 9. CLI and CI contract

Run the complete deterministic suite through the normal project workflow:

```bash
uv run ian evaluate --report artifacts/evaluations/deterministic.json
```

Run one named case by stable ID:

```bash
uv run ian evaluate --case GRN-01 --report artifacts/evaluations/grn-01.json
```

Case matching is case-insensitive, but reports always retain the canonical ID. The full reviewed catalog is used when `--case` is omitted. The report destination is mandatory. Parent directories are created as needed, and an existing report is protected unless replacement is explicit:

```bash
uv run ian evaluate --report artifacts/evaluations/deterministic.json --overwrite
```

Process status has operator and CI meaning:

- `0` — every requested case execution passed its required criteria;
- `1` — at least one requested case failed or was skipped, the runner failed, or the report could not be written; and
- `2` — invalid CLI usage, such as an unknown option, an unknown case, or an existing report without `--overwrite`.

The JSON report is still written when evaluation completes with benchmark failures, allowing CI and reviewers to inspect the evidence behind status `1`. The suite needs no network, so it is the headless CI boundary.

### Interpreting failures

Read the case's `failure_reasons` together with its component results:

- `numerical_correctness` failures indicate deterministic observed values fell outside the case's reviewed tolerances;
- `fixture_status` failures indicate required benchmark evidence could not be composed or supplied; and
- `execution_status` failures indicate a production tool or an expected native domain outcome did not complete as required.

`not_applicable` and `not_measured` are explicit component outcomes, not hidden passes. A case can pass with them only when the case contract makes that outcome legitimate.

## 10. Maintenance rules

- Add or change a case only with a documented reason and independently verified expectations.
- Preserve stable case IDs once results have been recorded.
- Version material case-schema, fixture-set, evaluator, and report-contract changes deliberately.
- Do not silently refresh fixture evidence or replace historical values with current provider data.
- Do not remove a useful failing case merely to improve a reported score.
- Run the complete repository quality gate when changing benchmark behavior.

When a case or fixture genuinely needs maintenance:

1. document the concrete failure mode or new signal the case contributes;
2. preserve an existing case ID, or assign a new stable ID rather than repurposing an old one;
3. update only tracked fixtures under `investment_analysis_engine/evaluation/fixtures/`, retaining provenance and point-in-time boundaries;
4. establish changed expected values independently of the production calculator under test;
5. version material case, fixture-set, evaluator, or report-contract changes deliberately;
6. add focused deterministic tests, then run and review the full deterministic report; and
7. keep generated reports local unless a separate review explicitly approves a sanitized measured-result record.

Never refresh a fixture merely because current provider data differs, copy production cache contents into the benchmark, or remove a useful failure to improve the aggregate score.
