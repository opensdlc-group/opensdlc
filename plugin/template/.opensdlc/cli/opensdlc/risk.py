# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

from dataclasses import dataclass

from .artifacts import RISKS, Change, Finding
from .globs import matches
from .knowledge import plan_files

UNBUILT = ("draft", "accepted")


@dataclass(frozen=True)
class Floor:
    risk: str
    path: str
    pattern: str

    def above(self, risk: str) -> bool:
        return risk in RISKS and RISKS.index(self.risk) > RISKS.index(risk)


def floor(paths: list[str], config: dict) -> Floor | None:
    found = [Floor(risk, path, pattern) for path in paths
             for pattern, risk in config.get("riskyPaths", {}).items() if risk in RISKS and matches(path, [pattern])]
    return max(found, key=lambda f: RISKS.index(f.risk), default=None)


def plan_problems(change: Change, config: dict) -> list[Finding]:
    plan = change.get("plan")
    if not plan or plan.status not in UNBUILT:
        return []
    needed = floor(plan_files(plan.section("Files that change")), config)
    if not needed or not needed.above(plan.risk):
        return []
    return [Finding.error(f"{plan.path}: risk is '{plan.risk}', but it changes {needed.path}, "
                          f"which riskyPaths ('{needed.pattern}') sets to at least '{needed.risk}'")]
