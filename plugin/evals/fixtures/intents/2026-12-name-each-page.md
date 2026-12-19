---
kind: intent
status: draft
author: ticket reporter (ticket #7)
source: ticket
ref: #7
started: 2026-12-14T03:10:00Z
tags: ui
---
# Intent: Name each page in the browser tab

## Problem
"With two tabs open I can't tell Today from Archive." Today's tab still says "New React Router App", left from the starter app, and Archive's shows no name, so a person with several pages open cannot tell them apart.

## Proposed outcome
- Each page's browser tab shows that page's name: "Today" or "Archive", followed by the app's name.
- A page added later gets its own name the same way.

## Affected users and systems
- Anyone using the app in a browser.
- Every page under `app/routes/`.

## Constraints
- No new dependency.

## Out of scope
Search-engine descriptions, social previews and any other tag in the page's head. The starter app's description, "Welcome to React Router!", can go.

## Open questions
None.
