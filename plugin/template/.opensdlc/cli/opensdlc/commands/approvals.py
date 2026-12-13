# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import os

from ..approvals import CONTEXT, ApprovalRules, CommitStatus, Directory, Status, approvers, evaluate, pull_request, report, run_gh, settle
from ..gitio import Git
from ..knowledge import Knowledge
from .base import Command, step_summary


def run_url() -> str:
    server, repo, run = (os.environ.get(name, "") for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
    return f"{server}/{repo}/actions/runs/{run}" if server and repo and run else ""


class ApprovalsCommand(Command):
    name, help = "approvals", "Judge whether every artifact this PR accepts has its required approvals"

    def configure(self, parser):
        parser.add_argument("--pr", type=int, required=True)
        parser.add_argument("--base", required=True)
        parser.add_argument("--publish", metavar="SHA", help=f"report the verdict on this commit as the {CONTEXT} status; needs GH_REPO")

    def run(self, args, root, config):
        target = CommitStatus(run_gh, os.environ["GH_REPO"], args.publish, run_url()) if args.publish else None
        try:
            verdicts = self.verdicts(args, root, config)
        except RuntimeError as error:
            if target:
                target.publish(Status.broken(error))
            raise
        markdown = report(verdicts)
        step_summary(markdown)
        print(markdown)
        return settle(verdicts, target)

    def verdicts(self, args, root, config):
        rules = ApprovalRules(root, config, args.base, Knowledge(root, config))
        requirements = rules.requirements(Git(root).changed(args.base, "HEAD"))
        excluded = frozenset(login.lower() for login in config.get("metrics", {}).get("agents", {}).get("logins", []))
        approved = approvers(pull_request(args.pr), excluded) if requirements else frozenset()
        return evaluate(requirements, approved, Directory())


COMMANDS: list[Command] = [ApprovalsCommand()]
