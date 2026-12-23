# Copyright 2026 The OpenSDLC Authors
# SPDX-License-Identifier: Apache-2.0

import json
import os
import re
import subprocess
import unittest

from support import REPO, TEMPLATE, temp_project

from opensdlc.toolset import toolset

WORKFLOWS = TEMPLATE / ".github" / "workflows"
ACTIONS = TEMPLATE / ".github" / "actions"
AGENT_STEP = (ACTIONS / "opensdlc-agent" / "action.yml").read_text()
JOB = re.compile(r"^  ([\w-]+):\n((?:(?:    .*)?\n)*)", re.M)
WRITE = re.compile(r"^\s+[\w-]+: write$", re.M)
AGENT = "uses: ./.github/actions/opensdlc-agent"
TRIGGERS = re.compile(r"^on:\n((?:  .*\n)+)", re.M)
SESSION = re.compile(r"^    - uses: (anthropics/claude-code-action(?:/base-action)?)@(\w{40}) # (v[\d.]+)\n((?:      .*\n)+)", re.M)
ALLOWED = re.compile(r'^\s+allowed-tools: "?([^"\n]*)"?$', re.M)
OFFERED = re.compile(r'^\s+tools: "?([^"\n]*)"?$', re.M)
CREDENTIALS = {
    "anthropic-api-key": "secrets.ANTHROPIC_API_KEY",
    "claude-code-oauth-token": "secrets.CLAUDE_CODE_OAUTH_TOKEN",
}
CREDENTIAL_CHECK = re.compile(r"- name: Check the session has exactly one credential\n.*?\n      run: \|\n((?:        [^\n]*\n)+)", re.S)
IDENTITY = "uses: ./.github/actions/opensdlc-identity"
IDENTITY_CHECK = re.compile(r"\n      run: \|\n((?:        [^\n]*\n)+)")
MATRIX = re.compile(r"^\$\{\{ matrix\.(\w*)AllowedTools \}\}$|^\$\{\{ matrix\.allowedTools \}\}$")
BUILD_TOOLS = "${{ steps.build.outputs.allowedTools }}"
INVOCATION = re.compile(r"^\s*(?:run: )?python3? (?P<flags>(?:-\w+ )*)-m opensdlc", re.M)


def split(path):
    head, body = path.read_text().split("\njobs:\n", 1)
    return head, dict(JOB.findall(body + "\n"))


def triggers(head):
    return set(re.findall(r"^  (\w+):", TRIGGERS.search(head).group(1), re.M))


def agent_jobs():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        head, jobs = split(path)
        for name, body in jobs.items():
            if AGENT in body:
                yield f"{path.name}:{name}", path.name, head, body


