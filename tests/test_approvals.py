# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import json
import unittest
from pathlib import Path

from support import git, git_repo, temp_project
from test_artifacts import change, set_status
from test_knowledge import policy

from opensdlc import planmatch
from opensdlc.approvals import CONTEXT, ApprovalRules, CommitStatus, Directory, Requirement, Status, Verdict, approvers, author, description_edited, evaluate, failure_reported, report, required_reviewers, settle
from opensdlc.artifacts import Change
from opensdlc.gitio import Git
from opensdlc.knowledge import Knowledge

CONFIG = {
    "approvals": {
        "groups": {"product-owners": ["@org/po"], "tech-leads": ["@org/leads"], "engineers": ["alice", "bob"]},
        "rules": {"intent": {"require": ["product-owners"]}, "spec": {"require": ["product-owners"], "high": ["tech-leads"]},
                  "plan": {"require": ["engineers"], "high": ["tech-leads"]}},
    },
    "knowledge": {"sources": ["knowledge/"]},
}
TEAMS = {"org/po": "pat\npriya", "org/leads": "lee", "org/security": "sam"}


def fake_gh(args):
    team = args[1].removeprefix("orgs/").replace("/teams/", "/").removesuffix("/members")
    if team not in TEAMS:
        raise RuntimeError("HTTP 404")
    return TEAMS[team]


def commit(root: Path, message: str) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return git(root, "rev-parse", "HEAD")


HEAD_OID = "c0ffee"


def review(login, state, at="2026-10-20T00:00:00Z", oid=HEAD_OID):
    return {"author": {"login": login}, "state": state, "submittedAt": at, "commit": {"oid": oid}}


