# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .artifacts import KINDS, READY, RISKS, Artifact, Change
from .config import CHANGES_DIR
from .globs import matches
from .knowledge import plan_files
from .risk import floor

CHANGE_LINE = re.compile(r"^(?i:change):\s*(?:changes/)?([a-z0-9][a-z0-9-]*)/?\s*$", re.M)
NO_CHANGE = re.compile(r"^(?i:change:\s*none)\s*\(\s*([^)\s][^)\n]*)\)\s*$", re.M)
NO_CHANGE_RULE = "no-change"


@dataclass(frozen=True)
class PlanMatch:
    ok: bool
    message: str
    extras: tuple[str, ...] = ()


def named_changes(body: str) -> set[str]:
    return set(CHANGE_LINE.findall(body or "")) - {"none"}


def referenced_changes(changed: list[str], body: str) -> list[str]:
    ids = {Path(p).parts[1] for p in changed if p.startswith(f"{CHANGES_DIR}/") and p.endswith("/plan.md")}
    ids |= named_changes(body)
    return sorted(ids)


def works_on_plan(root: Path, change: str, before: Callable[[str], str | None]) -> bool:
    path = f"{CHANGES_DIR}/{change}/plan.md"
    text, head = before(path), root / path
    if text is None or not head.is_file():
        return True
    was, now = Artifact.parse(KINDS["plan"], head, text), Artifact.read(KINDS["plan"], head)
    return now.body != was.body or (now.status == "implemented" and was.status != "implemented")


def accepted_at_base(root: Path, change: str, before: Callable[[str], str | None]) -> bool:
    path = f"{CHANGES_DIR}/{change}/plan.md"
    text = before(path)
    return text is not None and Artifact.parse(KINDS["plan"], root / path, text).status in READY


def implementation_files(changed: list[str], config: dict) -> list[str]:
    ignored = config.get("planMatch", {}).get("ignore", [])
    return [p for p in changed if not p.startswith(f"{CHANGES_DIR}/") and not matches(p, ignored)]


def no_change_reason(body: str) -> str | None:
    claim = NO_CHANGE.search(body or "")
    return claim.group(1).strip() if claim and not named_changes(body) else None


def check(root: Path, changed: list[str], body: str, config: dict, before: Callable[[str], str | None]) -> PlanMatch:
    settings = config.get("planMatch", {})
    implementation = implementation_files(changed, config)
    if not implementation:
        return PlanMatch(True, "No implementation files changed.")
    named = named_changes(body)
    ids = [i for i in referenced_changes(changed, body) if i in named or works_on_plan(root, i, before)]
    if not ids:
        reason = no_change_reason(body)
        if settings.get("required") and reason:
            if not config.get("approvals", {}).get("rules", {}).get(NO_CHANGE_RULE, {}).get("require"):
                return PlanMatch(False, f"The description says this PR needs no change, but nobody is named to approve that. Set approvals.rules.{NO_CHANGE_RULE} in .opensdlc/config.json.")
            return PlanMatch(True, f"The description says this PR needs no change ({reason}). The approvals check asks a person to agree.")
        if settings.get("required"):
            return PlanMatch(False, "This PR changes code but references no change. Add `Change: <id>` to the description, or include the plan. For work that needs none, such as a dependency update, add `Change: none (<reason>)`; changes/README.md lists which work that is.")
        return PlanMatch(True, "No change referenced; plan match not required for this repo.")
    missing = [i for i in ids if not (root / CHANGES_DIR / i / "plan.md").is_file() or not accepted_at_base(root, i, before)]
    if missing:
        return PlanMatch(False, f"Referenced changes have no plan accepted on the base branch: {', '.join(missing)}.")
    plans = [Change.load(root / CHANGES_DIR / i).get("plan") for i in ids]
    listed = [f for plan in plans for f in plan_files(plan.section("Files that change"))]
    extras = tuple(p for p in implementation if not matches(p, listed))
    if extras:
        return PlanMatch(False, f"Files changed that no plan lists under Files that change ({', '.join(ids)}). Update the plan in this PR or drop the change.", extras)
    planned = max((plan.risk for plan in plans), key=lambda r: RISKS.index(r) if r in RISKS else -1)
    needed = floor(implementation, config)
    if needed and needed.above(planned):
        return PlanMatch(False, f"{needed.path} needs at least '{needed.risk}' risk (riskyPaths '{needed.pattern}'), but the plan for {', '.join(ids)} is '{planned}'. Raise the plan's risk.", (needed.path,))
    return PlanMatch(True, f"Every changed file is in the plan for {', '.join(ids)}.")
