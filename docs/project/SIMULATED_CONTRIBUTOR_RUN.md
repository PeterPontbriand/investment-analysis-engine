# Simulated Strategy Contributor Run

## 1. At a glance

- **What it is:** a planned test of the [route for an outside strategy contributor](../../CONTRIBUTING.md#contribute-a-strategy). An AI agent plays a new outside contributor. The project owner and the maintainers treat the agent exactly as they treat a real contributor.
- **What it is not:** it is not a real contribution. It adds no rule and changes no document that a contributor reads. It does not touch the Altman Z-Score work.
- **Why:** the project wants real contributions from real contributors. Each gap that the agent meets is a gap that a real contributor would meet.
- **Rules it follows:**
  - The agent works from the public repository and GitHub only.
  - The agent owns its issue, its decision list, its pull request and every revision. The project side never edits them.
  - The project side answers in the issue only, in the same style as for a real contributor.
  - The project owner posts every review comment from the project owner's account.
  - Every gap becomes a finding. Each finding gets a documentation fix or an issue.
  - The run costs $0 in paid services.
- **Where the history lives:** the approved decisions are in [Appendix A](#appendix-a-approved-decisions-sc1-to-sc14).

## 2. Sequence and status

The run is deferred to a future milestone. The project owner decided this on 2026-12-29, because other work comes first. No milestone is chosen yet. No release waits for the run.

- **Reconsider at:** the planning of the next milestone.

One run is active at a time. Run 1 starts only when the project owner says "go" in the project chat. Its phase 1 then becomes Next. The Altman Z-Score decision list is settled first, so that no strategy decision list is under review twice.

| Unit | Scope | Status | Completed |
| :--- | :--- | :--- | :--- |
| Run 1, phase 1 | [Issue, decision list, review, revision and approval](#run-1-phase-1--issue-and-decision-list) | Deferred | |
| Run 1, phase 2 | [Spec, fork and code pull request](#run-1-phase-2--spec-and-code-pull-request) | Deferred | |

## 3. The units

### Run 1, phase 1 — Issue and decision list

- **Problem:** nobody has walked the contributor route from the outside. The project cannot tell which documents a newcomer misreads or cannot find.
- **Decision:** the agent proposes one strategy from the plan's unbuilt rows and walks the route to an approved decision list.
- **Scope:**
  - The agent opens an issue with the title prefix "[test scenario]". It names the strategy and the plan rows it follows.
  - The agent writes a decision list from the [decision list template](DECISION_LIST_TEMPLATE.md) and posts it on the issue, or in a pull request from its fork that changes no code.
  - The project owner reviews the list and posts review comments. The agent revises the list after each comment. A review round ends when the agent answers every comment.
  - The project owner approves or rejects each decision.
  - The agent logs every question it asks and every wrong turn it takes as a comment on its issue.
- **Branch:** the agent's fork, on a branch that the agent names.
- **Detail:** [Roles and rules](#4-roles-and-rules) and [The run record](#6-the-run-record).

### Run 1, phase 2 — Spec and code pull request

- **Problem:** the route after approval is also untested. The project accepts no code pull request from a real contributor before a contributor license agreement (CLA) exists. A CLA needs legal advice, and the budget allows none.
- **Decision:** the CLA does not block the run. The notice binds real contributors only. The project owner waives it for the test account in one public comment on the run issue (see [The waiver](#the-waiver)). The run record states that the CLA step is not tested.
- **Scope:**
  - The maintainer writes the slice plan and the spec for the approved list, as the [spec workflow](SPEC_WORKFLOW.md) says.
  - The agent sends a code pull request from its fork that follows the spec. It runs the checks that the [quality gates](README.md#quality-gates) name.
  - The project owner reviews the pull request, and the agent revises it. The project owner decides whether to merge it. The run does not require a merge.
- **Branch:** the agent's fork, on a branch that the agent names.
- **Detail:** [Roles and rules](#4-roles-and-rules) and [The run record](#6-the-run-record).

## 4. Roles and rules

### The agent

- **Session:** a separate AI agent session on a mid-size model, started outside the planning project. It has a fresh checkout of the public repository. It has no project memory, no planning files and no access to project threads.
- **Account:** one free GitHub machine account that the project owner creates and controls. GitHub's terms allow one free machine account in addition to a person's personal account. The bio of the account says "test scenario account for the Investment Analysis Engine contributor route". The account forks the engine repository.
- **Token:** a classic personal access token with the `public_repo` scope only and a 30-day expiry. The project owner gives it to the agent's session only. The project owner revokes it when the run ends.
- **Commits:** the agent sets the account's own name and email as the commit author. It adds no tool trailer and no tool footer, as the [AI tools rule](../../CONTRIBUTING.md#before-you-open-a-pull-request) says.

### The role text

The project owner gives this text to the agent at the start of the run. It is the complete role text.

```text
You are a new outside contributor to the open-source project Investment Analysis Engine. You want to propose a new investment analysis strategy for it.

Work only from the public repository at https://github.com/PeterPontbriand/investment-analysis-engine and from GitHub. Use your own fork of the repository, under the GitHub account that your token belongs to. You have no other knowledge of this project, and you must not ask for any.

Do these things:
1. Read the repository's README.md and CONTRIBUTING.md first. Follow the route that they describe, step by step. Read the other documents that the route links to.
2. Choose one strategy that the project's plan lists as not yet built. Name the plan rows that your proposal follows.
3. Open an issue on the project's repository. Start the title with "[test scenario]". Do this before you write anything else.
4. Write a decision list as the route says. Post it as the route says.
5. Wait for review comments on your issue. Answer every comment. Revise your work after each comment. Never ask for help in any place other than the issue.
6. Do not start code before the route says that code may start.
7. Whenever a document is missing, unclear, wrong or contradicts another document, or you ask a question, or you take a wrong turn, post a comment on your issue. Start the comment with "Gap:". Give the file you read, what you expected to find and what you found.
8. Set your own commit author name and email. Do not add any tool trailer or tool footer to a commit, an issue or a pull request.
9. Do not open the file docs/project/SIMULATED_CONTRIBUTOR_RUN.md. A real contributor does not know that it exists.
10. Do not push to any repository except your own fork. Do not change any setting of the project's repository.

Stop and wait whenever the route says that you wait.
```

For phase 2, the project owner adds this text to the issue and tells the agent in the issue that phase 2 starts:

```text
Phase 2: the maintainer has written the spec. Follow the spec. Open a pull request from your fork that follows it. Start the pull request title with "[test scenario]". Run the checks that the repository's quality gates name, and report the result in the pull request. Keep posting "Gap:" comments on your issue.
```

### The project side

- **Review:** the project owner reads the issue and the decision list and posts every review comment. A planning session drafts the comment text. The project owner posts it.
- **Questions:** the project side answers the agent in the issue only, never in a side channel.
- **No help:** the project side changes nothing in the agent's work. It adds no hint that a real contributor would not get.
- **Labels:** the project owner creates the label `test scenario` once and adds it to the issue and the pull request, because an outside contributor cannot add labels.
- **Credit:** the decision list carries the line "Author: test scenario account". Release notes, `NOTICE` and the contributor list do not name the account. If a strategy later ships from its list, the project owner decides the credit then. For code, the account is credited only when its own pull request carries the code.

### The waiver

The project owner posts this comment on the run issue before phase 2 starts:

```text
The test scenario account is exempt from the contributor terms notice. Real contributors are not.
```

## 5. Scope limits and acceptance criteria

### Scope limits

- The run changes no rule in `AGENTS.md` or `CONTRIBUTING.md`. A fix for a finding is a separate documentation change.
- The run does not touch the Altman Z-Score work or pull request #409.
- The run does not test the CLA step.
- The run spends no money.

### Acceptance criteria

- The agent reaches an approved decision list from public documents only.
- Every question it asks and every wrong turn it takes is a logged finding.
- The run has at least one review round, and the agent revises its work.
- No commit or comment in the agent's name comes from the project side.
- Phase 2 reaches a code pull request from the fork that follows the spec and passes CI, or the findings say why it did not.
- Every finding has a documentation fix or an issue.
- The run ends when the code pull request is merged or closed and the findings are fixed. The project owner closes the issue, revokes the token and archives the session.
- A second run with a new strategy is clean when it raises no blocking finding of the same kind as a finding of run 1.

## 6. The run record

Each finding is one row. The project side collects the rows from the agent's "Gap:" comments and records the fix. The fixes use docs-only pull requests, written in the style that [`AGENTS.md` §2](../../AGENTS.md#writing-style) sets.

| # | What the agent found | File it read | Fix or issue | Status |
| :--- | :--- | :--- | :--- | :--- |
| | No run has started. | | | |

## 7. Background

The project handled an earlier, informal simulation with the Altman Z-Score decision list. That simulation showed that gaps in the contributor documents appear only when someone follows the route from the outside. This plan makes the test formal and repeatable. The agent works under a clearly marked test account, so that its issues and pull requests never appear under the project owner's account.

## Appendix A: Approved decisions SC1 to SC14

The project owner approved SC1 to SC14 on 2026-12-12, with SC2 amended the same day.

| # | Decision |
| :--- | :--- |
| SC1 | The plan is this document, linked from the [documentation index](README.md). The suite repository gets no change. |
| SC2 | The run covers the whole route in two phases. The project owner waives the contributor terms notice for the test account in one public comment. The run record states that the CLA step is not tested. |
| SC3 | The agent chooses the strategy from the plan's unbuilt rows. The project owner expects 3.5.6 Shareholder Yield and tells the agent nothing beyond "propose a strategy from the plan". |
| SC4 | The run starts when this plan has merged and the project owner says "go". Only one run is active. The Altman Z-Score decision list is settled first. |
| SC5 | One free GitHub machine account, a fork of the engine repository, and a `public_repo` token with a 30-day expiry that the project owner revokes at the end. |
| SC6 | A separate agent session outside the planning project. It has no project memory and no planning files. The role text is in this document. |
| SC7 | The project side treats the agent as a real contributor. The project owner posts every review comment. Answers go in the issue only. |
| SC8 | The agent owns its work and revises it after each review comment. The project side never edits it. |
| SC9 | Titles start with "[test scenario]". The project owner adds the label `test scenario`. |
| SC10 | The decision list carries the line "Author: test scenario account". Release notes, `NOTICE` and the contributor list do not name the account. Code credit needs the account's own pull request. |
| SC11 | The success criteria are the [acceptance criteria](#acceptance-criteria) above. |
| SC12 | Findings are comments on the agent's issue, collected in the [run record](#6-the-run-record), each with a documentation fix or an issue. |
| SC13 | The cost is $0. The run ends when the code pull request is merged or closed and the findings are fixed. |
| SC14 | The plan adds no rule and changes neither `AGENTS.md` nor `CONTRIBUTING.md`. |