class Requirements(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(temp_project(CONFIG))
        policy(self.root)
        self.change = change(self.root, intent="accepted", spec="draft")
        self.base = commit(self.root, "draft spec")

    def requirements(self):
        rules = ApprovalRules(self.root, CONFIG, self.base, Knowledge(self.root, CONFIG))
        return rules.requirements(Git(self.root).changed(self.base, "HEAD"))

    def test_nothing_needs_approval_until_something_is_proposed_for_acceptance(self):
        spec = self.change.get("spec")
        spec.path.write_text(spec.text + "\nMore detail.\n")
        commit(self.root, "edit draft")
        self.assertEqual(self.requirements(), [])

    def test_accepting_a_high_risk_spec_needs_product_owner_tech_lead_and_policy_owner(self):
        spec = self.change.get("spec")
        text = spec.with_meta(status="accepted", risk="high").replace("## Concerns\nReal content.", "## Concerns\n- **Auth** (policy: secure-api-review): gap.")
        spec.path.write_text(text)
        commit(self.root, "propose spec")
        found = {(r.group, r.entries) for r in self.requirements()}
        self.assertEqual(found, {("product-owners", ("@org/po",)), ("tech-leads", ("@org/leads",)), ("owner of secure-api", ("@org/security",))})

    def test_accepting_a_plan_whose_concerns_cite_a_policy_needs_its_owner(self):
        set_status(self.change, "spec", "accepted")
        plan_change = change(self.root, intent="accepted", spec="accepted", plan="draft")
        commit(self.root, "draft plan")
        plan = plan_change.get("plan")
        plan.path.write_text(plan.with_meta(status="accepted").replace("## Concerns\nReal content.", "## Concerns\n- **Hashing** (policy: secure-api-review): which hash."))
        base = git(self.root, "rev-parse", "HEAD")
        commit(self.root, "propose plan")
        rules = ApprovalRules(self.root, CONFIG, base, Knowledge(self.root, CONFIG))
        found = {(r.group, r.entries) for r in rules.requirements(Git(self.root).changed(base, "HEAD"))}
        self.assertEqual(found, {("engineers", ("alice", "bob")), ("owner of secure-api", ("@org/security",))})

    def test_reaccepting_changed_content_needs_approval_but_implemented_does_not(self):
        set_status(self.change, "spec", "accepted")
        plan_change = change(self.root, intent="accepted", spec="accepted", plan="accepted")
        base = commit(self.root, "accepted")
        plan = plan_change.get("plan")
        plan.path.write_text(plan.with_meta(status="implemented"))
        commit(self.root, "implemented")
        rules = ApprovalRules(self.root, CONFIG, base, Knowledge(self.root, CONFIG))
        self.assertEqual(rules.requirements(Git(self.root).changed(base, "HEAD")), [])
        spec = Change.load(plan_change.path).get("spec")
        spec.path.write_text(spec.text + "\nChanged after acceptance.\n")
        commit(self.root, "reaccept")
        groups = [r.group for r in rules.requirements(Git(self.root).changed(base, "HEAD"))]
        self.assertEqual(groups, ["product-owners"])

    def test_rewriting_a_plan_while_marking_it_implemented_needs_approval(self):
        set_status(self.change, "spec", "accepted")
        plan_change = change(self.root, intent="accepted", spec="accepted", plan="accepted")
        base = commit(self.root, "accepted")
        plan = plan_change.get("plan")
        plan.path.write_text(plan.with_meta(status="implemented").replace("## Files that change\nReal content.", "## Files that change\n- `**`: everything"))
        commit(self.root, "implemented with a wider plan")
        rules = ApprovalRules(self.root, CONFIG, base, Knowledge(self.root, CONFIG))
        self.assertEqual([r.group for r in rules.requirements(Git(self.root).changed(base, "HEAD"))], ["engineers"])

    def test_moving_a_knowledge_document_out_still_needs_its_owner(self):
        (self.root / "docs").mkdir()
        git(self.root, "mv", "knowledge/policies/secure-api.md", "docs/secure-api.md")
        commit(self.root, "move")
        self.assertEqual([(r.subject, r.entries) for r in self.requirements()], [("knowledge/policies/secure-api.md", ("@org/security",))])

    def test_paths_with_spaces_and_unicode_are_read_whole(self):
        folder = self.root / "changes" / "café plan"
        folder.mkdir()
        (folder / "plan.md").write_text("x")
        commit(self.root, "odd path")
        self.assertIn("changes/café plan/plan.md", Git(self.root).changed(self.base, "HEAD"))

    def test_knowledge_changes_need_the_existing_owner(self):
        policy(self.root, owner="@org/someone-else", description="Loosened")
        commit(self.root, "policy change")
        found = self.requirements()
        self.assertEqual([(r.subject, r.entries) for r in found], [("knowledge/policies/secure-api.md", ("@org/security",))])

    def test_reviewers_for_requesting_review(self):
        spec = self.change.get("spec")
        spec.path.write_text(spec.with_meta(risk="high"))
        rules = ApprovalRules(self.root, CONFIG, "HEAD", Knowledge(self.root, CONFIG))
        users, teams = required_reviewers(rules.for_artifact("changes/2026-10-claims-status/spec.md", Change.load(self.change.path).get("spec")))
        self.assertEqual((users, teams), ([], ["leads", "po"]))


class Evaluation(unittest.TestCase):
    def test_latest_review_wins_and_authors_agents_and_bots_never_count(self):
        pr = {"author": {"login": "claude[bot]"}, "headRefOid": HEAD_OID, "reviews": [
            review("pat", "APPROVED", "2026-10-20T01:00:00Z"),
            review("pat", "CHANGES_REQUESTED", "2026-10-20T02:00:00Z"),
            review("priya", "APPROVED"),
            review("claude", "APPROVED"),
            review("github-actions[bot]", "APPROVED"),
            review("lee", "COMMENTED"),
        ]}
        self.assertEqual(approvers(pr, frozenset({"claude"})), frozenset({"priya"}))

    def test_bots_never_count_however_their_login_is_spelled(self):
        pr = {"author": {"login": "pat"}, "headRefOid": HEAD_OID, "reviews": [
            review("github-actions", "APPROVED"),
            {**review("renovate", "APPROVED"), "author": {"login": "renovate", "is_bot": True}},
            review("lee", "APPROVED"),
        ]}
        self.assertEqual(approvers(pr, frozenset({"github-actions[bot]"})), frozenset({"lee"}))

    def test_the_author_cannot_approve_their_own_acceptance(self):
        pr = {"author": {"login": "pat"}, "headRefOid": HEAD_OID, "reviews": [review("pat", "APPROVED")]}
        self.assertEqual(approvers(pr, frozenset()), frozenset())

    def test_an_approval_of_an_earlier_commit_does_not_count(self):
        pr = {"author": {"login": "pat"}, "headRefOid": HEAD_OID, "reviews": [
            review("priya", "APPROVED", oid="0ld"),
            review("lee", "APPROVED"),
        ]}
        self.assertEqual(approvers(pr, frozenset()), frozenset({"lee"}))

    def test_each_group_needs_one_of_its_own_members(self):
        root = git_repo(temp_project(CONFIG))
        c = change(root, intent="accepted", spec="draft")
        base = commit(root, "draft")
        spec = c.get("spec")
        spec.path.write_text(spec.with_meta(status="accepted", risk="high"))
        commit(root, "propose")
        requirements = ApprovalRules(root, CONFIG, base, Knowledge(root, CONFIG)).requirements(Git(root).changed(base, "HEAD"))
        verdicts = evaluate(requirements, frozenset({"priya"}), Directory(fake_gh))
        self.assertEqual({v.requirement.group: v.met for v in verdicts}, {"product-owners": True, "tech-leads": False})
        self.assertIn("❌", report(verdicts))
        verdicts = evaluate(requirements, frozenset({"priya", "lee"}), Directory(fake_gh))
        self.assertTrue(all(v.met for v in verdicts))

    def test_a_requirement_only_the_author_could_meet_is_met_by_authorship(self):
        owner = Requirement("knowledge/policies/p.md", "document owner", ("Pat",), "knowledge documents change with their owner's approval")
        leads = Requirement("changes/c/plan.md", "tech-leads", ("@org/leads",), "plan with risk high")
        verdicts = evaluate([owner, leads], frozenset(), Directory(fake_gh), "lee")
        self.assertEqual([(v.met, v.by_authorship) for v in verdicts], [(False, False), (True, True)])
        verdicts = evaluate([owner], frozenset(), Directory(fake_gh), "pat")
        self.assertTrue(verdicts[0].met)
        self.assertIn("| ✅ | `knowledge/policies/p.md` | document owner (Pat) | knowledge documents change with their owner's approval | met by authorship: the author is its only approver |", report(verdicts))

    def test_a_group_with_anyone_besides_the_author_still_needs_their_approval(self):
        product = Requirement("changes/c/spec.md", "product-owners", ("@org/po",), "spec with risk low")
        verdict = evaluate([product], frozenset(), Directory(fake_gh), "pat")[0]
        self.assertFalse(verdict.met)
        self.assertFalse(evaluate([Requirement("changes/c/spec.md", "engineers", (), "plan")], frozenset(), Directory(fake_gh), "pat")[0].met)
        with self.assertRaises(RuntimeError):
            evaluate([Requirement("changes/c/spec.md", "owner of x", ("@org/unknown",), "Concerns cite x")], frozenset(), Directory(fake_gh), "pat")

    def test_an_agent_or_bot_author_is_never_the_author_who_meets_a_requirement(self):
        self.assertEqual(author({"author": {"login": "Pat"}}, frozenset()), "pat")
        self.assertIsNone(author({"author": {"login": "claude"}}, frozenset({"claude"})))
        self.assertIsNone(author({"author": {"login": "app", "is_bot": True}}, frozenset()))
        self.assertIsNone(author({}, frozenset()))

    def test_unreadable_teams_explain_how_to_fix_it(self):
        with self.assertRaises(RuntimeError) as raised:
            Directory(fake_gh).members("@org/unknown")
        self.assertIn("OPENSDLC_ORG_TOKEN", str(raised.exception))

    def test_plain_logins_need_no_lookup(self):
        self.assertEqual(Directory(fake_gh).resolve(("alice", "@Bob")), frozenset({"alice", "bob"}))


def verdict(group: str, *approved_by: str) -> Verdict:
    return Verdict(Requirement("changes/c/spec.md", group, ("@org/team",), "spec with risk high"), approved_by)


class Reporting(unittest.TestCase):
    def test_missing_approvals_wait_given_ones_pass_and_an_unreachable_verdict_is_an_error(self):
        waiting = Status.of([verdict("product-owners", "pat"), verdict("tech-leads"), verdict("owner of security")])
        self.assertEqual(waiting, Status("pending", "Waiting for approval from: owner of security, tech-leads"))
        self.assertEqual(Status.of([verdict("product-owners", "pat")]), Status("success", "Every required approval is on the latest commit"))
        self.assertEqual(Status.of([]), Status("success", "Nothing in this pull request needs acceptance approval"))
        self.assertEqual(Status.broken(), Status("error", "Approvals could not be checked. The run's log says why."))

    def test_a_description_is_cut_to_what_github_takes(self):
        status = Status.of([verdict(f"owner of a-policy-with-a-long-name-{n}") for n in range(9)])
        self.assertEqual(len(status.description), 140)
        self.assertTrue(status.description.endswith("…"))

    def test_the_verdict_is_one_named_status_on_the_commit_judged_and_the_run_passes_while_it_waits(self):
        calls = []
        target = CommitStatus(calls.append, "o/r", "abc123", "https://github.example/o/r/actions/runs/7")
        self.assertEqual(settle([verdict("tech-leads")], target), 0)
        self.assertEqual(CONTEXT, "opensdlc/approvals")
        self.assertEqual(calls, [["api", "repos/o/r/statuses/abc123", "-f", "state=pending", "-f", "context=opensdlc/approvals",
                                  "-f", "description=Waiting for approval from: tech-leads", "-f", "target_url=https://github.example/o/r/actions/runs/7"]])

    def test_any_failure_to_judge_sets_the_error_status_and_fails_the_run(self):
        calls = []
        with self.assertRaises(KeyError):
            with failure_reported(CommitStatus(calls.append, "o/r", "abc123", "")):
                raise KeyError("approvals")
        self.assertEqual([call[call.index("-f") + 1] for call in calls], ["state=error"])

    def test_the_run_carries_the_verdict_when_no_status_can_be_written(self):
        def read_only(args):
            raise RuntimeError("HTTP 403: Resource not accessible by integration")
        for target in (CommitStatus(read_only, "o/r", "abc123", ""), None):
            self.assertEqual(settle([verdict("tech-leads")], target), 1)
            self.assertEqual(settle([verdict("tech-leads", "lee")], target), 0)
            with self.assertRaises(KeyError):
                with failure_reported(target):
                    raise KeyError("approvals")


PLAN = "changes/2026-10-claims-status/plan.md"


class NoChange(unittest.TestCase):
    CONFIG = {**CONFIG, "planMatch": {"required": True}, "riskyPaths": {"src/auth/**": "high"},
              "approvals": {**CONFIG["approvals"], "rules": {**CONFIG["approvals"]["rules"], "no-change": {"require": ["product-owners"], "high": ["tech-leads"]}}}}

    def groups(self, changed, body, config=None):
        root = git_repo(temp_project(self.CONFIG))
        config = config or self.CONFIG
        return [r.group for r in ApprovalRules(root, config, "main", Knowledge(root, config)).for_no_change(changed, body)]

    def test_a_claim_to_need_no_change_needs_a_person_and_more_on_a_risky_path(self):
        self.assertEqual(self.groups(["src/x.py"], "Change: none (tooling)"), ["product-owners"])
        self.assertEqual(self.groups(["src/x.py", "src/auth/token.py"], "Change: none (tooling)"), ["product-owners", "tech-leads"])

    def test_a_pull_request_with_neither_a_plan_nor_a_reason_waits_on_its_description(self):
        for body in ("", "Change: none", "Change: 2026-10-a\nChange: none (tooling)"):
            self.assertEqual(self.groups(["src/x.py"], body), ["a change, or the reason it needs none"], body)
        waiting = Requirement("This pull request", "a change", ("Change: line in the description",), "x")
        self.assertFalse(evaluate([waiting], frozenset({"alice", "pat"}), Directory(fake_gh), "alice")[0].met)

    def test_nothing_is_asked_of_work_a_plan_covers_or_a_repository_that_does_not_require_one(self):
        self.assertEqual(self.groups(["changes/2026-10-a/intent.md"], ""), [])
        self.assertEqual(self.groups(["src/x.py"], "Change: none (tooling)", {**self.CONFIG, "planMatch": {}}), [])

    def test_an_approval_from_before_the_description_was_last_edited_does_not_count(self):
        pr = {"author": {"login": "pat"}, "headRefOid": HEAD_OID, "reviews": [
            review("priya", "APPROVED", "2026-10-20T01:00:00Z"), review("lee", "APPROVED", "2026-10-20T03:00:00Z")]}
        self.assertEqual(approvers(pr, frozenset(), after="2026-10-20T02:00:00Z"), frozenset({"lee"}))
        self.assertEqual(approvers(pr, frozenset(), after="2026-10-20T03:00:00Z"), frozenset())

    def test_the_last_edit_is_read_from_github(self):
        def shell(answer):
            return lambda args: json.dumps({"data": {"repository": {"pullRequest": {"lastEditedAt": answer}}}})
        self.assertEqual(description_edited(7, shell("2026-10-20T02:00:00Z")), "2026-10-20T02:00:00Z")
        self.assertEqual(description_edited(7, shell(None)), "")


class PlanMatch(unittest.TestCase):
    def setUp(self):
        self.root = temp_project({})
        c = change(self.root, intent="accepted", spec="accepted", plan="accepted")
        plan = c.get("plan")
        plan.path.write_text(plan.text.replace("## Files that change\nReal content.", "## Files that change\n- `src/claims/status.py`: new\n- `tests/test_status.py`: new"))

    def check(self, changed, body="", config=None, before=None):
        return planmatch.check(self.root, changed, body, config or {}, before or self.committed)

    def committed(self, path):
        file = self.root / path
        return file.read_text() if file.is_file() else None

    def test_artifact_only_prs_pass(self):
        self.assertTrue(self.check(["changes/2026-10-claims-status/spec.md"]).ok)

    def test_unreferenced_code_passes_unless_required(self):
        self.assertTrue(self.check(["src/x.py"]).ok)
        self.assertFalse(self.check(["src/x.py"], config={"planMatch": {"required": True}}).ok)

    def test_a_pull_request_that_says_why_it_needs_no_change_passes_a_required_match(self):
        required = {"planMatch": {"required": True}, "approvals": {"rules": {"no-change": {"require": ["engineers"]}}}}
        for body in ("Change: none (dependency update)", "Bumps it.\r\nchange: None (dependency update)\r\n"):
            result = self.check(["src/x.py"], body, required)
            self.assertTrue(result.ok, body)
            self.assertIn("dependency update", result.message)
        for body in ("Change: none", "Change: none ()", "Change: none ( )"):
            result = self.check(["src/x.py"], body, required)
            self.assertFalse(result.ok, body)
            self.assertIn("Change: none (<reason>)", result.message)

    def test_a_claim_nobody_is_named_to_approve_fails_a_required_match(self):
        result = self.check(["src/x.py"], "Change: none (tooling)", {"planMatch": {"required": True}})
        self.assertFalse(result.ok)
        self.assertIn("approvals.rules.no-change", result.message)

    def test_a_named_change_is_held_to_its_plan_even_beside_a_claim_to_need_none(self):
        body = "Change: 2026-10-claims-status\nChange: none (tooling)"
        self.assertEqual(self.check(["src/other.py"], body).extras, ("src/other.py",))

    def test_files_outside_the_plan_fail(self):
        result = self.check(["src/claims/status.py", "src/other.py"], "Change: 2026-10-claims-status")
        self.assertFalse(result.ok)
        self.assertEqual(result.extras, ("src/other.py",))

    def test_matching_files_pass_whether_referenced_by_body_or_by_the_plan_in_the_diff(self):
        self.assertTrue(self.check(["src/claims/status.py", "tests/test_status.py"], "Change: changes/2026-10-claims-status/").ok)
        changed = ["src/claims/status.py", "src/other.py", PLAN]
        self.assertEqual(self.check(changed, before=self.base(extra="\nAn earlier line.\n")).extras, ("src/other.py",))
        set_status(Change.load(self.root / "changes/2026-10-claims-status"), "plan", "implemented")
        self.assertEqual(self.check(changed, before=self.base(status="accepted")).extras, ("src/other.py",), "marking the plan implemented is work on it")

    def test_reopening_or_re_pinning_a_plan_beside_a_knowledge_change_is_not_work_on_it(self):
        changed = ["knowledge/policies/security.md", PLAN]
        self.assertTrue(self.check(changed, before=self.base(spec="spec.md@000000000000")).ok)
        set_status(Change.load(self.root / "changes/2026-10-claims-status"), "plan", "draft")
        self.assertTrue(self.check(changed, before=self.base(status="accepted")).ok)
        self.assertEqual(self.check(changed, "Change: 2026-10-claims-status", before=self.base(status="accepted")).extras, ("knowledge/policies/security.md",), "a change named in the description is still held to its plan")

    def base(self, extra="", **meta):
        plan = Change.load(self.root / "changes/2026-10-claims-status").get("plan")
        text = (plan.with_meta(**meta) if meta else plan.text) + extra
        return lambda path: text if path == PLAN else self.committed(path)

    def test_the_plan_must_be_accepted_on_the_base_branch(self):
        def draft(path):
            return self.committed(path).replace("status: accepted", "status: draft")
        body = "Change: 2026-10-claims-status"
        self.assertFalse(self.check(["src/claims/status.py"], body, before=draft).ok)
        self.assertFalse(self.check(["src/claims/status.py"], body, before=lambda path: None).ok)

    def test_only_valid_change_ids_are_read_from_the_body(self):
        self.assertEqual(planmatch.referenced_changes([], "Change: ..\nchange: 2026-10-a\nChange: Upper\nChange: changes/2026-10-b/"), ["2026-10-a", "2026-10-b"])

    def test_a_changed_file_below_its_risky_path_floor_fails_even_when_the_plan_lists_it_by_glob(self):
        plan = Change.load(self.root / "changes/2026-10-claims-status").get("plan")
        plan.path.write_text(plan.text.replace("- `src/claims/status.py`: new", "- `src/**`: everything"))
        config = {"riskyPaths": {"src/claims/auth/**": "high"}}
        self.assertTrue(self.check(["src/claims/status.py"], "Change: 2026-10-claims-status", config).ok)
        result = self.check(["src/claims/auth/token.py"], "Change: 2026-10-claims-status", config)
        self.assertFalse(result.ok)
        self.assertEqual(result.extras, ("src/claims/auth/token.py",))
        self.assertIn("needs at least 'high' risk", result.message)

    def test_ignored_paths_and_missing_plans(self):
        self.assertTrue(self.check(["package-lock.json"], "Change: 2026-10-claims-status", {"planMatch": {"ignore": ["**/package-lock.json", "package-lock.json"]}}).ok)
        self.assertFalse(self.check(["src/a.py"], "Change: 2026-10-nothing").ok)


if __name__ == "__main__":
    unittest.main()
