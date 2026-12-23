# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import json
import re
import subprocess

from .approvals import Shell, run_gh

START, END = "<!-- opensdlc:status -->", "<!-- /opensdlc:status -->"
BLOCK = re.compile(f"{re.escape(START)}.*?{re.escape(END)}", re.S)
NEEDS_HUMAN = "needs-human"


def proposal(kind: str) -> str:
    if kind == "intent":
        return "This PR proposes `status: accepted`. Merging it with a product owner's approval accepts the intent and starts the spec."
    return (f"This PR proposes `status: accepted`. Merging it with the approvals the **OpenSDLC approvals** check lists accepts the {kind}. "
            "Edit the artifact on this branch first if it needs changes.")


class PullRequestDescription:
    def __init__(self, shell: Shell = run_gh):
        self.shell = shell

    def propose(self, kind: str) -> str | None:
        try:
            pr = json.loads(self.shell(["pr", "view", "--json", "number,body,labels"]))
            if not BLOCK.search(pr["body"]):
                return None
            body = BLOCK.sub(lambda _: f"{START}\n{proposal(kind)}\n{END}", pr["body"])
            self.shell(["api", "-X", "PATCH", f"repos/{{owner}}/{{repo}}/pulls/{pr['number']}", "-f", f"body={body}"])
            if any(label["name"] == NEEDS_HUMAN for label in pr["labels"]):
                self.shell(["api", "-X", "DELETE", f"repos/{{owner}}/{{repo}}/issues/{pr['number']}/labels/{NEEDS_HUMAN}"])
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
            if "no pull requests found" in str(error):
                return None
            return f"The pull request's description was not updated, so check that it still holds: {error}"
        return f"Updated the description of #{pr['number']} to say it proposes acceptance"
