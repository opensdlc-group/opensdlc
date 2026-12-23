# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import contextlib
import io
import json
import unittest

from opensdlc.reviewing import GitHubReviews, PullRequestPublisher, Tally, cleared, earlier_findings, key_counts, publish, rated_comments, tallies, tuning, unthreaded


def pr(number, findings, nit=0):
    tally = {"important": len(findings), "nit": nit, "findings": findings}
    return {"number": number, "comments": [{"body": "older"}, {"body": f"summary <!-- opensdlc:review {json.dumps(tally)} -->"}]}


def inline(axis, severity, key, up=0, down=0, login="github-actions[bot]", line=12):
    return {"user": {"login": login}, "body": f"**[{axis} · {severity} · {key}]** detail", "reactions": {"+1": up, "-1": down}, "line": line}


class History(unittest.TestCase):
    def test_keys_are_counted_across_other_prs(self):
        prs = [pr(1, [{"key": "money-as-float"}]), pr(2, [{"key": "money-as-float"}, {"key": "pii-in-logs"}]), pr(3, [{"key": "pii-in-logs"}])]
        self.assertEqual(key_counts(prs, exclude=3), {"money-as-float": 2, "pii-in-logs": 1})

    def test_a_key_counts_once_per_pr(self):
        self.assertEqual(key_counts([pr(1, [{"key": "a"}, {"key": "a"}])]), {"a": 1})

    def test_prs_without_a_tally_are_skipped(self):
        self.assertEqual(tallies([{"number": 9, "comments": [{"body": "lgtm"}]}]), {})


class Tuning(unittest.TestCase):
    def test_a_finding_counts_as_acted_on_when_its_lines_changed_unless_a_thumb_says_otherwise(self):
        rated = rated_comments([
            inline("spec", "important", "missing-auth", up=3),
            inline("spec", "nit", "unrated-but-fixed", line=None),
            inline("standards", "nit", "naming", down=2),
            inline("standards", "nit", "naming", down=1, up=0),
            inline("security", "nit", "fixed-then-disowned", down=1, line=None),
            {"user": {"login": "pat"}, "body": "a human comment", "reactions": {"+1": 5}},
            inline("security", "important", "x", up=1, login="pat"),
        ], frozenset({"github-actions[bot]"}))
        data, markdown = tuning(rated, {1: {"nit": 6}, 2: {"nit": 5}}, nit_cap=5)
        self.assertEqual(data["precision"], {"spec": 1.0, "standards": 0.0, "security": 0.0})
        self.assertTrue(any("Tighten the standards axis" in s for s in data["suggestions"]))
        self.assertTrue(any("Nits average 5.5" in s for s in data["suggestions"]))
        self.assertTrue(any("`naming` were voted down 2 times" in s for s in data["suggestions"]))
        self.assertIn("**spec**: 100% acted on", markdown)

    def test_a_key_people_have_also_voted_up_is_narrowed_not_dropped(self):
        rated = rated_comments([inline("spec", "nit", "unpinned", down=1), inline("spec", "nit", "unpinned", down=1), inline("spec", "nit", "unpinned", up=1)], frozenset({"github-actions[bot]"}))
        data, _ = tuning(rated, {1: {"nit": 3}}, nit_cap=5)
        said = [s for s in data["suggestions"] if "`unpinned`" in s]
        self.assertEqual(said, ["Findings keyed `unpinned` were voted down 2 times and up 1; the rule catches real mistakes too, so narrow it in REVIEW.md to leave out the cases voted down."])

    def test_no_findings_says_so(self):
        _, markdown = tuning([], {}, 5)
        self.assertIn("The reviewer posted no inline findings.", markdown)


def finding(severity="important", key="missing-auth-check", line=12, **extra):
    return {"axis": "security", "severity": severity, "key": key, "file": "src/a.ts", "line": line, "summary": "No auth.", **extra}


class FakeTarget:
    def __init__(self, placeable):
        self.placeable = placeable
        self.inlined = []
        self.posted = None
        self.resolved_against = None

    def resolve_cleared(self, tally):
        self.resolved_against = tally

    def inline(self, f):
        self.inlined.append(f.key)
        return f.key in self.placeable

    def upsert(self, body):
        self.posted = body