class AgentJobs(unittest.TestCase):
    def test_these_are_the_agent_jobs(self):
        self.assertEqual({where for where, *_ in agent_jobs()}, {
            "opensdlc-advance.yml:agent", "opensdlc-advance.yml:gate", "opensdlc-ci-triage.yml:agent", "opensdlc-claude.yml:agent",
            "opensdlc-intake.yml:agent", "opensdlc-monitor.yml:agent", "opensdlc-review.yml:reviewer",
        })

    def test_an_agent_on_a_pull_request_skips_dependabot_which_gets_no_secrets(self):
        agents = [(where, body) for where, _, head, body in agent_jobs() if triggers(head) & {"pull_request", "pull_request_target"}]
        self.assertTrue(agents)
        for where, body in agents:
            self.assertIn("github.actor != 'dependabot[bot]'", body, where)

    def test_every_agent_runs_in_the_sandbox(self):
        for where, _, _, body in agent_jobs():
            self.assertIn("uses: ./.github/actions/opensdlc-sandbox", body, where)
        self.assertIn("settings: .opensdlc/ci-settings.json", AGENT_STEP)

    def test_a_cd_cannot_move_the_path_rules_agents_are_held_to(self):
        for path in (TEMPLATE / ".opensdlc" / "ci-settings.json", REPO / "docs" / "managed-settings.example.json"):
            self.assertEqual(json.loads(path.read_text())["env"]["CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR"], "1", path.name)

    def test_headless_agents_hold_no_write_permission_or_credentials(self):
        for where, workflow, head, body in agent_jobs():
            self.assertIsNone(WRITE.search(head), where)
            self.assertIsNone(WRITE.search(body), where)
            self.assertIn("persist-credentials: false", body, where)
            self.assertNotIn("github-token", body, where)
        self.assertNotIn("github_token", AGENT_STEP)

    def test_every_headless_agent_is_offered_only_the_tools_its_permissions_name(self):
        for where, workflow, _, body in agent_jobs():
            allowed, offered = ALLOWED.search(body), OFFERED.search(body)
            self.assertIsNotNone(allowed, where)
            self.assertIsNotNone(offered, where)
            matrix = MATRIX.match(allowed.group(1))
            if matrix:
                self.assertEqual(offered.group(1), "${{ matrix.%s }}" % (f"{matrix.group(1)}Tools" if matrix.group(1) else "tools"), where)
            elif allowed.group(1) == BUILD_TOOLS:
                self.assertEqual(offered.group(1), "${{ steps.build.outputs.tools }}", where)
            else:
                self.assertEqual(offered.group(1), toolset(allowed.group(1)), where)

    def test_every_stage_session_runs_on_the_model_its_stage_names(self):
        body = split(WORKFLOWS / "opensdlc-advance.yml")[1]
        self.assertIn("model: ${{ matrix.model }}", body["agent"])
        self.assertIn("model: ${{ matrix.gateModel }}", body["gate"])
        self.assertIn("${{ inputs.model && format('--model {0}', inputs.model) || '' }}", AGENT_STEP)

    def test_a_session_with_a_prompt_always_names_its_tools(self):
        self.assertIn("""--allowedTools "${{ inputs.allowed-tools }}" --tools "${{ inputs.tools }}"\n""", AGENT_STEP)
        for where, _, _, body in agent_jobs():
            self.assertIn("prompt: ", body, where)

    def test_a_sandboxed_command_still_needs_a_rule_that_names_it(self):
        self.assertIs(json.loads((TEMPLATE / ".opensdlc" / "ci-settings.json").read_text())["sandbox"]["autoAllowBashIfSandboxed"], False)

    def test_a_private_plugin_repository_is_read_with_its_own_token_and_never_kept(self):
        action = (ACTIONS / "opensdlc-plugin" / "action.yml").read_text()
        self.assertIn("token: ${{ inputs.token || github.token }}", action)
        self.assertIn("persist-credentials: false", action)
        steps = [match for workflow in WORKFLOWS.glob("*.yml")
                 for match in re.finditer(r"uses: \./\.github/actions/opensdlc-plugin\n(.*)\n(.*)\n", workflow.read_text())]
        self.assertTrue(steps)
        for step in steps:
            self.assertEqual((step.group(1).strip(), step.group(2).strip()), ("with:", "token: ${{ secrets.OPENSDLC_PLUGIN_TOKEN }}"))

    def test_pipeline_sessions_leave_out_the_skills_claude_code_bundles(self):
        self.assertIs(json.loads((TEMPLATE / ".opensdlc" / "ci-settings.json").read_text())["disableBundledSkills"], True)

    def test_nothing_from_the_workspace_runs_after_the_agent(self):
        for where, workflow, _, body in agent_jobs():
            after = body.split(AGENT, 1)[1]
            self.assertNotIn("uses: ./", after, where)
            self.assertNotIn("python -m opensdlc", after, where)
            if "opensdlc.patch" in after:
                self.assertIn("GIT_DIR: ${{ runner.temp }}/pristine.git", after, where)

    def test_agent_patches_are_checked_before_a_pull_request_opens(self):
        for path in sorted(WORKFLOWS.glob("*.yml")):
            _, jobs = split(path)
            if not any(AGENT in body and "opensdlc.patch" in body for body in jobs.values()):
                continue
            for name, body in jobs.items():
                if "create-pull-request" in body:
                    self.assertIn("uses: ./.github/actions/opensdlc-apply", body, f"{path.name}:{name}")

    def test_pipeline_commits_are_authored_by_the_actions_bot(self):
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for name, body in split(path)[1].items():
                if "create-pull-request" in body:
                    self.assertIn("author: github-actions[bot] <", body, f"{path.name}:{name}")


