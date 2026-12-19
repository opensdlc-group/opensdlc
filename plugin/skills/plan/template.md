---
kind: plan
status: draft
spec: spec.md@<pin>
context: <pinned by `opensdlc pin`>
risk: <low | standard | high>
---
# Plan: <short title>

## Files that change
<One line per file created, modified or deleted, as `path/to/file` followed by why. Review and metrics compare this list with the merged diff.>

## Design
<How the code meets the spec: modules built or changed, interfaces, schema changes and architectural decisions, within the spec's Constraints. Then the seams under test: the public boundaries where behavior is observed without reaching inside a module, the highest possible and as few as possible, with prior art in the codebase.>

## Slices
<Numbered tracer-bullet slices. Each: title, blocked by, the end-to-end behavior it makes work, and the acceptance criteria from spec.md it satisfies. Prefactoring first. Each slice leaves the build green.>

## Risks
<What could break, the riskiest slice, rate limits, migrations, data, rollout.>

## Alternatives considered
<Options rejected and why.>

## Sources
<Each framework, library, platform or service the plan relies on, with its version and the documentation read for it: the installed path or the URL. Any claim about one that could not be checked, marked unchecked, with why. None if the plan relies on nothing outside the repository.>

## Proof
<The exact commands and checks that prove the change works, mapped to every acceptance criterion.>

## Concerns
<A policy the design cannot satisfy, or whose owner has to decide how something is built, one bullet each: - **what** (policy: name): why. Citing a policy makes its owner approve the plan, so cite only what they must decide. None if there are none.>
