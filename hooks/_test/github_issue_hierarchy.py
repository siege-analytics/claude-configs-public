#!/usr/bin/env python3
"""Task-scoped REST sub-issue hierarchy lane (#1845).

Drives the real task-mutation-guard.sh and coordinator-status-guard.sh with a
fake ``gh`` on PATH. The fake only answers the read-only issue-id lookup (child
binding) and the read-only parent sub-issue list (parent binding); the hooks never execute the command they judge.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("task_fixture", ROOT / "hooks/_test/task_keyed_gates.py")
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)
sys.path.insert(0, str(ROOT / "hooks/lib"))
import task_actions  # noqa: E402

PARENT, CHILD, OTHER = 10, 20, 30
CHILD_ID = 555000
PARENT_TASK = f"example/target#{PARENT}"
CHILD_TASK = f"example/target#{CHILD}"
BASE = "gh api"
ENDPOINT = {"add": f"repos/example/target/issues/{PARENT}/sub_issues",
            "remove": f"repos/example/target/issues/{PARENT}/sub_issue",
            "reprioritize": f"repos/example/target/issues/{PARENT}/sub_issues/priority"}
FAKE_GH = """#!{python}
import json, os, sys
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(),
                          "host": os.environ.get("GH_HOST"), "repo": os.environ.get("GH_REPO")}}) + "\\n")
answers = json.load(open(os.environ["FAKE_GH_MAP"]))
want = ["api", "--method", "GET"]
if sys.argv[1:4] != want or sys.argv[5:] not in ([], ["--jq", ".id"]) or sys.argv[4] not in answers:
    sys.exit(99)
answer = answers[sys.argv[4]]
if answer == "FAIL":
    sys.exit(1)
