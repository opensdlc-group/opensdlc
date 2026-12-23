# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import os

from ..approvals import CONTEXT, ApprovalRules, CommitStatus, Directory, approvers, author, description_edited, evaluate, failure_reported, pull_request, report, run_gh, settle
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
        with failure_reported(target):
            verdicts = self.verdicts(args, root, config)
        markdown = report(verdicts)
        step_summary(markdown)
        print(markdown)
        return settle(verdicts, target)

    def verdicts(self, args, root, config):
        rules = ApprovalRules(root, config, args.base, Knowledge(root, config))
        changed = Git(root).changed(args.base, "HEAD")
        requirements = rules.requirements(changed)
        excluded = frozenset(login.lower() for login in config.get("metrics", {}).get("agents", {}).get("logins", []))
        if not requirements and not config.get("planMatch", {}).get("required"):
            return []
        pr = pull_request(args.pr)
        directory, writer = Directory(), author(pr, excluded)
        verdicts = evaluate(requirements, approvers(pr, excluded), directory, writer)
        claims = rules.for_no_change(changed, pr["body"])
        if claims:
            verdicts += evaluate(claims, approvers(pr, excluded, after=description_edited(args.pr)), directory, writer)
        return verdicts


COMMANDS: list[Command] = [ApprovalsCommand()]
