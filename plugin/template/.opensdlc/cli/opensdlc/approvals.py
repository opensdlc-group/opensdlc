# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import json
import os
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import planmatch
from .artifacts import KINDS, READY, Artifact
from .config import CHANGES_DIR
from .document import Document
from .gitio import Git
from .knowledge import Knowledge
from .planmatch import NO_CHANGE, NO_CHANGE_RULE, implementation_files, no_change_reason
from .risk import floor

Shell = Callable[[list[str]], str]
CONTEXT = "opensdlc/approvals"
# GitHub's reference names no limit on a status description. Zuul reports GitHub refusing more than 140 characters in its testing:
# https://opendev.org/zuul/zuul/commit/fb6cc99768104e40bc3c709dfe8a0c8ad09e6123
DESCRIPTION_LIMIT = 140
LAST_EDIT = "query($owner: String!, $name: String!, $number: Int!) { repository(owner: $owner, name: $name) { pullRequest(number: $number) { lastEditedAt } } }"


def gh(args: list[str], token: str | None) -> str:
    env = {**os.environ, "GH_TOKEN": token} if token else None
    result = subprocess.run(["gh", *args], capture_output=True, text=True, env=env, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {(result.stderr or result.stdout).strip()[:300]}")
    return result.stdout


def run_gh(args: list[str]) -> str:
    return gh(args, None)


def run_org_gh(args: list[str]) -> str:
    return gh(args, os.environ.get("OPENSDLC_ORG_TOKEN"))


@dataclass(frozen=True)
class Requirement:
    subject: str
    group: str
    entries: tuple[str, ...]
    reason: str


class Directory:
    def __init__(self, shell: Shell = run_org_gh):
        self.shell = shell
        self.cache: dict[str, frozenset[str]] = {}

    def members(self, entry: str) -> frozenset[str]:
        name = entry.lstrip("@")
        if "/" not in name:
            return frozenset({name.lower()})
        if name not in self.cache:
            org, team = name.split("/", 1)
            try:
                logins = self.shell(["api", f"orgs/{org}/teams/{team}/members", "--paginate", "--jq", ".[].login"]).split()
            except RuntimeError as error:
                raise RuntimeError(f"Cannot read members of {entry}: {error}. Set OPENSDLC_ORG_TOKEN to a token that can read team membership, or list logins in approvals.groups.") from error
            self.cache[name] = frozenset(login.lower() for login in logins)
        return self.cache[name]

    def resolve(self, entries: tuple[str, ...]) -> frozenset[str]:
        return frozenset().union(*(self.members(e) for e in entries)) if entries else frozenset()


class ApprovalRules:
    def __init__(self, root: Path, config: dict, base: str, knowledge: Knowledge):
        self.root = root
        self.config = config
        self.base = base
        self.git = Git(root)
        self.knowledge = knowledge
        self.groups = config.get("approvals", {}).get("groups", {})
        self.rules = config.get("approvals", {}).get("rules", {})

    def group(self, name: str, subject: str, reason: str) -> Requirement:
        return Requirement(subject, name, tuple(self.groups.get(name, [])), reason)

    def proposed(self, path: str) -> Artifact | None:
        kind = KINDS.get(Path(path).stem)
        file = self.root / path
        if kind is None or not file.is_file():
            return None
        head = Artifact.read(kind, file)
        if head.status not in READY:
            return None
        before = self.git.show(self.base, path)
        if before is None:
            return head
        base = Artifact.parse(kind, file, before)
        return head if base.status not in READY or base.hash != head.hash else None

    def for_artifact(self, path: str, artifact: Artifact) -> list[Requirement]:
        rule = self.rules.get(artifact.kind.name, {})
        names = list(rule.get("require", []))
        if artifact.risk == "high":
            names += rule.get("high", [])
        found = [self.group(n, path, f"{artifact.kind.name} with risk {artifact.risk or 'n/a'}") for n in names]
        owners, _ = self.knowledge.concern_owners(artifact)
        found += [Requirement(path, f"owner of {policy}", (owner,), f"Concerns cite {policy}") for policy, owner in owners.items()]
        return found

    def for_knowledge(self, path: str) -> list[Requirement]:
        before = self.git.show(self.base, path)
        file = self.root / path
        current = Document.read(file) if file.is_file() else None
        document = Document.parse(file, before) if before is not None else current
        if document is None or not document.meta.get("kind") or not document.meta.get("owner"):
            return []
        return [Requirement(path, "document owner", (document.meta["owner"],), "knowledge documents change with their owner's approval")]

    def for_no_change(self, changed: list[str], body: str) -> list[Requirement]:
        if not self.config.get("planMatch", {}).get("required") or self.planned(changed, body):
            return []
        reason = no_change_reason(body)
        if not reason:
            # Unmet until the description names one, so an edit cannot pass plan-match while an older verdict still stands here.
            return [Requirement("This pull request", "a change, or the reason it needs none", ("Change: line in the description",), "no accepted plan covers its files")]
        rule = self.rules.get(NO_CHANGE_RULE, {})
        risky = floor(implementation_files(changed, self.config), self.config)
        names = [*rule.get("require", []), *(rule.get("high", []) if risky and risky.risk == "high" else [])]
        return [self.group(n, "Change: none", f"the description says: {reason}") for n in names]

    def planned(self, changed: list[str], body: str) -> bool:
        return planmatch.check(self.root, changed, NO_CHANGE.sub("", body or ""), self.config, lambda path: self.git.show(self.base, path)).ok

    def requirements(self, changed: list[str]) -> list[Requirement]:
        sources = tuple(self.config.get("knowledge", {}).get("sources", ["knowledge/"]))
        found = []
        for path in changed:
            if path.startswith(f"{CHANGES_DIR}/") and path.endswith(".md"):
                artifact = self.proposed(path)
                if artifact:
                    found += self.for_artifact(path, artifact)
            elif path.startswith(sources) and path.endswith(".md"):
                found += self.for_knowledge(path)
        return found


@dataclass(frozen=True)
class Verdict:
    requirement: Requirement
    approvers: tuple[str, ...]
    by_authorship: bool = False

    @property
    def met(self) -> bool:
        return bool(self.approvers) or self.by_authorship


def fit(description: str) -> str:
    return description if len(description) <= DESCRIPTION_LIMIT else description[: DESCRIPTION_LIMIT - 1] + "…"


@dataclass(frozen=True)
class Status:
    state: str
    description: str

    @classmethod
    def of(cls, verdicts: list[Verdict]) -> "Status":
        waiting = sorted({v.requirement.group for v in verdicts if not v.met})
        if waiting:
            return cls("pending", fit(f"Waiting for approval from: {', '.join(waiting)}"))
        return cls("success", "Every required approval is on the latest commit" if verdicts else "Nothing in this pull request needs acceptance approval")

    @classmethod
    def broken(cls) -> "Status":
        return cls("error", "Approvals could not be checked. The run's log says why.")


class CommitStatus:
    def __init__(self, shell: Shell, repo: str, sha: str, url: str):
        self.shell = shell
        self.repo = repo
        self.sha = sha
        self.url = url

    def publish(self, status: Status) -> bool:
        fields = [f"state={status.state}", f"context={CONTEXT}", f"description={status.description}"]
        if self.url:
            fields.append(f"target_url={self.url}")
        try:
            self.shell(["api", f"repos/{self.repo}/statuses/{self.sha}", *(part for field in fields for part in ("-f", field))])
        except Exception as error:
            print(f"::warning::The {CONTEXT} status could not be written, so this run's own result carries the verdict. {error}")
            return False
        return True


def settle(verdicts: list[Verdict], target: CommitStatus | None) -> int:
    if target is not None and target.publish(Status.of(verdicts)):
        return 0
    return 0 if all(v.met for v in verdicts) else 1


@contextmanager
def failure_reported(target: CommitStatus | None) -> Iterator[None]:
    try:
        yield
    except Exception:
        if target is not None:
            target.publish(Status.broken())
        raise


def person(actor: dict | None) -> str | None:
    actor = actor or {}
    login = actor.get("login", "").lower()
    return None if not login or actor.get("is_bot") or login.endswith("[bot]") else login


def agent_logins(excluded: frozenset[str]) -> set[str]:
    return {login.lower().removesuffix("[bot]") for login in excluded}


def author(pr: dict, excluded: frozenset[str]) -> str | None:
    login = person(pr.get("author"))
    return None if login in agent_logins(excluded) else login


def approvers(pr: dict, excluded: frozenset[str], after: str = "") -> frozenset[str]:
    agents = agent_logins(excluded)
    latest = {}
    for review in sorted(pr.get("reviews", []), key=lambda r: r.get("submittedAt") or ""):
        login = person(review.get("author"))
        if login and review.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            current = (review.get("commit") or {}).get("oid") == pr.get("headRefOid")
            latest[login] = review["state"] if current and (review.get("submittedAt") or "") > after else "STALE"
    author = (pr.get("author") or {}).get("login", "").lower().removesuffix("[bot]")
    return frozenset(login for login, state in latest.items() if state == "APPROVED" and login != author and login not in agents)


def evaluate(requirements: list[Requirement], approved: frozenset[str], directory: Directory, writer: str | None = None) -> list[Verdict]:
    verdicts = []
    for r in requirements:
        members = directory.resolve(r.entries)
        verdicts.append(Verdict(r, tuple(sorted(approved & members)), writer is not None and members == {writer}))
    return verdicts


def report(verdicts: list[Verdict]) -> str:
    if not verdicts:
        return "### OpenSDLC approvals\n\nNothing in this PR needs acceptance approval."
    lines = ["### OpenSDLC approvals", "", "| | Subject | Needs | Why | Approved by |", "| :- | :- | :- | :- | :- |"]
    for v in verdicts:
        approved = ", ".join(v.approvers) or ("met by authorship: the author is its only approver" if v.by_authorship else "–")
        lines.append(f"| {'✅' if v.met else '❌'} | `{v.requirement.subject}` | {v.requirement.group} ({', '.join(v.requirement.entries) or 'no members configured'}) | {v.requirement.reason} | {approved} |")
    return "\n".join(lines)


def required_reviewers(requirements: list[Requirement]) -> tuple[list[str], list[str]]:
    users, teams = set(), set()
    for requirement in requirements:
        for entry in requirement.entries:
            name = entry.lstrip("@")
            (teams if "/" in name else users).add(name.split("/", 1)[1] if "/" in name else name)
    return sorted(users), sorted(teams)


def pull_request(number: int, shell: Shell = run_gh) -> dict:
    return json.loads(shell(["pr", "view", str(number), "--json", "author,reviews,baseRefOid,headRefOid,body"]))


def description_edited(number: int, shell: Shell = run_gh) -> str:
    answer = json.loads(shell(["api", "graphql", "-f", f"query={LAST_EDIT}", "-F", "owner={owner}", "-F", "name={repo}", "-F", f"number={number}"]))
    return answer["data"]["repository"]["pullRequest"]["lastEditedAt"] or ""
