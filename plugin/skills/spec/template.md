---
kind: spec
status: draft
intent: intent.md@<pin>
context: <pinned by `opensdlc pin`>
risk: <low | standard | high>
---
# Spec: <short title>

## Problem Statement
<The problem from the user's perspective, traced to the intent.>

## Solution
<The solution from the user's perspective, then the rules it follows, one bullet each: everything a user, another system or an attacker could observe, such as formats, limits, ordering, messages and what is refused. A rule a policy protects is stated as the outcome it protects. How the code achieves any of it belongs in plan.md.>

## User Stories
<A long, numbered list: "As a <actor>, I want <feature>, so that <benefit>." Cover every aspect of the feature.>

## Acceptance Criteria
<Observable checks that prove each user story and each rule under Solution.>

## Constraints
<How the change must be built where something outside it already decides: an accepted ADR, the platform, an external contract. Cite each, don't restate it. None if there are none.>

## Out of Scope
<What this spec deliberately does not cover.>

## Concerns
<Every place a policy could not be satisfied, policies conflict, or the intent is ambiguous, one bullet each, written as: - **what**: why. **Resolved:** the decision, recorded under Solution or Constraints; or **Carried:** see Carried-forward Questions; or **Escalated:** what was asked. Add (policy: name) after the what only when that policy's owner has to decide, because its owner must then approve the spec; a concern resolved by following a policy cites none. Nothing else goes here, not even the reasoning for the risk tier. Write None only if there are none.>

## Carried-forward Questions
<Open questions from intent.md that are still open, new ones, and changes proposed to documents this spec may not edit (the glossary, an ADR, knowledge), each written as: - question (who must answer, before plan | build | release).>
