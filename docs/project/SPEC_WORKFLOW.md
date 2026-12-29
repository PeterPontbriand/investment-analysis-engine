# Spec Workflow

How a unit of work goes from an approved decision list to a merged pull request through a spec committed on the
unit's branch, instead of a prompt pasted into the implementer's session. The workflow is adopted for every unit in
both repositories ([A.21](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a21-spec-workflow-pilot-on-355-2026-11-18),
[A.22](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a22-spec-workflow-widened-and-ci-as-the-full-check-2026-11-23),
[A.26](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a26-spec-workflow-adopted-with-usage-rules-2026-11-28));
[§7](#7-outcome) records the outcome.

## 1. At a glance

- **What it is:** one Markdown spec per unit of work, written from the [spec template](SPEC_TEMPLATE.md) and committed
  on the unit's branch before implementation starts. The implementer is given the spec's path and nothing else. The
  spec author and the implementer settle questions and review findings between themselves, through the spec.
- **What it is not:** a replacement for plans. The plan that owns the unit still owns its decisions, file inventories
  and records; the spec links to them and adds what a handoff needs. There is no separate analysis document, no
  baton or loop-state file and no automation outside the repository's own gate and CI ([§8](#8-left-out)).
- **Rules it follows:**
  - A spec is complete when it is committed: no placeholder, no open question, no template guidance left in it.
  - The spec is corrected first whenever reality differs from it ([§4](#4-when-reality-differs-from-the-spec)).
  - The implementer escalates by the table in [`AGENTS.md` §11](../../AGENTS.md#escalation-in-a-spec-driven-unit).
  - The project owner approves every decision list, which also approves opening the unit's pull request once the
    spec author's review is clean, and merges every pull request
    ([`AGENTS.md` §11](../../AGENTS.md#11-user-approval-gates)).
  - A spec links to the decision list and the records instead of restating them, and aims for under 15 KB. The target
    is not checked by a script; a longer spec says why in one line.
- **Where it applies:** every unit in both repositories. The desktop repository receives the same documents in its
  own pull request.

## 2. Roles

| Role | Who | What they do |
| :--- | :--- | :--- |
| Project owner | The repository owner | Approves or amends each decision list; answers escalations that would change a decision, scope, a dependency or anything that cannot be undone; approving a decision list also approves opening the unit's pull request after a clean review; is told a pull request is ready to merge once its CI is green; merges |
| Spec author | The agent that drafts the decision list and reviews the work (currently Opus; a documentation-only or mechanical unit's review may be done by Sonnet) | Writes the spec (and the slice plan, when the unit needs one); answers the implementer's questions within the approved decisions; approves spec corrections and added allowed files; reviews; escalates to the project owner what the approved decisions do not settle |
| Implementer | A coding agent (currently Sonnet 5.5 in Claude Code) on the project owner's development machine, started by the spec author through Remote Control in the owner's checkout; the owner's machine stays on while a unit runs | Implements the spec within its allowed files; runs the slice check; reports; opens the unit's pull request after a clean review; escalates by the table in [`AGENTS.md` §11](../../AGENTS.md#escalation-in-a-spec-driven-unit) |

An outside contributor is not one of these roles. An outside contributor who proposes a strategy writes the decision list only, as [Contributing](../../CONTRIBUTING.md#contribute-a-strategy) says. The spec author writes the slice plan and the spec for the approved list, and the implementer role stays as the table defines it. The rule "one implementer runs per repository at a time" ([§3](#3-the-flow), Batching) applies unchanged. A contributor who later wants to write specs or code negotiates that with the project owner at that time. No file gives that right in advance.

## 3. The flow

1. **Decision list.** The spec author lists the unit's open decisions, each with a recommendation, in one list per
   slice that covers all its sub-slices. The project owner approves or amends them; approving the list also approves
   opening the unit's pull request once the spec author's review is clean. The approved decisions are recorded with
   their identifiers in the decision appendix of the plan that owns the unit, as before.
2. **Spec.** The spec author copies the [spec template](SPEC_TEMPLATE.md) to `specs/<unit>.md` in the folder of the
   plan that owns the unit (for 3.5.5a: `docs/project/milestones/v0.2/step-3.5/specs/3.5.5a.md`), fills every
   section, linking to the decision list and the records instead of restating them (the target is under 15 KB, not
   checked by a script; a longer spec says why in one line), and writes it into the owner's checkout; the implementer commits it as the first commit of the unit's
   branch, named as the owning plan says. All GitHub writes happen on the owner's machine under the owner's identity.
   When the unit's slice plan does not exist yet, the first spec's steps write it, as 3.5.3a did.
3. **Implementation.** The implementer checks out the branch and implements the spec's steps in order, changing only
   its allowed files. It runs the slice check after each step that changes Python source, tests or a file the gate's
   tooling parses or executes, enforced by the Stop hook, and runs no full gate before pushing
   ([§6](#6-the-quality-gate-in-the-flow)). It escalates instead of improvising.
4. **Behaviour first.** Before review, the implementer reports what the spec's Report section asks for: at least the
   commit hash, the diff stat against `main`, the last slice-check result, the result of each
   acceptance check and smoke check, and every escalation with the table row that triggered it.
5. **Review.** The spec author reviews in this order: behaviour (the gate output, CI, the smoke checks), then
   architecture and the [architectural invariants](ARCHITECTURE.md#2-architectural-invariants), then logic and
   financial correctness, then scope (only allowed files changed, nothing beyond the spec). Each finding is tagged
   **spec change** or **code fix**. A spec change is committed to the spec before the code changes. A small defect is
   fixed in the branch before the pull request opens, or filed as an issue that the spec's PR text names; it is never
   left as a note. Review repeats until no finding remains.
6. **Pull request.** The spec's PR text is the pull request's title and description; it names every issue the change
   resolves with `Closes #N`. After a clean review the implementer opens the pull request with that text, the spec
   author watches CI and sends fixes, and the project owner gets one message that it is ready to merge once its CI is
   green, then merges it. The merged spec stays in the repository as the record of what was built. The unit's work
   ends at merge: the next unit starts fresh from a short handoff note, the spec's Handoff section (filled by the spec
   author before the pull request opens) and the owning plan's sequence table.

**Fast lane.** A change with no decision in it (fixing a red `main`, fixing or quarantining a flaky test, a small
defect found after merge, a documentation correction) skips the decision list. The spec author writes a short spec and
the flow continues from step 2. A fast-lane change that turns out to need a decision goes to the project owner.

**Batching.** While a pull request waits for merge, the spec author may draft the next unit's decision list. One
implementer runs per repository at a time; one engine unit and one desktop unit may run at once. Small wording and
documentation fixes are batched into one spec and one pull request.

## 4. When reality differs from the spec

The implementer never settles a difference in code. When a step cannot be done as written, because the spec is
ambiguous, misses a decision, or contradicts the code, its plan or another current document, the implementer stops
that step and escalates to the spec author. The spec author corrects the spec, adds a dated line to its change log,
commits, and tells the implementer to continue. The spec author approves spec corrections and added allowed files. A
change to a decision, a stored format, a dependency or the API contract goes to the project owner first, and the
owning plan's decision record is updated with it.

## 5. Escalation

The escalation table is in [`AGENTS.md` §11](../../AGENTS.md#escalation-in-a-spec-driven-unit), the one place it is
written. Every spec's Norms and safeguards section links to it rather than restating it, and adds any escalation that
is particular to the unit.

## 6. The quality gate in the flow

Three tiers, each owning one question:

- **Inner loop: the slice check.** The wrapper with `-Slice` / `--slice` ([`AGENTS.md` §7 and §10](../../AGENTS.md#7-tdd-verification--coverage)),
  after each spec step that changes Python source, tests or a file the gate's tooling parses or executes. A
  documentation-only step runs the documentation checks that [Quality gates](README.md#quality-gates) names. For the
  implementer, `scripts/agent_stop_hook.py`, run by the Stop hook in `.claude/settings.json`, does this whenever a
  turn ends with files changed since the last passing run: it runs the documentation checks for a documentation-only
  change and the slice check otherwise, sends any failure back to the implementer, never loops (it does not run on the
  turn end that follows its own failure report, so the next turn end checks the fix), and stops the implementer on
  issue #116 evidence.
- **Pull-request CI: the full check.** Ubuntu, Python 3.12 and 3.14, with coverage and the `slow` tests. No full gate
  runs locally before the push; the wrapper with no mode option is for reproducing a CI failure, or when the project
  owner or a spec asks for it.
- **After merge: every version and operating system.** Python 3.12 to 3.14 on Windows and Linux. A failure opens
  or updates the `main-red` issue and is fixed first, in the fast lane. macOS is a preview platform: its checks run in a
  separate advisory workflow, are not required, and never hold a merge or a release. The extra-interpreter pass is used only to
  reproduce a version-specific CI failure.

<a id="7-pilot"></a>

## 7. Outcome

The workflow was adopted on 2026-11-28 with six usage rules, U1 to U6 ([A.26](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a26-spec-workflow-adopted-with-usage-rules-2026-11-28)).
The pilot's measures are no longer reported.

## 8. Left out

| Left out | Why |
| :--- | :--- |
| Separate analysis documents, design canvases, generated user stories and generated test prompts | Decision lists and slice plans already cover them; they serve team auditing and would cost time here |
| Custom slash commands for the workflow | The spec path is the whole instruction |
| A baton or loop-state file between agents | The spec author and the implementer message each other directly, and the spec carries the lasting record |
| Orchestration through GitHub Actions | One unit runs at a time per repository, and the project owner approves each pull request; the `main-red` report is not orchestration |
| Separate worktrees per agent | One unit runs at a time on one branch |
