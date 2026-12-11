# Decision list for Step 3.5.4a — Altman Z-Score

This is the decision list asked for in issue #391.

Scope is only 3.5.4a (Altman). 3.5.4b (accrual ratio) is separate and not covered here.

I am not writing code or a full slice plan. Just the open items with a recommended answer for each so the maintainer can approve or change them.

---

## 1. Working capital

Shared definitions already have a net working capital for invested capital, but that one takes cash out. Altman's X1 is the normal current assets minus current liabilities.

**Recommendation:** use current assets − current liabilities. Do not reuse the invested-capital version. If either current assets or current liabilities is missing, the score is unavailable.

## 2. Book equity basis for Z″

There seem to be two equity numbers around: parent stockholders' equity, and total equity that includes noncontrolling interest (the one used when deriving total liabilities).

**Recommendation:** use the equity that includes noncontrolling interest so it lines up with the liabilities side. Call it out in the result / docs so it is not a surprise.

## 3. Unknown or missing SIC

Shared definitions already say a sector-gated strategy should report unavailable (with a reason) when the industry class is unknown.

**Recommendation:** follow that. Do not pick a default model (Z or Z″) when SIC is missing. Just return unavailable with a clear reason code.

## 4. Z″ coefficients and constant

The strategy specification says there is no constant term. I did not find a different published source that adds one for the four-variable public-firm Z″.

**Recommendation:** keep the published coefficients with no constant. Write the exact source (and any rounding) into FINANCE_MATH.md / the strategy guide so the numbers are fixed.

## 5. Headline cells

Slice inputs already name score, zone and model.

**Recommendation:** stick to those three for the headline / side-by-side table. Component ratios can stay in the detailed document if needed.

## 6. Partial results

Contract says no component is imputed. Beneish was also treated as all-or-nothing because it is one equation.

**Recommendation:** no partial score. Any missing required input → input_unavailable. (Piotroski is different because it is a count of independent tests.)

## 7. Fixture filers

Need at least:

- one manufacturer (classic Z)
- one non-manufacturer non-financial (Z″)
- one utility
- one financial (must come back not_applicable)
- one with unknown / missing SIC

**Recommendation:** reuse existing captured SEC fixtures where they already cover the cases. Add only what is missing. Committed fixtures should not contain real Yahoo prices; use a synthetic price if a test needs one, and mark it clearly.

## 8. 3.5.4a vs 3.5.4b split

**Recommendation:** keep the split that is already in the contract. This list is only for 3.5.4a. If working-capital or book-equity needs a small shared-definition change, that can go in its own tiny PR first.

---

Happy to adjust any of these. Once the decisions are settled I understand the next step is the slice plan / spec written by the maintainer (or under the normal workflow), not implementation yet.