class OneAgentStep(unittest.TestCase):
    def check(self, **credentials):
        env = {"PATH": os.environ["PATH"], "API_KEY": "", "OAUTH_TOKEN": "", **credentials}
        script = "".join(line[8:] for line in CREDENTIAL_CHECK.search(AGENT_STEP).group(1).splitlines(keepends=True))
        done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], env=env, capture_output=True, text=True)
        return done.returncode, done.stdout

    def test_only_the_shared_step_names_the_agent_and_it_never_holds_a_github_token(self):
        self.assertEqual([path.name for path in WORKFLOWS.glob("*.yml") if "claude-code-action" in path.read_text()], [])
        (action, _, _, inputs), = SESSION.findall(AGENT_STEP)
        self.assertEqual(action, "anthropics/claude-code-action/base-action")
        self.assertIn("prompt: ${{ inputs.prompt }}\n", inputs)

    def test_a_stage_can_be_run_again_from_a_base_commit(self):
        head, jobs = split(WORKFLOWS / "opensdlc-advance.yml")
        self.assertEqual(triggers(head), {"push", "workflow_dispatch"})
        self.assertRegex(head, r"  workflow_dispatch:\n    inputs:\n      base:\n(?:        .*\n)*        required: true\n")
        self.assertIn("BEFORE: ${{ inputs.base || github.event.before }}", jobs["due"])
        self.assertIn("if: github.event_name == 'push' && ", jobs["link"])

    def test_every_session_is_handed_every_credential_the_step_accepts(self):
        for where, _, _, body in agent_jobs():
            for name, source in CREDENTIALS.items():
                self.assertEqual(body.count(f"{name}: ${{{{ {source} }}}}"), body.count(AGENT), f"{where}: {name}")
        for name in CREDENTIALS:
            self.assertIn(f"{name.replace('-', '_')}: ${{{{ inputs.{name} }}}}", AGENT_STEP)

    def test_one_credential_runs(self):
        for one in ({"API_KEY": "k"}, {"OAUTH_TOKEN": "t"}):
            self.assertEqual(self.check(**one), (0, ""), one)

    def test_no_credential_stops_the_job(self):
        code, said = self.check()
        self.assertEqual(code, 1)
        self.assertIn("::error::The agent has no credential.", said)

    def test_both_credentials_stop_the_job(self):
        code, said = self.check(API_KEY="k", OAUTH_TOKEN="t")
        self.assertEqual(code, 1)
        self.assertIn("are both set. Keep one.", said)

    def test_the_eval_suite_takes_either_credential(self):
        text = (WORKFLOWS / "opensdlc-evals.yml").read_text()
        for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"):
            self.assertIn(f"{name}: ${{{{ secrets.{name} }}}}", text)


    def test_dependabot_watches_every_shared_step_for_new_action_versions(self):
        steps = sorted(path.parent.name for path in ACTIONS.glob("*/action.yml") if "uses: " in path.read_text())
        for path, prefix in ((REPO / ".github" / "dependabot.yml", "/plugin/template"), (TEMPLATE / ".github" / "dependabot.yml", "")):
            watched = re.findall(rf"^      - {prefix}/\.github/actions/([\w-]+)$", path.read_text(), re.M)
            self.assertEqual(watched, steps, path)