class Publishing(unittest.TestCase):
    def test_counts_come_from_valid_findings_not_the_agents_totals(self):
        tally = Tally.of({"important": 9, "nit": 9, "findings": [finding(), finding(axis="vibes"), finding(key="Bad Key"), "junk", finding("nit", "naming")]})
        self.assertEqual((tally.count("important"), tally.count("nit")), (1, 1))
        self.assertEqual(tally.marker()["axes"], {"standards": 0, "spec": 0, "security": 2})

    def test_nits_are_capped_and_unplaceable_findings_go_in_the_summary(self):
        tally = Tally.of({"findings": [finding(), finding("nit", "a"), finding("nit", "b"), finding(key="whole-file", line=None)]})
        target = FakeTarget({"a"})
        markdown = publish(tally, target, nit_cap=1)
        self.assertEqual(target.inlined, ["missing-auth-check", "a"])
        self.assertIn("#### Findings not on a changed line", markdown)
        self.assertIn("`src/a.ts:12` No auth.", markdown)
        self.assertIn("**[security · important · whole-file]** `src/a.ts` No auth.", markdown)
        self.assertEqual(target.posted, markdown)
        self.assertIs(target.resolved_against, tally)

    def test_repeats_suggest_agents_md_rules_and_the_marker_round_trips(self):
        tally = Tally.of({"agentsMdOutdated": True, "findings": [finding(repeat=True, suggestedRule="Routes go through requireAuth() --> always.")]})
        markdown = tally.markdown([])
        self.assertIn("- `missing-auth-check`: Routes go through requireAuth() --> always.", markdown)
        self.assertIn("makes `AGENTS.md` outdated", markdown)
        self.assertEqual(tallies([{"number": 1, "comments": [{"body": markdown}]}])[1], tally.marker())

    def test_notes_for_others_are_listed_apart_and_never_counted(self):
        tally = Tally.of({"findings": [finding("nit", "naming")], "notes": [
            {"for": "opensdlc", "summary": "The spec's pins are stale, and only the pipeline sets them."},
            {"for": "owner", "summary": "interface.md does not list `clear`."},
            {"for": "someone", "summary": "dropped"}, {"for": "owner"}, "junk"]})
        markdown = tally.markdown([])
        self.assertEqual((tally.count("important"), tally.count("nit"), len(tally.notes)), (0, 1, 2))
        self.assertIn("Nothing important remains; the nits are optional.", markdown)
        self.assertIn("- For OpenSDLC, to fix upstream: The spec's pins are stale, and only the pipeline sets them.", markdown)
        self.assertIn("- For the owner of the document it names: interface.md does not list `clear`.", markdown)
        self.assertEqual(tallies([{"number": 1, "comments": [{"body": markdown}]}])[1]["notes"][1], {"for": "owner", "summary": "interface.md does not list `clear`."})
        self.assertIn("Nothing important remains.", Tally.of({}).markdown([]))
        self.assertNotIn("Nothing important remains", Tally.of({"findings": [finding()]}).markdown([]))

    def test_inline_comments_carry_the_rating_tag(self):
        f = Tally.of({"findings": [finding(policy="secure-api-review")]}).findings[0]
        self.assertEqual(rated_comments([{"user": {"login": "bot"}, "body": f.comment(), "reactions": {"+1": 1}}], frozenset())[0].key, "missing-auth-check")


def thread(body, up=0, down=0, outdated=False, replies=(), path="src/a.ts", line=12):
    votes = [{"content": "THUMBS_UP", "reactors": {"totalCount": up}}, {"content": "THUMBS_DOWN", "reactors": {"totalCount": down}}]
    comments = [{"author": {"login": "bot"}, "body": body, "reactionGroups": votes}]
    comments += [{"author": {"login": login}, "body": text, "reactionGroups": []} for login, text in replies]
    return {"path": path, "line": line, "originalLine": line, "isOutdated": outdated, "comments": {"nodes": comments}}


class Earlier(unittest.TestCase):
    def test_each_finding_takes_its_status_from_votes_changed_lines_and_replies(self):
        tag = "**[spec · nit · unpinned-context]** Pin the ADR.\n\nPolicy: `x`"
        found = earlier_findings([
            thread(tag, down=1, replies=[("pat", "We pin ADRs at the plan stage.")]),
            thread(tag, up=1),
            thread(tag, outdated=True),
            thread(tag, replies=[("pat", "Done in another file.")]),
            thread(tag, replies=[("bot", "A note from the reviewer itself.")]),
            thread("A person's own comment."),
        ])
        self.assertEqual([f.status for f in found], ["declined", "fixed", "fixed", "answered", "open"])
        self.assertEqual(found[0].marker(), {"finding": "**[spec · nit · unpinned-context]**", "file": "src/a.ts", "line": 12, "summary": "Pin the ADR.",
                                             "status": "declined", "replies": ["We pin ADRs at the plan stage."]})

    def test_a_finding_the_last_tally_listed_without_a_thread_is_carried_as_listed(self):
        threaded = earlier_findings([thread("**[security · important · missing-auth-check]** No auth.")])
        tally = Tally.of({"findings": [finding(), finding("nit", "whole-file", line=None)]}).marker()
        self.assertEqual([(f.tag, f.status) for f in unthreaded(tally, threaded)], [("**[security · nit · whole-file]**", "listed")])


