# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import json
import unittest

from support import TEMPLATE

from opensdlc.artifacts import KINDS
from opensdlc.description import BLOCK, PullRequestDescription, proposal

ESCALATED = "Automated **spec** for `a`.\r\n\r\n<!-- opensdlc:status -->\r\nThis needs a person.\r\n\r\n- Which day?\r\n<!-- /opensdlc:status -->\r\n\r\nChange: a"


class FakeGh:
    def __init__(self, view):
        self.view, self.calls = view, []

    def __call__(self, args):
        self.calls.append(args)
        if args[0] == "pr":
            if isinstance(self.view, Exception):
                raise self.view
            return json.dumps(self.view)
        return ""


class Description(unittest.TestCase):
    def propose(self, view):
        gh = FakeGh(view)
        return PullRequestDescription(gh).propose("spec"), gh.calls[1:]

    def test_proposing_acceptance_replaces_the_gates_old_verdict_and_nothing_else(self):
        said, calls = self.propose({"number": 7, "body": ESCALATED, "labels": [{"name": "opensdlc"}, {"name": "needs-human"}]})
        body = calls[0][-1].removeprefix("body=")
        self.assertEqual(calls[0][:4], ["api", "-X", "PATCH", "repos/{owner}/{repo}/pulls/7"])
        self.assertNotIn("Which day?", body)
        self.assertIn(proposal("spec"), body)
        self.assertTrue(body.startswith("Automated **spec** for `a`.") and body.endswith("Change: a"))
        self.assertEqual(calls[1], ["api", "-X", "DELETE", "repos/{owner}/{repo}/issues/7/labels/needs-human"])
        self.assertIn("#7", said)

    def test_a_description_a_person_wrote_is_left_alone(self):
        self.assertEqual(self.propose({"number": 7, "body": "My own words.", "labels": []}), (None, []))

    def test_a_branch_with_no_pull_request_has_nothing_to_update(self):
        self.assertEqual(self.propose(RuntimeError('gh pr view: no pull requests found for branch "a"')), (None, []))

    def test_any_other_failure_is_said_and_does_not_stop_the_proposal(self):
        for error in (RuntimeError("gh pr view: HTTP 401"), FileNotFoundError("gh")):
            said, calls = self.propose(error)
            self.assertIn("was not updated", said)
            self.assertEqual(calls, [])

    def test_the_pipeline_marks_the_same_block_and_says_the_same_thing(self):
        for name, kind in (("opensdlc-advance.yml", "$STAGE"), ("opensdlc-intake.yml", "intent")):
            block = BLOCK.search((TEMPLATE / ".github" / "workflows" / name).read_text()).group(0)
            self.assertIn("escalate.md", block, name)
            self.assertIn(proposal(kind), block.replace("\\`", "`"), name)

    def test_every_kind_can_be_proposed(self):
        for kind in KINDS:
            self.assertIn("`status: accepted`", proposal(kind))


if __name__ == "__main__":
    unittest.main()
