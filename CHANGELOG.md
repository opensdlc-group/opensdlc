# Changelog

OpenSDLC follows [Semantic Versioning](https://semver.org). Until 1.0, a minor version can change how a stage behaves; read the notes before you move your pin.

## Unreleased

### Changed

- **The approvals gate is now a commit status, `opensdlc/approvals`, and no longer a job.** Each run overwrites it, so an approval turns it green without anyone running anything again. Until now every review started a run that left its own result on the commit, and an approved pull request stayed red until each earlier run was re-run by hand. Missing approvals now read as waiting, with the groups being waited for, and not as a failure.
  - **Change your branch rules when you upgrade:** require the status `opensdlc/approvals` in place of the check `approvals`. The job is now named `report` and passes whenever it has reported. If you leave the old rule in place, pull requests wait for a check that never arrives, so nothing is merged that should not be.
  - On the pull request that makes this upgrade, the `report` job fails after a review, because the base branch's CLI does not know `--publish` yet. It clears when the upgrade is merged.
  - A review on a pull request from a fork cannot write the status. The run carries the verdict in its own result and warns that it did.
- A review that only comments, which every reply to a review comment is, no longer starts an approvals run or cancels one in progress.
- `opensdlc approvals` takes `--publish <sha>` to report its verdict as that status. Without it the command exits 1 when approvals are missing, as before.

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