class Clearing(unittest.TestCase):
    def test_only_the_reviewers_own_open_unanswered_threads_whose_finding_did_not_come_back_are_cleared(self):
        def node(id_, key, resolved=False, replies=(), path="src/a.ts"):
            return {**thread(f"**[security · nit · {key}]** Detail.", replies=replies, path=path), "id": id_, "isResolved": resolved}
        threads = [
            node("gone", "old-key"),
            node("still-raised", "missing-auth-check"),
            node("raised-elsewhere", "missing-auth-check", path="src/b.ts"),
            node("already-resolved", "old-key", resolved=True),
            node("answered", "old-key", replies=[("pat", "I disagree.")]),
            {**thread("A person's own comment."), "id": "human", "isResolved": False},
        ]
        tally = Tally.of({"findings": [finding()]})
        self.assertEqual(cleared(threads, tally), ["gone", "raised-elsewhere"])

    def test_a_cleared_thread_is_answered_with_the_commit_and_resolved(self):
        calls = []
        open_thread = {**thread("**[spec · nit · old-key]** Detail."), "id": "T1", "isResolved": False}

        def shell(args):
            calls.append(args)
            if "--paginate" in args:
                return json.dumps([{"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [open_thread]}}}}}])
            return "{}"
        self.assertEqual(PullRequestPublisher(shell, "o/r", 4, "abc123").resolve_cleared(Tally.of({"findings": []})), 1)
        mutation = calls[-1]
        self.assertIn("thread=T1", mutation)
        self.assertIn("body=Cleared in abc123: this finding did not come back.", mutation)
        self.assertIn("resolveReviewThread", next(a for a in mutation if a.startswith("query=")))

    def test_a_failure_to_resolve_leaves_the_threads_open_and_the_review_published(self):
        def shell(args):
            raise RuntimeError("HTTP 403: Resource not accessible by integration")
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(PullRequestPublisher(shell, "o/r", 4, "abc123").resolve_cleared(Tally.of({"findings": []})), 0)
        self.assertIn("::warning::", printed.getvalue())


class Client(unittest.TestCase):
    def test_a_rejected_inline_comment_is_reported_not_raised(self):
        def shell(args):
            raise RuntimeError("line not in diff")
        f = Tally.of({"findings": [finding()]}).findings[0]
        self.assertFalse(PullRequestPublisher(shell, "o/r", 4, "abc").inline(f))

    def test_the_tally_comment_is_edited_in_place(self):
        calls = []

        def shell(args):
            calls.append(args)
            if args[1].endswith("/issues/4/comments") and "--slurp" in args:
                return json.dumps([[{"id": 7, "user": {"type": "Bot"}, "body": '<!-- opensdlc:review {"important": 0} -->'},
                                    {"id": 8, "user": {"type": "User"}, "body": '<!-- opensdlc:review {"important": 5} -->'}]])
            return "{}"
        PullRequestPublisher(shell, "o/r", 4, "abc").upsert("new")
        self.assertEqual(calls[-1], ["api", "-X", "PATCH", "repos/o/r/issues/comments/7", "-f", "body=new"])

    def test_review_threads_flatten_paginated_pages(self):
        page = {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [{"path": "a"}]}}}}}
        calls = []
        github = GitHubReviews(lambda args: calls.append(args) or json.dumps([page, page]))
        self.assertEqual(github.threads("o/r", 4), [{"path": "a"}, {"path": "a"}])
        self.assertEqual(calls[0][:4], ["api", "graphql", "--paginate", "--slurp"])
        self.assertIn("-F", calls[0])
        self.assertEqual(calls[0][-6:], ["-F", "owner=o", "-F", "name=r", "-F", "number=4"])

    def test_inline_comments_flatten_paginated_pages(self):
        github = GitHubReviews(lambda args: json.dumps([[{"id": 1}], [{"id": 2}]]))
        self.assertEqual([c["id"] for c in github.inline_comments("o/r", 4)], [1, 2])


if __name__ == "__main__":
    unittest.main()