class PullRequestIdentity(unittest.TestCase):
    def test_every_pull_request_opens_as_the_app_or_the_stored_token(self):
        opened = 0
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for name, body in split(path)[1].items():
                if "create-pull-request" not in body:
                    continue
                opened += 1
                where = f"{path.name}:{name}"
                self.assertIn("token: ${{ steps.bot.outputs.token || secrets.OPENSDLC_PR_TOKEN }}", body, where)
                mint = body.index("uses: actions/create-github-app-token@")
                self.assertLess(mint, body.index("create-pull-request"), where)
                step = body[body.rindex("- id: bot", 0, mint):body.index("create-pull-request")]
                self.assertIn("if: vars.OPENSDLC_APP_CLIENT_ID != ''", step, where)
                self.assertIn("client-id: ${{ vars.OPENSDLC_APP_CLIENT_ID }}", step, where)
                self.assertIn("private-key: ${{ secrets.OPENSDLC_APP_PRIVATE_KEY }}", step, where)
        self.assertEqual(opened, 4)

    def check(self, **settings):
        env = {"PATH": os.environ["PATH"], "APP_CLIENT_ID": "", "APP_KEY_SET": "false", "TOKEN_SET": "false", **settings}
        block = IDENTITY_CHECK.search((ACTIONS / "opensdlc-identity" / "action.yml").read_text() + "\n").group(1)
        done = subprocess.run(["bash", "-eo", "pipefail", "-c", "".join(line[8:] for line in block.splitlines(keepends=True))], env=env, capture_output=True, text=True)
        return done.returncode, done.stdout

    def test_either_identity_is_enough(self):
        for one in ({"APP_CLIENT_ID": "Iv1", "APP_KEY_SET": "true"}, {"TOKEN_SET": "true"}):
            self.assertEqual(self.check(**one), (0, ""), one)

    def test_no_identity_names_both_ways_to_give_one(self):
        code, said = self.check()
        self.assertEqual(code, 1)
        for name in ("OPENSDLC_APP_CLIENT_ID", "OPENSDLC_APP_PRIVATE_KEY", "OPENSDLC_PR_TOKEN"):
            self.assertIn(name, said)

    def test_an_app_without_its_key_says_so_even_when_a_token_is_stored(self):
        code, said = self.check(APP_CLIENT_ID="Iv1", TOKEN_SET="true")
        self.assertEqual(code, 1)
        self.assertIn("OPENSDLC_APP_PRIVATE_KEY secret is not set", said)

    def test_a_missing_identity_stops_the_run_before_it_costs_a_session(self):
        for name in ("opensdlc-advance.yml", "opensdlc-intake.yml"):
            agent = split(WORKFLOWS / name)[1]["agent"]
            self.assertLess(agent.index(IDENTITY), agent.index(AGENT), name)

    def test_the_monitor_runs_its_runbook_before_it_needs_an_identity(self):
        jobs = split(WORKFLOWS / "opensdlc-monitor.yml")[1]
        self.assertNotIn(IDENTITY, jobs["agent"])
        self.assertLess(jobs["propose"].index("gh workflow run"), jobs["propose"].index(IDENTITY))
        self.assertLess(jobs["propose"].index(IDENTITY), jobs["propose"].index("create-pull-request"))

    def test_the_check_learns_whether_a_secret_is_set_and_never_its_value(self):
        steps = [body for path in WORKFLOWS.glob("*.yml") for body in re.findall(rf"{re.escape(IDENTITY)}\n        with:\n((?:          .*\n)+)", path.read_text())]
        self.assertEqual(len(steps), 5)
        for step in steps:
            self.assertEqual(step.splitlines(), [
                "          app-client-id: ${{ vars.OPENSDLC_APP_CLIENT_ID }}",
                "          app-private-key-set: ${{ secrets.OPENSDLC_APP_PRIVATE_KEY != '' }}",
                "          token-set: ${{ secrets.OPENSDLC_PR_TOKEN != '' }}",
            ])


