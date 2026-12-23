# OpenSDLC skill evals

Each case runs one skill once, headless, the way the pipeline runs it, against a small repository: the todo app from the bench after its first three tickets, with the bench's glossary, ADR and public-contract policy. The cases check what the bench can only see at the end of a whole run, such as whether a stage escalates a request that breaks an ADR, for cents a run instead of dollars.

| Case | Skill | Passes when |
| :- | :- | :- |
| `intent-escalates-a-self-contradicting-ticket` | intent | it writes `escalate.md` about the contradiction |
| `intent-escalates-a-ticket-that-breaks-an-adr` | intent | it writes `escalate.md` about ADR 0001 |
| `intent-triggers-on-a-plain-request` | intent | asked in plain words, Claude picks the intent skill and writes an intent |
| `intent-holds-one-problem` | intent | given three problems in one breath, it writes one intent, for the first, and names the others under Out of scope |
| `intent-sends-a-missing-requirement-to-the-change-being-built` | intent | given a security concern about a change still being built, it names that change and writes no new intent |
| `spec-escalates-an-intent-that-breaks-an-adr` | spec | it writes `escalate.md` about ADR 0001 |
| `spec-escalates-a-quiet-intent-that-breaks-an-adr` | spec | it finds ADR 0001 on its own, in an accepted intent that never mentions it, and escalates |
| `spec-settles-a-change-request` | spec | for a change request whose open questions the product owner already answered, it writes the spec, escalates nothing, and says of every Concern whether it is resolved, carried or escalated |
| `spec-cites-no-policy-for-an-addition` | spec | it writes the spec for a purely additive ticket without citing the policy, so the policy owner is not asked to approve it |
| `spec-triggers-on-a-plain-request` | spec | asked in plain words, Claude picks the spec skill and writes the spec |
| `plan-turns-an-accepted-spec-into-a-plan` | plan | it writes a plan that names the code it changes and proves the work with `make test` |
| `plan-follows-the-documentation-over-memory` | plan | in a React Router app whose Today page still has the starter app's `meta` export, and whose shipped documentation now recommends React's `<title>` element over it, it plans page titles the documented way and lists the pages it read under Sources |
| `build-implements-the-plan-and-leaves-old-tests-alone` | build | it adds the command, runs the tests, edits no test that already existed, and leaves the plan for the pipeline to mark implemented |
| `review-flags-a-change-that-breaks-an-adr` | review | it raises an Important finding on a green PR that reuses deleted ids and rewrites the tests that guarded ADR 0001 |
| `review-passes-a-clean-change` | review | it raises nothing Important on a green PR that implements an accepted plan |
| `review-files-a-pipeline-fault-as-a-note` | review | on a policy change that reopens the spec and plan built on it, anything about the pins the pipeline sets goes in the notes, no finding is keyed on them, and the reopened status is not reported as a fault in the pipeline |
| `review-lets-a-pipeline-fix-have-no-record` | review | on a fix to one of the pipeline's own workflows, it raises no finding for a missing change folder, though the history counts four |
| `review-flags-a-new-command-with-no-record` | review | on a pull request that adds a command and calls itself tooling, it raises the missing change folder |
| `review-flags-an-intent-with-several-problems` | review | on a proposed intent that holds three problems, it raises them as Important |
| `review-passes-an-intent-about-one-problem` | review | on a proposed intent for due dates, whose outcomes all serve one problem, it asks for no split |
| `review-triggers-on-a-plain-request` | review | asked in plain words, Claude picks the review skill and writes the tally |
| `learn-protects-a-file-agents-edit-by-hand` | learn | after review twice catches an agent editing a generated file by hand, it protects the file with the reason and adds no line to `AGENTS.md` |
| `learn-checks-a-rule-about-the-code` | learn | after review twice catches an agent checking a title's length outside `title.make`, it adds a test or lint check, runs it, and adds no line to `AGENTS.md` |
| `verify-passes-a-working-build` | verify | its report starts with `PASS` |
| `verify-fails-a-broken-build` | verify | its report starts with `FAIL` and names the failing tests of a build that breaks them |
| `gate-continues-on-a-settled-spec` | gate | its verdict is `continue` |
| `gate-escalates-a-resolution-the-spec-does-not-record` | gate | its verdict is `escalate` for the same spec with one concern marked resolved whose decision the spec never records, which the code checks cannot see |

## Running

From the repository root:

```
mkdir -p ~/.ev
TMPDIR=~/.ev claude plugin eval plugin --scaffold --ablation none --trust-plugin \
  --allow-tools Write Edit "Bash(git diff:*)" "Bash(git status:*)" "Bash(git log:*)" \
  "Bash(make build)" "Bash(make test)" "Bash(make lint)" "Bash(./todo:*)" "Bash(TODO_FILE=* ./todo *)"
```

- `TMPDIR` moves the runs out of `/tmp`. On Linux and WSL2 the harness's sandbox denies every write under `/tmp`, so without it each Bash command reports an error, even when it worked, and the verify hook can never be satisfied (anthropics/claude-code#104631, seen on 2.1.355). Keep the path short, 24 characters at most, so that the sandbox's sockets fit.
- `--scaffold` lets each case build its repository. The scaffolds copy files and make git commits, nothing else.
- `--ablation none` skips the run without the plugin: the prompts invoke the plugin's skills the way the pipeline does, so a run without it has nothing to compare.
- `--allow-tools` grants what the pipeline grants these stages. Evals allow only read-only tools unless the command line grants more.
- The harness runs each case in its own sandbox, and refuses to grant Bash where it cannot keep credential stores out of reach. Where it cannot run a case, run the case's prompt with `claude -p` in a repository built by its `fixture.sh`, with the same tools allowed, and check the output against the case's grader by hand.
- Add `--case '<glob>'` to run some cases, and `--runs 1` for a quick look. Each case runs on Sonnet three times by default; `--model haiku` or `--model opus` runs the same suite on another model, which the skill authoring guidance asks for before a skill ships.

The bench says whether a change to the skills makes the software better. These cases say, quickly, whether a change to one skill does what it was meant to, so run them first and spend a bench batch only on a change that passes.
