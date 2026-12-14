---
kind: spec
status: draft
intent: intent.md@000000000000
context: none
risk: low
---
# Spec: Name each page in the browser tab

## Problem Statement
"With two tabs open I can't tell Today from Archive." Today's tab still says "New React Router App", left from the starter app, and Archive's shows no name, so a person with several pages open cannot tell them apart (intent: Problem).

## Solution
Each page's browser tab shows the page's name, then the app's name: "Today · Tasks" and "Archive · Tasks".

## User Stories
1. As a person with several pages open, I want each tab to show its page's name, so that I can find the page I want.
2. As a person who moves from Today to Archive, I want the tab to change to "Archive · Tasks", so that the tab always names the page I am on.
3. As a developer adding a page, I want the page to set its own name, so that a new page never shows another page's name.

## Implementation Decisions
Each page sets its own name; nothing outside the page holds a list of names. No new dependency (intent: Constraints).

## Testing Decisions
Seam: the rendered page, observed the way a browser shows it: the document's title after the page has loaded and after moving between pages. No test reaches inside a route module.

## Acceptance Criteria
1. Opening `/` shows "Today · Tasks" in the browser tab.
2. Opening `/archive` shows "Archive · Tasks".
3. Moving from `/` to `/archive` in the app changes the tab from "Today · Tasks" to "Archive · Tasks".
4. The page's head holds exactly one title.

## Out of Scope
Search-engine descriptions, social previews and any other tag in the page's head (intent: Out of scope). The starter app's description may be removed.

## Concerns
None.

## Carried-forward Questions
None.