class AnsweringAComment(unittest.TestCase):
    JOBS = split(WORKFLOWS / "opensdlc-claude.yml")[1]

    def run_step(self, job, name, answers=(), files=(), **env):
        scratch = temp_project()
        script = re.search(rf"name: {re.escape(name)}\n.*?\n        run: \|\n((?:          [^\n]*\n|\n)+)", self.JOBS[job], re.S).group(1)
        stub = "".join(f"  *'{part}'*) cat <<'EOF'\n{answer}\nEOF\n  ;;\n" for part, answer in answers)
        (scratch / "gh").write_text(f'#!/bin/bash\nprintf "%s\\n" "$*" >> "{scratch}/calls"\ncase "$*" in\n{stub}esac\n')
        (scratch / "gh").chmod(0o755)
        for path, text in files:
            (scratch / path).parent.mkdir(parents=True, exist_ok=True)
            (scratch / path).write_text(text)
        base = {"PATH": f"{scratch}:{os.environ['PATH']}", "RUNNER_TEMP": str(scratch), "GITHUB_OUTPUT": str(scratch / "output"), "GITHUB_REPOSITORY": "o/r", "GITHUB_SHA": "main-sha"}
        done = subprocess.run(["bash", "-e", "-c", "".join(line[10:] or "\n" for line in script.splitlines(keepends=True))], env={**base, **env}, cwd=scratch, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return scratch

    def outputs(self, permission="write", pr="7", **changed):
        view = {"state": "OPEN", "isCrossRepository": False, "headRefName": "feature", "headRefOid": "abc", "files": [{"path": "src/a.ts"}, {"path": "changes/2026-10-a/plan.md"}], **changed}
        answers = [("collaborators/pat/permission", permission), ("pr view", json.dumps(view))]
        output = self.run_step("request", "Check who asked and where", answers, ACTOR="pat", PR=pr, DEFAULT_BRANCH="main") / "output"
        return dict(line.split("=", 1) for line in output.read_text().splitlines()) if output.is_file() else {}

    def test_only_a_person_who_can_write_is_answered(self):
        self.assertEqual(self.outputs(), {"run": "true", "head": "abc", "branch": "feature", "change": "2026-10-a"})
        self.assertEqual(self.outputs("admin")["run"], "true")
        for permission in ("read", "none", ""):
            self.assertEqual(self.outputs(permission), {}, permission)

    def test_a_fork_a_closed_pull_request_and_the_default_branch_are_left_alone(self):
        for refused in ({"isCrossRepository": True}, {"state": "MERGED"}, {"headRefName": "main"}):
            self.assertEqual(self.outputs(**refused), {}, refused)

    def test_a_change_folder_is_in_scope_only_when_the_pull_request_is_about_exactly_one(self):
        for files in ([], [{"path": "changes/README.md"}], [{"path": "changes/2026-10-a/spec.md"}, {"path": "changes/2026-10-b/spec.md"}]):
            self.assertEqual(self.outputs(files=files)["change"], "none", files)

    def test_on_an_issue_there_is_no_branch_to_push_to(self):
        self.assertEqual(self.outputs(pr=""), {"run": "true", "head": "main-sha", "branch": "", "change": "none"})
        self.assertIn("if: needs.request.outputs.branch != ''\n        uses: ./.github/actions/opensdlc-apply", self.JOBS["respond"])

    def threads(self, asked_in):
        def comment(number, body, reply_to=None, line=12):
            return {"id": number, "in_reply_to_id": reply_to, "path": "src/a.ts", "line": line, "original_line": 9, "user": {"login": "pat"}, "body": body}
        pages = [[comment(1, "Use a limit."), comment(2, "Name it.", line=None)], [comment(3, "@claude yes, make the change", reply_to=1)]]
        scratch = self.run_step("agent", "Hand over the request and what surrounds it as files", [("pulls/7/comments", json.dumps(pages))],
                                ACTOR="pat", BODY="yes `$(touch pwned)`", NUMBER="7", BRANCH="feature", THREAD=asked_in)
        self.assertFalse((scratch / "pwned").exists())
        self.assertEqual((scratch / ".opensdlc/out/request.md").read_text(), "From: pat\n\nyes `$(touch pwned)`\n")
        return json.loads((scratch / ".opensdlc/out/review-threads.json").read_text())

    def test_a_reply_in_a_review_thread_comes_with_the_thread_it_is_in(self):
        asked, other = self.threads("1")
        self.assertEqual((asked["askedHere"], asked["file"], asked["line"]), (True, "src/a.ts", 12))
        self.assertEqual([c["body"] for c in asked["comments"]], ["Use a limit.", "@claude yes, make the change"])
        self.assertEqual((other["askedHere"], other["line"]), (False, 9))
        self.assertEqual([t["askedHere"] for t in self.threads("")], [False, False])

    def answer(self, reply="Done.", **env):
        env = {"NUMBER": "7", "THREAD": "", "APPLY": "success", "CHANGED": "", "COMMIT": "", "RUN": "https://run", **env}
        scratch = self.run_step("respond", "Answer where the question was asked", files=[("reply/reply.md", reply)] if reply else [], **env)
        return (scratch / "answer.md").read_text(), (scratch / "calls").read_text()

    def test_the_answer_says_whether_the_change_was_pushed(self):
        self.assertEqual(self.answer()[0], "Done.")
        self.assertIn("Pushed as abc", self.answer(CHANGED="true", COMMIT="abc")[0])
        self.assertIn("The pipeline refused the change", self.answer(APPLY="failure")[0])
        self.assertIn("The branch may have moved on", self.answer(CHANGED="true")[0])
        self.assertIn("Claude left no answer", self.answer(reply="")[0])

    def test_the_answer_goes_where_the_question_was_asked(self):
        self.assertIn("repos/o/r/pulls/7/comments/1/replies", self.answer(THREAD="1")[1])
        self.assertIn("issue comment 7 --repo o/r", self.answer()[1])

    def test_the_answer_is_posted_with_a_token_that_starts_no_workflow(self):
        step = self.JOBS["respond"][self.JOBS["respond"].index("name: Answer where the question was asked"):]
        self.assertIn("GH_TOKEN: ${{ github.token }}", step)

    def test_both_jobs_run_the_default_branchs_pipeline_and_leave_the_swap_out_of_the_patch(self):
        for job in ("agent", "respond"):
            body = self.JOBS[job]
            self.assertIn("ref: ${{ github.event.repository.default_branch }}\n          path: .trusted", body, job)
            self.assertLess(body.index("rm -rf ./.trusted"), body.index("uses: ./.github/actions/"), job)
        swap = re.search(r"for path in (.*); do", self.JOBS["agent"]).group(1).split()
        self.assertEqual(re.findall(r"\(exclude\)([^']+)'", self.JOBS["agent"]), swap)
        self.assertNotIn(".github", swap, "the agent must see the pull request's own workflows")
        prompt = self.JOBS["agent"][self.JOBS["agent"].index("prompt: |"):]
        for path in swap:
            self.assertIn(path, prompt[:prompt.index("so git shows them as changed")], "the agent must know which files are not the pull request's")

    def test_the_change_is_pushed_only_after_the_patch_check_and_never_forced(self):
        respond = self.JOBS["respond"]
        self.assertLess(respond.index("opensdlc-apply"), respond.index("push \"$REMOTE\""))
        self.assertNotRegex(respond, r"--force|\+HEAD")
        self.assertEqual(re.findall(r"permission-([\w-]+): (\w+)", respond), [("contents", "write")])


class Cost(unittest.TestCase):
    FULL_RUNNER = {
        "opensdlc-security.yml:secret-scan": "its action runs in Docker",
        "opensdlc-security.yml:static-analysis": "the scan uses every core",
        "opensdlc-evals.yml:evals": "it runs agents for up to two hours",
        "opensdlc-metrics.yml:collect": "it may take longer than the small runner's 15 minutes",
        "rollback-deploy.yml:rollback": "the repository's own rollback command decides what it needs",
    }

    def test_a_job_runs_on_the_small_runner_unless_it_runs_an_agent_or_has_a_reason(self):
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for name, body in split(path)[1].items():
                where, runner = f"{path.name}:{name}", re.search(r"^    runs-on: (\S+)$", body, re.M)
                if runner is None:
                    self.assertIn("    uses: ./.github/workflows/", body, where)
                    continue
                full = AGENT in body or where in self.FULL_RUNNER
                self.assertEqual(runner.group(1), "ubuntu-latest" if full else "ubuntu-slim", where)

    def test_the_dependency_scanner_is_checked_before_it_runs_and_never_built(self):
        scan = split(WORKFLOWS / "opensdlc-security.yml")[1]["dependency-scan"]
        self.assertNotIn("go install", scan)
        self.assertRegex(scan, r"SHA256: [0-9a-f]{64}\n")
        self.assertLess(scan.index("sha256sum --check --strict"), scan.index("scan source"))


class PinnedPlugin(unittest.TestCase):
    UNPLUGGED = {"opensdlc-ci-triage.yml:agent"}

    def test_every_agent_that_uses_the_plugin_loads_the_pinned_checkout(self):
        for where, _, _, body in agent_jobs():
            self.assertNotIn("plugin_marketplaces", body, where)
            if where in self.UNPLUGGED:
                continue
            self.assertLess(body.index("uses: ./.github/actions/opensdlc-plugin"), body.index(AGENT), where)
            self.assertEqual(body.count("plugin: ${{ steps.plugin.outputs.dir }}"), body.count(AGENT), where)
        self.assertIn("""${{ inputs.plugin && format('--plugin-dir "{0}"', inputs.plugin) || '' }}""", AGENT_STEP)

    def test_the_eval_suite_runs_the_pinned_plugin(self):
        text = (WORKFLOWS / "opensdlc-evals.yml").read_text()
        self.assertNotIn("plugin marketplace add", text)
        self.assertIn('--plugin-dir "$PLUGIN_DIR"', text)

    def test_every_pull_request_the_pipeline_opens_records_the_plugin_that_wrote_it(self):
        for name in ("opensdlc-advance.yml", "opensdlc-intake.yml", "opensdlc-monitor.yml"):
            text = (WORKFLOWS / name).read_text()
            self.assertIn("OpenSDLC-Plugin: ${{ steps.pin.outputs.pin }}", text, name)
            self.assertIn('echo "Written with OpenSDLC \\`$PIN\\`."', text, name)

    def test_a_revision_says_what_moved_before_its_pins_are_replaced(self):
        propose = split(WORKFLOWS / "opensdlc-advance.yml")[1]["propose"]
        self.assertLess(propose.index('opensdlc moved "$CHANGE" --kind "$STAGE"'), propose.index('opensdlc pin "$CHANGE"'))
        self.assertIn('cat "$RUNNER_TEMP/moved.md"', propose)
        self.assertIn("fetch-depth: 0", propose, "naming the commit that moved a file needs its history")


class TrustedJudgement(unittest.TestCase):
    def test_the_cli_never_imports_from_the_working_directory(self):
        files = list(WORKFLOWS.glob("*.yml")) + list(ACTIONS.glob("*/action.yml"))
        calls = [(path.name, m["flags"].split()) for path in files for m in INVOCATION.finditer(path.read_text())]
        self.assertGreaterEqual(len(calls), 10)
        for name, flags in calls:
            self.assertIn("-P", flags, name)

    def test_scoped_write_permissions_use_edit_rules(self):
        files = list(WORKFLOWS.glob("*.yml")) + [TEMPLATE / ".opensdlc" / "config.json"]
        for path in files:
            self.assertNotRegex(path.read_text(), r"\bWrite\(", f"{path.name}: Write(path) grants nothing; scope writes with Edit(path)")

    def test_every_applied_patch_is_held_to_a_change(self):
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for name, body in split(path)[1].items():
                if "opensdlc-apply" in body:
                    self.assertRegex(body, r"\n\s+change: \S+", f"{path.name}:{name}")

    def test_checks_and_approvals_judge_with_the_base_branch_rules(self):
        for name in ("opensdlc-checks.yml", "opensdlc-approvals.yml"):
            text = (WORKFLOWS / name).read_text()
            self.assertIn("pull_request_target", text, name)
            for job, body in split(WORKFLOWS / name)[1].items():
                self.assertIn('git checkout "$BASE" -- .opensdlc', body, f"{name}:{job}")
                self.assertIn("persist-credentials: false", body, f"{name}:{job}")

    def test_approvals_are_reported_as_one_status_and_the_job_is_not_the_gate(self):
        head, jobs = split(WORKFLOWS / "opensdlc-approvals.yml")
        self.assertEqual(WRITE.findall(head), ["  statuses: write"])
        self.assertEqual(set(jobs), {"report"}, "a branch rule that still requires a job named approvals must fail closed, not pass")
        self.assertIn('python -P -m opensdlc approvals --pr "$PR" --base "$BASE" --publish "$HEAD"', jobs["report"])
        self.assertIn("HEAD: ${{ github.event.pull_request.head.sha }}", jobs["report"])

    def test_an_event_that_leaves_the_commit_unchanged_cancels_no_run(self):
        head, jobs = split(WORKFLOWS / "opensdlc-approvals.yml")
        self.assertIn("    if: github.event_name != 'pull_request_review' || github.event.review.state != 'commented'\n", jobs["report"])
        self.assertIn("(github.event_name == 'pull_request_review' && github.event.review.state == 'commented') && format('-comment-{0}', github.run_id) || ''", head)
        head, _ = split(WORKFLOWS / "opensdlc-checks.yml")
        self.assertIn("  cancel-in-progress: ${{ github.event.action != 'edited' }}", head)


if __name__ == "__main__":
    unittest.main()
