# Changelog

OpenSDLC follows [Semantic Versioning](https://semver.org). Until 1.0, a minor version can change how a stage behaves; read the notes before you move your pin.

## Unreleased

### Changed

- **No agent holds a write token any more, `@claude` included.** Its workflow is now three jobs: one checks who asked and where, a read-only one runs the agent, and one checks the patch and pushes it. What changes for you:
  - It answers only people who can write to the repository. It leaves pull requests from forks alone, as before.
  - It pushes as OpenSDLC's own identity, the App or `OPENSDLC_PR_TOKEN`. The Claude GitHub App is no longer used, so you can uninstall it if nothing else needs it.
  - The patch check applies: a change to `.github/`, knowledge, `AGENTS.md` or another path only a person may change is refused, and the reply says so.
  - On an issue it answers and changes nothing. Before, it could push a branch.
  - It may run what `stages.build.allowedTools` names. It no longer reads CI results itself; the CI triage comment is in the conversation it is given.
  - There is one reply at the end in place of a progress comment, and an 👀 on the comment when it is seen.
- **Hard rules become checks where a tool can enforce them.** `adopt` turns a never or always rule about files into a `protected` entry carrying its reason, and one about the code into a lint rule or test, keeping prose for judgement calls. `learn` names the same two checks for a repeated mistake. The template's one shipped rule now gives its reason.
- **A spec says what the change does as seen from outside the code; the plan says how.** The spec loses Implementation Decisions and Testing Decisions. What a user, another system or an attacker could observe goes in Solution as rules, each checked by an acceptance criterion; how the change must be built where an ADR, the platform or an external contract already decides goes in a new Constraints section, cited. Changes proposed to the glossary, an ADR or knowledge become Carried-forward Questions for their owners. The plan gains Design (modules, interfaces, schema, and the seams under test that moved from the spec) and Concerns: a policy cited there needs its owner's approval of the plan, as one cited in a spec does. The reviewer flags a spec that says how the code works. Accepted, implemented and rejected specs and plans keep their sections; `check` requires Constraints on a draft spec and Design and Concerns on a draft plan, so a spec or plan in progress or reopened when you upgrade needs them.
- **OpenSDLC now says which work needs a change folder.** Only a new want does: something the product should do that a person or another system would notice. `changes/README.md` lists where everything else goes: a missing requirement to the change being built, a defect to a failing test, a standing rule to a policy or decision record, and dependency updates, OpenSDLC upgrades, pipeline files, documentation and tooling to a plain pull request. The intent skill sorts a request before it interviews and writes no intent for the rest. The reviewer no longer reports exempt work for having no record. A pull request says why it has none with `Change: none (<reason>)`. When `planMatch.required` is on, that line is a request: `plan-match` accepts it, and `opensdlc/approvals` waits for someone in the new `approvals.rules.no-change` groups, plus its `high` groups when a file is on a `high` risky path. Neither the author nor an agent can approve it, and an approval older than the last edit to the description does not count. When you upgrade, copy `changes/README.md` and `opensdlc-approvals.yml` again and add the `no-change` rule.
- The adoption checklist says to allow `pull_request_target` on a public repository. GitHub blocks it there by default since December 2026, and the checks and approvals workflows run on it.
- **One intent holds one problem.** The intent skill, the claude.ai skill and the template all ask for a single thing a person cannot do today. Given several, the skill agrees which comes first, writes that one, and names the others under Out of scope. The reviewer raises a proposed intent that holds more than one. Copy `changes/README.md` again when you upgrade.
- **The workflows cost about half as much to run on a private repository, with the same checks.** The dependency scan downloads its scanner and verifies its checksum; it used to spend three minutes building it. Jobs that run no agent and need little move to GitHub's 1-core `ubuntu-slim` runner, at a third of the price. On GitHub Enterprise Server, or with your own runners, change that label to one you have. The adoption checklist now asks for an Actions budget.

### Added

- **A plan can no longer choose a lower risk than the paths it changes.** A new `riskyPaths` setting maps globs to the lowest risk a change touching them may have, such as `"app/auth/**": "high"`. `check` fails a draft or accepted plan whose Files that change lists a path above its risk, and `plan-match` applies the same floor to the files the pull request actually changes, so a broad glob in the plan can't hide one. It is empty by default; the adoption checklist asks you to fill it before `stages.build.autoRisk` lists any risk.
- When a plan is accepted at a risk that `stages.build.autoRisk` does not build on its own, the advance workflow says so on the ticket and in the run's summary: a person builds it, with `/opensdlc:build changes/<id>`, and adding the risk to `autoRisk` lets plans at that risk build on their own. Before, the run ended green with nothing due and no word on what happens next.
- The reviewer reads its own earlier findings on the pull request, with the replies, the 👍/👎 and whether their lines changed, from `.opensdlc/out/review-earlier.json`, which `review-history --pr` now writes, and reuses their keys for the same mistake.
- When the reviewer runs again, it resolves its own threads whose finding did not come back, replying with the commit that cleared it. A thread a person has replied to is left for them. Resolving is best effort: if it fails, the review is still published.
- The plan reads the current documentation of every framework, library and service it relies on, starting with the copy its installed package ships, and lists what it read, with anything it could not check, under a new `## Sources` section. The build writes to that documentation, and the reviewer treats a plan that relies on an outside library without naming its sources as a finding. The plan stage can now fetch pages. The template allows the two registries its sandbox already allows, npm and PyPI: set your own package registry and documentation hosts in `stages.plan.allowedTools` as `WebFetch(domain:…)` rules. `check` requires the section on a draft plan, so a plan in progress or reopened when you upgrade needs one; a plan already accepted, implemented or rejected is left as it is.
- A pull request that revises a reopened spec or plan names what it was built on that moved, and the commit that moved each, so the revision can be traced to its reason. `opensdlc moved <id> --kind <kind>` lists the same before the pipeline runs. The stage's pull request job now checks out the history without file contents to find those commits.

### Fixed

- A pull request the pipeline opened no longer keeps the gate's old verdict and questions after a person has settled them. That part of the description sits in a marked block, and `opensdlc accept`, run on the branch, replaces it and removes the `needs-human` label through `gh`. A description you wrote is left alone, and a failed update is reported without stopping the proposal. A drafted plan's pull request is titled `Plan: <id>`, since it proposes acceptance from the start. The build skill updates an open pull request's title and description before it pushes, so the reviewer reads the current ones.
- The reviewer no longer reports `status: accepted` in a proposed intent, spec or plan as a fault. `opensdlc accept` writes it to ask for acceptance, and an approved merge grants it.
- A drafted intent, spec or plan no longer points readers at `.opensdlc/out/escalate.md`, which the pipeline never commits. A headless stage still writes a question for a person there, and now also states it in the artifact itself: in the intent's Open questions, the spec's concern, or the plan where it blocks. `check` fails a draft that cites anything under `.opensdlc/out/`; artifacts already decided are left as they are.
- On a team of one, `opensdlc/approvals` no longer stays red on the owner's own pull request. A requirement whose only possible approver is the pull request's author, such as a document owner or a one-person group, is met by authorship, and the table says so. A group or team with anyone else in it, or whose members cannot be read, still needs an approval.
- A point the author cannot act on, such as a gap only a document's owner can close or a fault in the pipeline itself, is a note in the tally for that person or for OpenSDLC, not a finding against the pull request, and carries no suggested `AGENTS.md` rule. A suggested rule is now only about the repository itself. The tally comment also says plainly when nothing important remains.
- The review tuning report rates the reviewer by whether each finding was acted on, read from whether its lines changed afterwards, and treats a 👍 or 👎 as a person's override. It no longer depends on people remembering to react.
- Editing a pull request's title or description no longer cancels the checks run for its latest push. The edit's own run waits for it and then runs, so `plan-match` still reads the new description.
- A pull request that changes knowledge and, in the same pull request, reopens or re-pins a change it affects now passes `plan-match`. A `plan.md` whose only edits are its status or its pins is not taken as work on that change; marking it implemented, editing its text, or naming the change with `Change: <id>` still is.
- A fresh adoption passes its own static-analysis scan. Dependabot waits 7 days before proposing a new version, as the scan asks. The six findings that are deliberate are silenced where they occur, each with its reason: the checks, approvals and CI triage workflows check out a pull request only to read it, an eval case runs a shell command line by design, and the monitor's URL comes from the repository's own config. OpenSDLC's CI now runs the same scan on the template.
- Dependabot's pull requests skip the review, so its `reviewer` and `review` checks count as passed instead of failing for want of a credential. GitHub gives a run Dependabot starts none of the repository's secrets. CI and the security scans still run on them.
- The example policy's generated skill matches its policy again, so a fresh copy of the template passes `check`. A test now holds every generated skill the template ships to its policy.
- The review tuning report no longer suggests silencing a finding that people have also voted up. It gives both counts and suggests narrowing the rule instead.
- A repository with no identity to open pull requests with now stops with a message naming the settings to add: the App's variable and secret, or `OPENSDLC_PR_TOKEN`. The advance and intake workflows check before their agent runs, so a missing setting costs no session. The monitor checks after its runbook, so a rollback never waits on it. Copy the new `.github/actions/opensdlc-identity/` with the workflows when you upgrade.
- `@claude`, called in a reply to a review comment, now knows which comment is meant. The session gets every review thread on the pull request, with file and line, and the one the reply is in is marked.

## 0.7.3 (2026-12-14)

### Changed

- **The approvals gate is the commit status `opensdlc/approvals`, not a job.** Each run overwrites it, so an approval turns it green with nothing to run again, and missing approvals read as waiting, not failed. **Change your branch rules when you upgrade:** require that status in place of the check `approvals`. The job is now `report` and always passes once it has reported, so an old rule left in place blocks merges and lets none through. `opensdlc approvals --publish <sha>` writes the status.
  - On the pull request that makes this upgrade, `report` fails after a review, because the base branch's CLI is older. It clears on merge.
  - A review on a fork's pull request cannot write a status. That run's own result carries the verdict.
- A review that only comments, as every reply to a review comment is, no longer starts an approvals run, cancels one, or replaces one waiting to start.
- To upgrade, copy `.github/workflows/opensdlc-approvals.yml` and `.opensdlc/cli/` again as well as moving the pin. No default changed.

## 0.7.2 (2026-12-10)

### Fixed

- No stage started on GitHub after an intent was merged. The advance workflow runs on a push, and the Claude Code action refuses push events. Every session that is given a prompt now runs through the action's `base-action`, which checks neither the event nor who started the run. If you adopted 0.7.1, copy `.github/actions/opensdlc-agent` and the workflows that call it again.
- The reviewer failed on pull requests the pipeline opened as a GitHub App, because the action refuses a run started by a bot. The same change fixes it.
- `opensdlc context` listed the same "required by" reason more than once for a document reached through one parent from several selected documents.

### Added

- The advance workflow can be started by hand with a base commit. It runs whatever became due between that commit and the head of the branch, which is how to run a stage again after its run failed.

### Changed

- The shared agent step no longer takes a GitHub token. No headless session used one: each is handed its evidence as files.

## 0.7.1 (2026-11-13)

### Added

- One shared step, `.github/actions/opensdlc-agent`, runs every agent session. The workflows no longer name the Claude Code action themselves, so a second agent has one step to change.
- The agent runs on an API key or a subscription token (`CLAUDE_CODE_OAUTH_TOKEN`). A job with neither, or both, stops with a message that says so.
- The pipeline can open its pull requests as a GitHub App: set `OPENSDLC_APP_CLIENT_ID` and `OPENSDLC_APP_PRIVATE_KEY`, and each PR job creates a token that is revoked when the job ends.

### Fixed

- The setup checklist said a GitHub App's token could be stored as `OPENSDLC_PR_TOKEN`. Those tokens expire within the hour, so it could not. `OPENSDLC_PR_TOKEN` is for a machine account.

## 0.7.0 (2026-11-12)

### Added

- A setup for teams of one or two in the adopt checklist: plans wait for approval only at `high` risk, the gate runs on a different model, merges don't wait, and walk-throughs carry screenshots for UI changes.
- Two small-team indicators: human commits on agent pull requests, and approvals labelled as ceremony.
- Links between knowledge documents: `requires` brings a document's dependencies into every context that selects it, and `supersedes` retires the documents it replaces. `check` fails on broken links and loops.
- `knowledge.tags`, an optional list of the tags a repository allows; `check` fails on any other tag in a document or an intent.

### Changed

- `OPENSDLC_PR_TOKEN` must belong to a GitHub App or a machine account, never a person.
- Pipeline commits are authored by `github-actions[bot]`, not by whoever triggered the workflow.
- The README says OpenSDLC is stack-agnostic, and that the template's `make` targets are placeholders.

## 0.6.0 (2026-11-10)

The first public release.

### Added

- A Claude Code plugin with stage skills (`intent`, `spec`, `plan`, `build`, `repro`, `review`, `shepherd`, `incident`, `learn`, `adopt`), practice skills, the `gate` and `verify` judgement skills, three agents, and guardrail and approval hooks.
- A repository template with the artifact chain, owned knowledge, a dependency-free CLI and GitHub workflows from intake to monitoring, installed with `/opensdlc:adopt`.
- A claude.ai skill for capturing an intent outside Claude Code.
- All 35 of the playbook's leading and lagging indicators through `opensdlc metrics`.
- A skill eval suite (`plugin/evals/`) and a benchmark (`bench/`) that builds one product as a CLI, a library, an HTTP API and a web app, with 95% margins on every comparison.
- The OpenSDLC logo, icon, social preview and brand guide in `brand/`.

### Defaults, and the evidence for them

- One gate session verifies a build and then judges it.
- Every headless session is offered only the tools its rules name, Claude Code's bundled skills are off in CI, and sandboxed Bash runs only the commands a job's rules name.
- Build runs on Haiku 5.5; every other stage and every judge runs on the default model.
- CI loads the plugin at the release `.opensdlc/config.json` pins, never whatever the marketplace holds.
- Every third-party action in the template is pinned to a commit, and the template ships a Dependabot configuration to keep the pins current.

[docs/evidence.md](docs/evidence.md) records what each default did on the bench.
