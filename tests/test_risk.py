# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import unittest

from support import temp_project
from test_artifacts import change

from opensdlc.artifacts import Change
from opensdlc.risk import floor, plan_problems

CONFIG = {"riskyPaths": {"src/auth/**": "high", "src/**": "standard", "docs/**": "extreme"}}


def plan_listing(status: str, files: str, risk: str = "low") -> Change:
    c = change(temp_project({}), intent="accepted", spec="accepted", plan=status)
    plan = c.get("plan")
    plan.path.write_text(plan.with_meta(risk=risk).replace("## Files that change\nReal content.", f"## Files that change\n{files}"))
    return Change.load(c.path)


class Floors(unittest.TestCase):
    def test_the_highest_floor_among_the_paths_wins(self):
        found = floor(["src/claims/status.py", "src/auth/login.py"], CONFIG)
        self.assertEqual((found.risk, found.path, found.pattern), ("high", "src/auth/login.py", "src/auth/**"))

    def test_paths_no_pattern_covers_and_unknown_risks_set_no_floor(self):
        self.assertIsNone(floor(["README.md", "docs/guide.md"], CONFIG))
        self.assertIsNone(floor(["src/auth/login.py"], {}))

    def test_a_floor_is_above_only_lower_valid_risks(self):
        found = floor(["src/auth/login.py"], CONFIG)
        self.assertTrue(found.above("standard"))
        self.assertFalse(found.above("high"))
        self.assertFalse(found.above("medium"))


class PlanProblems(unittest.TestCase):
    def test_an_unbuilt_plan_below_the_floor_of_a_file_it_changes_fails(self):
        for status in ("draft", "accepted"):
            with self.subTest(status):
                found = plan_problems(plan_listing(status, "- `src/auth/login.py`: new"), CONFIG)
                self.assertEqual(len(found), 1)
                self.assertIn("risk is 'low', but it changes src/auth/login.py, which riskyPaths ('src/auth/**') sets to at least 'high'", found[0].message)

    def test_a_plan_at_or_above_the_floor_passes(self):
        self.assertEqual(plan_problems(plan_listing("draft", "- `src/auth/login.py`: new", risk="high"), CONFIG), [])
        self.assertEqual(plan_problems(plan_listing("draft", "- `src/claims/status.py`: new", risk="standard"), CONFIG), [])

    def test_a_built_or_rejected_plan_keeps_the_risk_it_was_decided_at(self):
        for status in ("implemented", "rejected"):
            with self.subTest(status):
                self.assertEqual(plan_problems(plan_listing(status, "- `src/auth/login.py`: new"), CONFIG), [])


if __name__ == "__main__":
    unittest.main()
