"""Exercise real Git topology and ordinary PR creation against a disposable remote."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("main_back_sync", ROOT / "scripts/ci/back-sync-main.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class BackSync(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.remote = self.root / "remote.git"
        self.repo = self.root / "source"
        self.repo.mkdir()
        self.git(self.root, "init", "-q", "--bare", str(self.remote))
        self.git(self.repo, "init", "-q", "-b", "main")
        self.git(self.repo, "config", "user.name", "Fixture")
        self.git(self.repo, "config", "user.email", "fixture@example.invalid")
        self.git(self.repo, "remote", "add", "origin", str(self.remote))
        self.commit("base")
        self.git(self.repo, "switch", "-c", "develop")
        self.commit("promoted")
        self.git(self.repo, "switch", "main")
        self.git(self.repo, "merge", "--no-ff", "-m", "promotion", "develop")
        self.main = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "switch", "develop")
        self.commit("new feature")
        self.develop = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "push", "origin", "main", "develop")
        self.prs = []
        self.calls = []
        identity = patch.object(sync, "verify_origin", side_effect=self.verify_fixture_origin)
        identity.start()
        self.addCleanup(identity.stop)
        github = patch.object(sync, "github", side_effect=self.fake_github)
        github.start()
        self.addCleanup(github.stop)

    def git(self, repo, *args):
        return subprocess.check_output(["git", "-C", str(repo), *args],
                                       text=True, stderr=subprocess.PIPE).strip()

    def commit(self, data):
        (self.repo / "data").write_text(data)
        self.git(self.repo, "add", "data")
        self.git(self.repo, "commit", "-qm", data)

    def verify_fixture_origin(self, repo):
        self.assertEqual(self.git(repo, "remote", "get-url", "origin"), str(self.remote))

    def fake_github(self, *args):
        self.calls.append(args)
        if args[0] == "api":
            if "--method" in args:
                ref = "refs/" + args[-1].split("/git/ref/", 1)[1]
                return json.dumps({"ref": ref, "object": {"type": "commit",
                                   "sha": self.git(self.remote, "rev-parse", ref)}})
            return "\n".join(json.dumps(pr) for pr in self.prs)
        self.assertEqual(args[:2], ("pr", "create"))
        self.assertEqual(args[args.index("--base") + 1], "develop")
        branch = args[args.index("--head") + 1]
        revision = self.git(self.remote, "rev-parse", f"refs/heads/{branch}")
        pr = {"html_url": "https://example.invalid/pr/1", "number": 1,
              "head": {"repo": {"full_name": sync.REPOSITORY}, "ref": branch, "sha": revision},
              "base": {"sha": self.develop}}
        self.prs.append(pr)
        return pr["html_url"]

    def test_creates_exact_sync_and_reuses_pr_preserving_checkout(self):
        original = self.git(self.repo, "rev-parse", "HEAD")
        (self.repo / "data").write_text("dirty operator edit")
        self.assertEqual(sync.sync(self.repo), "https://example.invalid/pr/1")
        head = self.prs[0]["head"]["sha"]
        branch = self.prs[0]["head"]["ref"]
        before = list(self.calls)
        self.assertTrue(sync.matching_sync(self.remote, head, self.main, self.develop))
        self.assertIn("#1639", self.git(self.remote, "show", "-s", "--format=%B", head))
        self.assertEqual(sync.sync(self.repo), "https://example.invalid/pr/1")
        self.assertEqual(sum(call[:2] == ("pr", "create") for call in self.calls), 1)
        self.assertGreater(len(self.calls), len(before))
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), original)
        self.assertEqual(self.git(self.repo, "branch", "--show-current"), "develop")
        self.assertEqual((self.repo / "data").read_text(), "dirty operator edit")
        self.assertEqual(self.git(self.remote, "rev-parse", "main"), self.main)
        self.assertEqual(self.git(self.remote, "rev-parse", "develop"), self.develop)
        self.assertTrue(branch.startswith("sync/"))

    def test_reuses_older_exact_sync_branch(self):
        self.git(self.repo, "switch", "-c", "sync/main-ancestry-1798")
        self.git(self.repo, "merge", "--no-ff", "-m", "previous sync (#1770)", self.main)
        sync_head = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "push", "origin", "HEAD:refs/heads/sync/main-ancestry-1798")
        self.prs.append({"number": 1799, "html_url": "https://example.invalid/pr/1799",
                         "head": {"repo": {"full_name": sync.REPOSITORY},
                                  "ref": "sync/main-ancestry-1798", "sha": sync_head},
                         "base": {"sha": self.develop}})
        self.assertEqual(sync.sync(self.repo), "https://example.invalid/pr/1799")
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_push_response_loss_recovers_exact_remote_branch(self):
        original = sync.git

        def lost_push(repo, *args):
            result = original(repo, *args)
            if args[0] == "push":
                raise subprocess.CalledProcessError(1, args)
            return result

        with patch.object(sync, "git", side_effect=lost_push):
            self.assertEqual(sync.sync(self.repo), "https://example.invalid/pr/1")
        self.assertEqual(sum(call[:2] == ("pr", "create") for call in self.calls), 1)

    def test_duplicate_or_lost_pr_response_recovers_without_retrying_write(self):
        original = self.fake_github

        def lost_pr(*args):
            result = original(*args)
            if args[:2] == ("pr", "create"):
                raise subprocess.CalledProcessError(1, args)
            return result

        with patch.object(sync, "github", side_effect=lost_pr):
            self.assertEqual(sync.sync(self.repo), "https://example.invalid/pr/1")
        self.assertEqual(sum(call[:2] == ("pr", "create") for call in self.calls), 1)

    def install_hook(self, name, script):
        hooks = self.repo / "custom-hooks"
        hooks.mkdir(exist_ok=True)
        path = hooks / name
        path.write_text("#!/bin/sh\n" + script)
        path.chmod(0o755)
        self.git(self.repo, "config", "core.hooksPath", "custom-hooks")
        return path

    def test_installed_hooks_run_in_disposable_checkout(self):
        commit_record = self.root / "commit-ran"
        push_record = self.root / "push-ran"
        self.install_hook("commit-msg", f'cat "$1" > "{commit_record}"\n')
        self.install_hook("pre-push", f'cat > "{push_record}"\nexit 1\n')
        with self.assertRaises(subprocess.CalledProcessError):
            sync.sync(self.repo)
        self.assertIn("Review-Tier: A", commit_record.read_text())
        self.assertIn("refs/heads/sync/", push_record.read_text())
        self.assertEqual(self.git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads/sync"), "")
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_attribution_injected_by_hook_is_refused_before_push(self):
        self.install_hook("commit-msg", 'printf "\\nCo-Authored-By: Fixture\\n" >> "$1"\n')
        with self.assertRaisesRegex(ValueError, "prohibited attribution"):
            sync.sync(self.repo)
        self.assertEqual(self.git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads/sync"), "")
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_existing_branch_with_different_content_is_preserved(self):
        branch = f"sync/main-{self.main[:12]}-develop-{self.develop[:12]}"
        self.git(self.repo, "switch", "-c", branch)
        self.commit("unrelated changes")
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.git(self.repo, "push", "origin", branch)
        with self.assertRaisesRegex(ValueError, "different content; preserve it"):
            sync.sync(self.repo)
        self.assertEqual(self.git(self.remote, "rev-parse", branch), head)
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_nonpromotion_content_is_refused(self):
        self.git(self.repo, "switch", "main")
        self.commit("unreviewed main changes")
        self.git(self.repo, "push", "origin", "main")
        with self.assertRaisesRegex(ValueError, "does not cover"):
            sync.sync(self.repo)
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_moving_tips_refuse_before_push(self):
        actual = sync.tips
        with patch.object(sync, "tips", side_effect=[actual(self.repo), ("a" * 40, self.develop)]):
            with self.assertRaisesRegex(ValueError, "moved"):
                sync.sync(self.repo)
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))
        self.assertEqual(self.git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads/sync"), "")

    def test_synchronized_develop_is_noop(self):
        self.git(self.repo, "merge", "--no-ff", "-m", "back-sync", self.main)
        self.git(self.repo, "push", "origin", "develop")
        self.assertIn("Already synchronized", sync.sync(self.repo))
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_verify_only_does_not_push_or_create(self):
        self.assertIn("Verified source-identical back-sync", sync.sync(self.repo, verify_only=True))
        self.assertEqual(self.git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads/sync"), "")
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_authenticated_ref_disagreement_refused_before_mutation(self):
        original = self.fake_github

        def divergent_host(*args):
            if args[-1].endswith("/git/ref/heads/main"):
                return json.dumps({"ref": "refs/heads/main", "object": {"type": "commit", "sha": "a" * 40}})
            return original(*args)

        with patch.object(sync, "github", side_effect=divergent_host):
            with self.assertRaisesRegex(ValueError, "authenticated GitHub tips disagree"):
                sync.sync(self.repo)
        self.assertEqual(self.git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads/sync"), "")
        self.assertFalse(any(call[:2] == ("pr", "create") for call in self.calls))

    def test_unrelated_origin_refused_by_real_identity_check(self):
        with patch.object(sync, "verify_origin", wraps=original_verify):
            with self.assertRaisesRegex(ValueError, "canonical Siege"):
                sync.sync(self.repo)


original_verify = sync.verify_origin
if __name__ == "__main__":
    unittest.main()