sys.stdout.write(answer)
"""


LIST = f"repos/example/target/issues/{PARENT}/sub_issues?per_page=100&page="


def entry(sub_id=CHILD_ID, repo="example/target", **kw):
    row = {"id": sub_id, "number": 77, "repository_url": f"https://api.github.com/repos/{repo}"}
    row.update(kw)
    return row


def rm(child=CHILD_ID, issue=PARENT):
    return f"{BASE} -X DELETE repos/example/target/issues/{issue}/sub_issue -F sub_issue_id={child}"


def pri(child=CHILD_ID, issue=PARENT):
    return (f"{BASE} -X PATCH repos/example/target/issues/{issue}/sub_issues/priority "
            f"-F sub_issue_id={child} -F after_id=777")


def add(issue=PARENT, child=CHILD_ID, extra=""):
    return f"{BASE} -X POST repos/example/target/issues/{issue}/sub_issues -F sub_issue_id={child}{extra}"


class HierarchyLane(unittest.TestCase):
    def setUp(self):
        self.f = f.Gates()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.scratch = tempfile.TemporaryDirectory(prefix="1845-hierarchy-")
        self.addCleanup(self.scratch.cleanup)
        scratch = Path(self.scratch.name)
        (scratch / "bin").mkdir()
        fake = scratch / "bin" / "gh"
        fake.write_text(FAKE_GH.format(python=sys.executable))
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        self.log = scratch / "gh.log"
        self.answers = scratch / "answers.json"
        self.answer({f"repos/example/target/issues/{CHILD}": str(CHILD_ID),
                     f"repos/example/target/issues/{PARENT}": "1000"})
        self.listing([entry()])
        self.env = {key: value for key, value in self.f.env.items() if key != "CCP_TASK_ID"}
        self.env.update(PATH=str(scratch / "bin") + os.pathsep + os.environ["PATH"],
                        FAKE_GH_LOG=str(self.log), FAKE_GH_MAP=str(self.answers))
        self.parent = self.f.task(PARENT_TASK, self.f.repo, artifacts=False)
        self.child = self.f.task(CHILD_TASK, self.f.repo, artifacts=False)
        self.f.env.pop("CCP_TASK_ID", None)

    def answer(self, mapping):
        self.answers.write_text(json.dumps(mapping))

    def listing(self, *pages):
        """Install parent sub-issue list pages (JSON-encoded unless already text)."""
        mapping = json.loads(self.answers.read_text())
        for number, page in enumerate(pages, 1):
            mapping[LIST + str(number)] = page if isinstance(page, str) else json.dumps(page)
        self.answers.write_text(json.dumps(mapping))

    def lookups(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def bound(self, task, command):
        return f"CCP_TASK_ID='{task}' {command}"

    def guard(self, command, code, env=None, expect=None):
        result = self.f.hook(command, env=dict(self.env if env is None else env))
        self.assertEqual(result.returncode, code, command + "\n" + result.stdout + result.stderr)
        if expect:
            self.assertIn(expect, result.stderr, command)
        return result

    def status_guard(self, command, code, expect=None):
        payload = json.dumps({"tool_input": {"command": command}, "cwd": str(self.f.repo),
                              "session_id": f.SDK_UUID, "transcript_path": f.TRANSCRIPT,
                              "hook_event_name": "PreToolUse", "tool_name": "Bash"})
        result = subprocess.run(["bash", str(ROOT / "hooks/bash/coordinator-status-guard.sh")], input=payload,
                                env=self.env, text=True, capture_output=True, timeout=120)
        self.assertEqual(result.returncode, code, command + "\n" + result.stdout + result.stderr)
        if expect:
            self.assertIn(expect, result.stderr, command)
        return result

    def both(self, task, command, code):
        """The same command must get the same verdict from both guards."""
        self.guard(self.bound(task, command), code)
        self.status_guard(self.bound(task, command), code)

    # ---- allowed shapes -------------------------------------------------

    def test_parent_bound_remove_and_reprioritize_are_proven_by_the_parent_list(self):
        for command in (
                rm(),
                pri(),
                f"{BASE} --method DELETE {ENDPOINT['remove']} --field sub_issue_id={CHILD_ID}",
                f"{BASE} --method=DELETE {ENDPOINT['remove']} --field=sub_issue_id={CHILD_ID}",
                f"{BASE} {ENDPOINT['remove']} -X DELETE -F sub_issue_id={CHILD_ID}",
                f"{BASE} -X PATCH {ENDPOINT['reprioritize']} -F sub_issue_id={CHILD_ID} -F before_id=777",
        ):
            with self.subTest(command=command):
                self.log.unlink(missing_ok=True)
                self.both(PARENT_TASK, command, 0)
                calls = self.lookups()
                self.assertEqual([c["argv"] for c in calls[:1]],
                                 [["api", "--method", "GET", LIST + "1"]], calls)
                self.assertEqual(calls[0]["cwd"], "/")
                self.assertEqual(calls[0]["host"], "github.com")
                self.assertIsNone(calls[0]["repo"])

    def test_parent_list_proof_is_case_insensitive_on_the_repository_and_paginates(self):
        self.listing([entry(5, "Example/Target")] + [entry(i) for i in range(100, 199)],
                     [entry(CHILD_ID, "EXAMPLE/target")])
        self.log.unlink(missing_ok=True)
        self.guard(self.bound(PARENT_TASK, rm()), 0)
        self.assertEqual([c["argv"][3] for c in self.lookups()], [LIST + "1", LIST + "2"])

    def test_parent_bound_add_and_replace_parent_are_refused(self):
        # Parent-only authority cannot prove which repository an opaque child id belongs to.
        for command in (add(), add(extra=" -F replace_parent=false"), add(extra=" -F replace_parent=true"),
                        f"{BASE} --method POST {ENDPOINT['add']} --field sub_issue_id={CHILD_ID}",
                        add(child=987654321)):
            with self.subTest(command=command):
                self.guard(self.bound(PARENT_TASK, command), 2, expect="child issue Task with an id proof")
        self.guard(add(), 2, env={**self.env, "CCP_TASK_ID": PARENT_TASK},
                   expect="child issue Task with an id proof")
        self.assertEqual(self.lookups(), [], "a refused parent-bound add must not reach the network")

    def test_parent_list_proof_fails_closed(self):
        url = "https://api.github.com/repos/example/target"
        cases = {
            "entry absent": [entry(1)],
            "empty list": [],
            "other repository entry": [entry(repo="example/other")],
            "other owner entry": [entry(repo="other/target")],
            "repository_url missing": [{"id": CHILD_ID, "number": 77}],
            "repository_url null": [entry(repository_url=None)],
            "only nested repository": [{"id": CHILD_ID, "number": 77, "repository": {"full_name": "example/target"}}],
            "id missing": [{"number": 77, "repository_url": url}],
            "id as string": [entry(str(CHILD_ID))],
            "id as boolean": [entry(True)],
            "another entry lacks repository_url": [entry(), {"id": 9, "number": 3}],
            "another entry not an object": [entry(), 5],
            "non-list body": {"id": CHILD_ID, "repository_url": url},
            "invalid json": "not json",
            "empty body": "",
            "list error": "FAIL",
            "oversized page": [entry(1000 + i) for i in range(101)] + [entry()],
            "repository substring": [entry(repo="example/target-two")],
            "same id in two repositories": [entry(), entry(repo="example/other")],
            "other repository entry listed first": [entry(repo="example/other"), entry()],
            "malformed entry listed before the match": [5, entry()],
            "entry lacking repository_url listed before the match": [{"id": 9, "number": 3}, entry()],
            "full page without the id and no next page": [entry(1000 + i) for i in range(100)],
        }
        for label, body in cases.items():
            for command in (rm(), pri()):
                with self.subTest(label=label, command=command):
                    self.listing(body)
                    self.guard(self.bound(PARENT_TASK, command), 2, expect="could not prove")
        self.listing([entry()])
        self.guard(self.bound(PARENT_TASK, rm()), 0)

    def test_parent_list_truncated_at_the_page_bound_fails_closed(self):
        def full(base):
            return [entry(base + i) for i in range(100)]
        pages = [full(1000 * n) for n in range(1, 11)] + [[entry()]]
        self.listing(*pages)
        self.log.unlink(missing_ok=True)
        self.guard(self.bound(PARENT_TASK, rm()), 2, expect="could not prove")
        self.assertEqual([c["argv"][3] for c in self.lookups()], [LIST + str(n) for n in range(1, 11)],
                         "the list read is bounded to ten pages")
        # Control: the same id inside the bound is proven.
        pages[9] = pages[9][:99] + [entry()]
        self.listing(*pages)
        self.guard(self.bound(PARENT_TASK, rm()), 0)

    def test_parent_list_pagination_edges(self):
        full = [entry(1000 + i) for i in range(100)]
        # A malformed entry on page 1 refuses even though the match sits on page 2.
        self.listing(full[:99] + [{"id": 9, "number": 3}], [entry()])
        self.guard(self.bound(PARENT_TASK, rm()), 2, expect="could not prove")
        # A full page then a short page without the id refuses (short-page branch).
        self.listing(full, [entry(1)])
        self.guard(self.bound(PARENT_TASK, rm()), 2, expect="could not prove")
        # A full page then an empty page refuses.
        self.listing(full, [])
        self.guard(self.bound(PARENT_TASK, rm()), 2, expect="could not prove")
        # A match on the second page, after a full first page, is proven.
        self.listing(full, [entry()])
        self.guard(self.bound(PARENT_TASK, rm()), 0)

    def test_parent_list_is_not_read_for_authority_failures(self):
        data = json.loads((self.parent / "think-gate.json").read_text())
        f.write(self.parent / "think-gate.json", {**data, "status": "designing"})
        self.guard(self.bound(PARENT_TASK, rm()), 2)
        f.write(self.parent / "think-gate.json", data)
        self.guard(self.bound(PARENT_TASK, rm().replace("example/target", "other/target")), 2,
                   expect="repository must match")
        self.assertEqual(self.lookups(), [])
        self.guard(self.bound(PARENT_TASK, rm()), 0)
        self.assertEqual(len(self.lookups()), 1)

    def test_environment_binding_alone_also_selects_the_task(self):
        env = {**self.env, "CCP_TASK_ID": CHILD_TASK}
        self.guard(add(), 0, env=env)
        env = {**self.env, "CCP_TASK_ID": PARENT_TASK}
        self.guard(rm(), 0, env=env)
        self.guard(add(), 2, env=env)

    def test_child_bound_task_is_proven_by_one_read_only_id_lookup(self):
        commands = (
            add(extra=" -F replace_parent=true"),
            add(),
            f"{BASE} -X DELETE {ENDPOINT['remove']} -F sub_issue_id={CHILD_ID}",
            f"{BASE} -X PATCH {ENDPOINT['reprioritize']} -F sub_issue_id={CHILD_ID} -F after_id=1",
            add(issue=OTHER, extra=" -F replace_parent=true"),
        )
        for command in commands:
            with self.subTest(command=command):
                self.log.unlink(missing_ok=True)
                self.guard(self.bound(CHILD_TASK, command), 0)
                calls = self.lookups()
                self.assertEqual(len(calls), 1, calls)
                self.assertEqual(calls[0]["argv"], ["api", "--method", "GET",
                                                    f"repos/example/target/issues/{CHILD}", "--jq", ".id"])
                self.assertEqual(calls[0]["cwd"], "/")
                self.assertEqual(calls[0]["host"], "github.com")
                self.assertIsNone(calls[0]["repo"])
        self.status_guard(self.bound(CHILD_TASK, add(extra=" -F replace_parent=true")), 0)

    # ---- authority refusals ----------------------------------------------

    def test_unbound_selection_and_wrong_task_state_are_refused(self):
        self.guard(add(), 2, expect="select the exact parent or child issue Task")
        data = json.loads((self.parent / "think-gate.json").read_text())
        for status in ("designing", "reviewing", "parked", "disposed"):
            with self.subTest(status=status):
                f.write(self.parent / "think-gate.json", {**data, "status": status})
                self.guard(self.bound(PARENT_TASK, add()), 2)
        for role in ("read-only", "review-only", "reviewer", "observer", "comment-only"):
            with self.subTest(role=role):
                f.write(self.parent / "think-gate.json", {**data, "role": role})
                self.guard(self.bound(PARENT_TASK, add()), 2, expect="role does not authorize")
        f.write(self.parent / "think-gate.json", data)
        self.guard(self.bound(PARENT_TASK, rm()), 0)

    def test_unknown_foreign_session_and_nonissue_tasks_are_refused(self):
        self.guard(self.bound("missing-task", add()), 2)
        self.answer({f"repos/example/target/issues/{CHILD}": str(CHILD_ID),
                     "repos/example/target/issues/99": str(CHILD_ID)})
        self.f.task("example/target#99", self.f.repo, sid="two", artifacts=False)
        self.guard(self.bound("example/target#99", add()), 2)
        self.f.task("operational-report", self.f.repo, artifacts=False, slug="operational-report")
        self.guard(self.bound("operational-report", add()), 2, expect="full owner/repo#number issue ticket")
        # Control: the identical Task in the current session is the only difference.
        self.f.task("example/target#99", self.f.repo, sid="one", artifacts=False)
        self.guard(self.bound("example/target#99", add()), 0)

    def test_repository_and_ticket_must_match_exactly(self):
        self.guard(self.bound(PARENT_TASK, f"{BASE} -X POST repos/other/target/issues/{PARENT}/sub_issues -F sub_issue_id={CHILD_ID}"),
                   2, expect="repository must match")
        self.guard(self.bound(PARENT_TASK, f"{BASE} -X POST repos/example/other/issues/{PARENT}/sub_issues -F sub_issue_id={CHILD_ID}"),
                   2, expect="repository must match")
        # Task ticket is neither the endpoint parent nor the id's owner.
        self.guard(self.bound(PARENT_TASK, add(issue=OTHER)), 2, expect="does not identify the bound Task ticket")

    def test_replace_parent_true_needs_the_child_binding(self):
        self.guard(self.bound(PARENT_TASK, add(extra=" -F replace_parent=true")), 2, expect="reparenting")
        self.assertEqual(self.lookups(), [])
        self.guard(self.bound(CHILD_TASK, add(extra=" -F replace_parent=true")), 0)

    def test_child_id_proof_fails_closed(self):
        key = f"repos/example/target/issues/{CHILD}"
        for label, answer, text in (("mismatch", "555001", "does not identify"),
                                    ("failure", "FAIL", "could not prove"),
                                    ("junk", "not-a-number", "could not prove"),
                                    ("two lines", "555000\n555000", "could not prove"),
                                    ("zero", "0", "could not prove"),
                                    ("leading zero", "0555000", "could not prove"),
                                    ("empty", "", "could not prove"),
                                    ("unlisted", None, "could not prove")):
            with self.subTest(label=label):
                self.answer({} if answer is None else {key: answer})
                self.guard(self.bound(CHILD_TASK, add()), 2, expect=text)
        self.answer({f"repos/example/target/issues/{CHILD}": str(CHILD_ID)})
        self.guard(self.bound(CHILD_TASK, add()), 0)

    def test_missing_gh_cannot_prove_a_child(self):
        path = "/usr/bin:/bin"
        if shutil.which("gh", path=path):
            self.skipTest("a system gh is on the minimal PATH")
        self.guard(self.bound(CHILD_TASK, add()), 2, env={**self.env, "PATH": path}, expect="could not prove")

    def test_host_and_repository_overrides_are_refused(self):
        for name, value in (("GH_HOST", "ghe.example"), ("GH_REPO", "other/target")):
            with self.subTest(name=name):
                self.guard(self.bound(PARENT_TASK, add()), 2, env={**self.env, name: value}, expect="overrides are not supported")
        self.assertEqual(self.lookups(), [])

    def test_conflicting_bindings_are_refused(self):
        self.guard(self.bound(PARENT_TASK, add()), 2, env={**self.env, "CCP_TASK_ID": CHILD_TASK})

    # ---- command-shape refusals (both guards) ------------------------------

    def refused_shapes(self):
        sid = f"-F sub_issue_id={CHILD_ID}"
        add_ep, rm_ep, pri_ep = ENDPOINT["add"], ENDPOINT["remove"], ENDPOINT["reprioritize"]
        return {
            "raw field": f"{BASE} -X POST {add_ep} -f sub_issue_id={CHILD_ID}",
            "raw field long": f"{BASE} -X POST {add_ep} --raw-field sub_issue_id={CHILD_ID}",
            "file value": f"{BASE} -X POST {add_ep} -F sub_issue_id=@ids.txt",
            "input": f"{BASE} -X POST {add_ep} --input body.json",
            "header": f"{BASE} -X POST {add_ep} {sid} -H 'Accept: application/vnd.github+json'",
            "hostname": f"{BASE} -X POST {add_ep} {sid} --hostname ghe.example",
            "jq": f"{BASE} -X POST {add_ep} {sid} --jq .id",
            "paginate": f"{BASE} -X POST {add_ep} {sid} --paginate",
            "missing method": f"{BASE} {add_ep} {sid}",
            "wrong method": f"{BASE} -X PATCH {add_ep} {sid}",
            "lowercase method": f"{BASE} -X post {add_ep} {sid}",
            "attached method": f"{BASE} -XPOST {add_ep} {sid}",
            "equals short method": f"{BASE} -X=POST {add_ep} {sid}",
            "equals short field": f"{BASE} -X POST {add_ep} -F=sub_issue_id={CHILD_ID}",
            "attached field": f"{BASE} -X POST {add_ep} -Fsub_issue_id={CHILD_ID}",
            "duplicate method": f"{BASE} -X POST -X POST {add_ep} {sid}",
            "delete on add endpoint": f"{BASE} -X DELETE {add_ep} {sid}",
            "post on remove endpoint": f"{BASE} -X POST {rm_ep} {sid}",
            "post on priority endpoint": f"{BASE} -X POST {pri_ep} {sid} -F after_id=1",
            "unknown field": f"{BASE} -X POST {add_ep} {sid} -F extra=1",
            "nested field": f"{BASE} -X POST {add_ep} -F 'sub_issue_id[]={CHILD_ID}'",
            "duplicate field": f"{BASE} -X POST {add_ep} {sid} -F sub_issue_id=1",
            "missing field": f"{BASE} -X POST {add_ep} -F replace_parent=false",
            "replace on remove": f"{BASE} -X DELETE {rm_ep} {sid} -F replace_parent=true",
            "bad replace value": f"{BASE} -X POST {add_ep} {sid} -F replace_parent=yes",
            "priority neither": f"{BASE} -X PATCH {pri_ep} {sid}",
            "priority both": f"{BASE} -X PATCH {pri_ep} {sid} -F after_id=1 -F before_id=2",
            "zero id": f"{BASE} -X POST {add_ep} -F sub_issue_id=0",
            "leading zero id": f"{BASE} -X POST {add_ep} -F sub_issue_id=0123",
            "negative id": f"{BASE} -X POST {add_ep} -F sub_issue_id=-1",
            "exponent id": f"{BASE} -X POST {add_ep} -F sub_issue_id=1e3",
            "too large id": f"{BASE} -X POST {add_ep} -F sub_issue_id=9007199254740993",
            "second positional": f"{BASE} -X POST {add_ep} repos/example/target/issues/10/sub_issue {sid}",
            "leading slash": f"{BASE} -X POST /{add_ep} {sid}",
            "placeholder": f"{BASE} -X POST repos/{{owner}}/{{repo}}/issues/{PARENT}/sub_issues {sid}",
            "dot repository": f"{BASE} -X POST repos/example/../issues/{PARENT}/sub_issues {sid}",
            "zero issue": f"{BASE} -X POST repos/example/target/issues/0/sub_issues {sid}",
            "leading zero issue": f"{BASE} -X POST repos/example/target/issues/010/sub_issues {sid}",
            "query string": f"{BASE} -X POST {add_ep}?x=1 {sid}",
            "extra path": f"{BASE} -X POST {add_ep}/extra {sid}",
            "other sub-issue-like path": f"{BASE} -X POST repos/example/target/issues/{PARENT}/sub_issues_extra {sid}",
            "wrapped gh": f"env {add(extra='')}",
            "absolute gh": f"/usr/bin/{add()}",
            "gh repo flag": f"gh -R example/target api -X POST {add_ep} {sid}",
            "glob": f"{BASE} -X POST {add_ep} -F sub_issue_id=55*",
            "shell expansion": f"{BASE} -X POST {add_ep} -F sub_issue_id=$ID",
            "command substitution": f"{BASE} -X POST {add_ep} -F sub_issue_id=$(echo 1)",
            "backtick": f"{BASE} -X POST {add_ep} -F sub_issue_id=`echo 1`",
            "uppercase endpoint": f"{BASE} -X POST repos/example/target/Issues/{PARENT}/Sub_Issues {sid}",
            "graphql add": "gh api graphql -f query='mutation { addSubIssue(input: {issueId: \"I_1\", subIssueId: \"I_2\"}) { issue { id } } }'",
            "graphql remove": "gh api graphql -f query='mutation { removeSubIssue(input: {issueId: \"I_1\", subIssueId: \"I_2\"}) { issue { id } } }'",
        }

    def test_every_deviation_is_refused_by_both_guards_with_or_without_a_task(self):
        for label, command in self.refused_shapes().items():
            for task in (PARENT_TASK, CHILD_TASK):
                with self.subTest(label=label, task=task):
                    self.guard(self.bound(task, command), 2)
            with self.subTest(label=label, task="unbound"):
                self.guard(command, 2)
        self.assertEqual(self.lookups(), [], "no refused shape may reach the network lookup")

    def test_bound_task_cannot_reach_the_lane_through_other_spellings(self):
        # Outside the typed endpoint spelling these are not hierarchy edits at all;
        # a bound Task must still be refused (an unbound session keeps the
        # pre-existing "no Task, no authority claimed" behavior for them).
        for label, command in {
                "percent-encoded endpoint": f"{BASE} -X POST repos/example/target/issues/{PARENT}/sub%5Fissues -F sub_issue_id={CHILD_ID}",
                "host override prefix": f"GH_HOST=ghe.example {add()}",
                "repo override prefix": f"GH_REPO=other/target {add()}",
                "token override prefix": f"GH_TOKEN=x {add()}",
        }.items():
            for task in (PARENT_TASK, CHILD_TASK):
                with self.subTest(label=label, task=task):
                    self.guard(self.bound(task, command), 2)

    def test_child_bound_remove_and_reprioritize_keep_the_id_proof_not_the_list(self):
        self.listing("FAIL")  # a broken list must not matter to a child binding
        for command in (rm(), pri()):
            with self.subTest(command=command):
                self.log.unlink(missing_ok=True)
                self.guard(self.bound(CHILD_TASK, command), 0)
                self.assertEqual([c["argv"] for c in self.lookups()],
                                 [["api", "--method", "GET", f"repos/example/target/issues/{CHILD}", "--jq", ".id"]])
                self.answer({f"repos/example/target/issues/{CHILD}": "555001"})
                self.guard(self.bound(CHILD_TASK, command), 2, expect="does not identify")
                self.answer({f"repos/example/target/issues/{CHILD}": str(CHILD_ID)})

    def test_explicit_get_of_the_hierarchy_keeps_its_existing_classification(self):
        for command in (f"{BASE} -X GET {ENDPOINT['add']} -f per_page=100",
                        f"{BASE} --method GET {ENDPOINT['add']} -F per_page=100",
                        f"{BASE} --method=GET {ENDPOINT['add']} -f per_page=100"):
            with self.subTest(command=command):
                args = command.split()
                self.assertIsNone(task_actions.github_issue_hierarchy(args, [() for _ in args]))
                shape = task_actions.action(command, str(self.f.repo))
                self.assertFalse(shape.get("task_mutations"), shape)
                self.assertFalse(shape.get("unmodeled_github_mutations"), shape)
                self.guard(self.bound(PARENT_TASK, command), 2)

    def test_a_get_cannot_launder_a_later_write_method(self):
        # gh honors the last method flag, so any GET beside another method is a write.
        sid = f"-F sub_issue_id={CHILD_ID}"
        for label, command in {
                "get then post": f"{BASE} -X GET -X POST {ENDPOINT['add']} {sid}",
                "post then get": f"{BASE} -X POST -X GET {ENDPOINT['add']} {sid}",
                "long get then delete": f"{BASE} --method GET --method=DELETE {ENDPOINT['remove']} {sid}",
                "attached get then post": f"{BASE} -XGET -X POST {ENDPOINT['add']} {sid}",
                "double get": f"{BASE} -X GET -X GET {ENDPOINT['add']} {sid}",
                "clustered post": f"{BASE} -X GET -iXPOST {ENDPOINT['add']} {sid}",
                "clustered post separate": f"{BASE} -X GET -iX POST {ENDPOINT['add']} {sid}",
                "clustered delete": f"{BASE} --method=GET -ipX DELETE {ENDPOINT['remove']} {sid}",
                "clustered get alone": f"{BASE} -iXGET {ENDPOINT['add']} {sid}",
                "equals get": f"{BASE} -X=GET {ENDPOINT['add']} {sid}",
        }.items():
            with self.subTest(label=label):
                args = command.split()
                with self.assertRaises(task_actions.UnknownShape):
                    task_actions.github_issue_hierarchy(args, [() for _ in args])
                shape = task_actions.action(command, str(self.f.repo))
                self.assertTrue(shape.get("unmodeled_github_mutations"), shape)
                self.guard(command, 2)
                self.guard(self.bound(PARENT_TASK, command), 2)
                self.guard(self.bound(CHILD_TASK, command), 2)

    def test_status_guard_blocks_refused_sub_issue_shapes_with_the_parser_reason(self):
        parsed = {label: command for label, command in self.refused_shapes().items()
                  if not any(mark in command for mark in ("$", "`", "*", "graphql", "gh -R", "env ", "/usr/bin"))}
        for label, command in parsed.items():
            with self.subTest(label=label):
                self.status_guard(command, 2)
        self.status_guard(f"{BASE} -X POST {ENDPOINT['add']} -f sub_issue_id={CHILD_ID}", 2,
                          expect="unsupported GitHub sub-issue hierarchy edit")

    def test_compound_commands_cannot_borrow_the_lane(self):
        base = add()
        for label, command in {
                "local write first": f"touch marker && {base}",
                "local write after": f"{base} && touch marker",
                "redirect": f"{base} > out.json",
                "pipe to shell": f"{base} | sh",
                "issue close": f"{base} && gh issue close {PARENT} --repo example/target",
                "second hierarchy edit": f"{base} && {add(extra=' -F replace_parent=false')}",
                "other api write": f"{base} ; gh api -X POST repos/example/target/issues/{PARENT}/labels -f labels[]=x",
                "subshell": f"({base})",
        }.items():
            for task in (PARENT_TASK, CHILD_TASK):
                with self.subTest(label=label, task=task):
                    self.guard(self.bound(task, command), 2)
        # The status guard's early exit applies to the single typed command only.
        self.status_guard(self.bound(PARENT_TASK, f"{base} && touch marker"), 2)

    # ---- unchanged neighbours ---------------------------------------------

    def test_other_gh_api_mutations_keep_their_classification(self):
        for args in (["gh", "api", "repos/o/r/issues/1/labels", "-X", "POST", "-f", "labels[]=x"],
                     ["gh", "api", "repos/o/r/issues/1", "-X", "PATCH", "-f", "state=closed"],
                     ["gh", "api", "repos/o/r/issues/1/comments", "-X", "POST", "-f", "body=issues/1/sub_issues"],
                     ["gh", "api", "graphql", "-f", "query=mutation{addSubIssue}"],
                     ["gh", "issue", "close", "1"], ["git", "status"], ["gh", "api", "user"]):
            with self.subTest(args=args):
                self.assertIsNone(task_actions.github_issue_hierarchy(args, [() for _ in args]))
        for command in (f"{BASE} -X POST repos/example/target/issues/{PARENT}/labels -f labels[]=x",
                        f"{BASE} -X PATCH repos/example/target/issues/{PARENT} -f state=closed"):
            with self.subTest(command=command):
                shape = task_actions.action(command, str(self.f.repo))
                self.assertIn("Unsupported GitHub API mutation", shape["error"])
                self.guard(self.bound(PARENT_TASK, command), 2)
        # Reading the hierarchy stays a read.
        for command in (f"{BASE} {ENDPOINT['add']}", f"{BASE} -X GET {ENDPOINT['add']}"):
            with self.subTest(command=command):
                self.assertTrue(task_actions.action(command, str(self.f.repo))["read_only"])
                self.guard(command, 0)
                self.status_guard(command, 0)

    def test_issue_close_and_metadata_lanes_are_unchanged(self):
        self.guard(self.bound(PARENT_TASK, f"gh issue close {PARENT} --repo example/target"), 0)
        self.guard(self.bound(PARENT_TASK, f"gh issue close {OTHER} --repo example/target"), 2,
                   expect="GitHub issue Task scope")
        self.guard(self.bound(PARENT_TASK, f"{BASE} -X PATCH repos/example/target/issues/{PARENT} -f body=text"), 0)
        shape = task_actions.action(add(), str(self.f.repo))
        self.assertEqual([m["resource"] for m in shape["task_mutations"]], ["issue-hierarchy"])
        self.assertEqual(shape["task_mutations"][0],
                         {"resource": "issue-hierarchy", "operation": "add", "method": "POST",
                          "repository": "example/target", "issue": PARENT, "replace_parent": False,
                          "sub_issue_id": CHILD_ID})

    def test_issue_close_selector_never_accepts_a_hierarchy_entry(self):
        shape = {"binding": PARENT_TASK, "task_mutations": [
            {"resource": "issue-hierarchy", "operation": "add", "issue": PARENT,
             "repository": "example/target", "sub_issue_id": CHILD_ID}]}
        with patch.object(f.r, "session_id_from_env", return_value="one"):
            verdict = f.r.select_issue_task_mutation(str(self.f.ws), shape)
        self.assertIsNone(verdict["gate"])
        self.assertIn("one literal issue state change", verdict["error"])

    def test_destructive_guard_does_not_block_the_modeled_delete(self):
        payload = json.dumps({"tool_input": {"command": f"{BASE} -X DELETE {ENDPOINT['remove']} -F sub_issue_id={CHILD_ID}"},
                              "tool_name": "Bash", "cwd": str(self.f.repo)})
        result = subprocess.run(["bash", str(ROOT / "hooks/bash/destructive-guard.sh")], input=payload,
                                env=self.env, text=True, capture_output=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_status_guard_still_reads_body_files_of_other_commands(self):
        # The early exit must not disturb the -F body-file alias of other commands.
        missing = str(self.f.ws / "absent.txt")
        for command in (f"gh issue comment 165 --repo example/target -F {missing}",
                        f"gh issue edit 165 --body-file {missing}",
                        f"{BASE} -X PATCH repos/example/target/issues/165/comments -F body=@{missing}",
                        "gh issue close 165 --reason completed"):
            with self.subTest(command=command):
                self.status_guard(command, 2)


if __name__ == "__main__":
    unittest.main()
