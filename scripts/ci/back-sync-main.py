#!/usr/bin/env python3
"""Open or recover the exact, source-identical Main-to-develop sync PR."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from canonical_main import ancestor, covers_main

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = "siege-analytics/claude-configs-public"
ORIGIN = f"https://github.com/{REPOSITORY}.git"
SHA = re.compile(r"[0-9a-f]{40}")
TICKET = re.compile(r"(?<![A-Za-z0-9])#[0-9]+(?![A-Za-z0-9])")
MESSAGE = "Synchronize canonical main ancestry without source changes (#1639)"
REVIEW = "Review-Tier: A\nSelf-Review: Checked the automatic merge tree against exact develop; no source changes."
ATTRIBUTION = re.compile(r"co-authored-by\s*:|generated with claude|made with cursor|built with (?:codex|claude)|claude code|noreply@anthropic\.com|🤖|\[bot\]", re.IGNORECASE)


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True, timeout=120).strip()


def github(*args):
    return subprocess.check_output(["gh", *args], text=True, timeout=60).strip()


def verify_origin(repo):
    # Check the effective fetch and push URLs as well as the repository root.
    # Both HTTPS and ordinary GitHub SSH spellings are accepted.
    allowed = {ORIGIN, ORIGIN.removesuffix(".git"),
               f"git@github.com:{REPOSITORY}.git", f"git@github.com:{REPOSITORY}",
               f"ssh://git@github.com/{REPOSITORY}.git", f"ssh://git@github.com/{REPOSITORY}"}
    if Path(git(repo, "rev-parse", "--show-toplevel")).resolve() != repo:
        raise ValueError("select the exact canonical repository root")
    for args in (("remote", "get-url", "--all", "origin"),
                 ("remote", "get-url", "--push", "--all", "origin")):
        if git(repo, *args) not in allowed:
            raise ValueError("origin fetch/push identity must be the canonical Siege repository")


def tips(repo):
    expected = {"refs/heads/main", "refs/heads/develop"}
    values = {}
    for line in git(repo, "ls-remote", "--exit-code", "origin", *sorted(expected)).splitlines():
        revision, ref = line.split()
        if ref not in expected or ref in values or not SHA.fullmatch(revision):
            raise ValueError("invalid canonical branch response")
        values[ref] = revision
    if set(values) != expected:
        raise ValueError("canonical main and develop must both exist")
    # The GitHub host is an independent authority for both exact tips.
    for ref, revision in values.items():
        response = json.loads(github("api", "--hostname", "github.com", "--method", "GET",
                                     "-H", "Cache-Control: no-cache",
                                     f"repos/{REPOSITORY}/git/ref/{ref.removeprefix('refs/')}"))
        if (response.get("ref") != ref or response.get("object", {}).get("type") != "commit"
                or response["object"].get("sha") != revision):
            raise ValueError("Git transport and authenticated GitHub tips disagree")
    return values["refs/heads/main"], values["refs/heads/develop"]


def assert_tips(repo, main, develop):
    if tips(repo) != (main, develop):
        raise ValueError("main or develop moved; retry against the current exact tips")


def matching_sync(repo, head, main, develop):
    if not SHA.fullmatch(head) or git(repo, "show", "-s", "--format=%P", head).split() != [develop, main]:
        return False
    if git(repo, "rev-parse", head + "^{tree}") != git(repo, "rev-parse", develop + "^{tree}"):
        return False
    message = git(repo, "show", "-s", "--format=%B", head)
    if not TICKET.search(message):
        raise ValueError("existing exact sync lacks a ticket reference; repair it without creating a duplicate")
    if ATTRIBUTION.search(message):
        raise ValueError("exact sync message contains prohibited attribution; repair its message before publication")
    return True


def existing_pr(repo, main, develop):
    # The API returns all open develop PRs, including older sync naming
    # conventions. Query same-repository heads only and inspect actual Git.
    rows = github("api", "--paginate", "--hostname", "github.com",
                  f"repos/{REPOSITORY}/pulls?state=open&base=develop&per_page=100",
                  "--jq", ".[]|{number,html_url,head,base}")
    for line in rows.splitlines():
        pr = json.loads(line)
        if (pr["head"]["repo"] or {}).get("full_name") != REPOSITORY or pr["base"]["sha"] != develop:
            continue
        branch, revision = pr["head"]["ref"], pr["head"]["sha"]
        if not branch.startswith("sync/") or not SHA.fullmatch(revision):
            continue
        git(repo, "check-ref-format", f"refs/heads/{branch}")
        git(repo, "fetch", "--no-tags", "origin", f"refs/heads/{branch}")
        if git(repo, "rev-parse", "FETCH_HEAD") == revision and matching_sync(repo, revision, main, develop):
            return pr["html_url"]
    return None


def existing_branch(repo, ref, main, develop):
    advertised = git(repo, "ls-remote", "origin", ref)
    if not advertised:
        return None
    head, actual_ref = advertised.split()
    if actual_ref != ref or not SHA.fullmatch(head):
        raise ValueError("unexpected existing sync branch")
    git(repo, "fetch", "--no-tags", "origin", ref)
    if git(repo, "rev-parse", "FETCH_HEAD") != head or not matching_sync(repo, head, main, develop):
        raise ValueError("sync branch exists with different content; preserve it")
    return head


def sync(repo, verify_only=False):
    verify_origin(repo)
    # All fetches, merge commits and branches belong to a disposable checkout.
    # Existing untracked/modified files, branches and index remain untouched.
    with tempfile.TemporaryDirectory(prefix="siege-main-back-sync-") as directory:
        scratch = Path(directory).resolve() / "checkout"
        git(repo, "clone", "--quiet", "--shared", "--no-checkout", str(repo), str(scratch))
        git(scratch, "remote", "set-url", "origin", git(repo, "remote", "get-url", "origin"))
        git(scratch, "remote", "set-url", "--push", "origin", git(repo, "remote", "get-url", "--push", "origin"))
        verify_origin(scratch)
        main, develop = tips(scratch)
        git(scratch, "fetch", "--no-tags", "origin", "refs/heads/main", "refs/heads/develop")
        assert_tips(scratch, main, develop)
        if ancestor(scratch, main, develop):
            return "Already synchronized: develop contains exact main."
        if not covers_main(scratch, main, develop):
            raise ValueError("develop does not cover main's promoted content; reconcile source changes normally")
        if git(scratch, "merge-tree", "--write-tree", develop, main).splitlines()[0] != git(scratch, "rev-parse", develop + "^{tree}"):
            raise ValueError("back-sync would change develop's tree; resolve through normal reviewed work")
        existing = existing_pr(scratch, main, develop)
        assert_tips(scratch, main, develop)
        if existing:
            return existing
        branch = f"sync/main-{main[:12]}-develop-{develop[:12]}"
        ref = f"refs/heads/{branch}"
        head = existing_branch(scratch, ref, main, develop)
        if verify_only:
            assert_tips(scratch, main, develop)
            return f"Verified source-identical back-sync: main {main}, develop {develop}, branch {branch}."
        if not head:
            # Clone isolation must not silently omit the source repository's
            # installed hooks. Preserve its resolved hook directory, including
            # relative core.hooksPath and default shared worktree hooks.
            hooks = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
            git(scratch, "config", "core.hooksPath", hooks)
            # The installed pre-push hook checks all advertised destination
            # heads. Fetch those objects in the disposable clone as needed.
            if os.access(Path(hooks) / "pre-push", os.X_OK):
                git(scratch, "fetch", "--no-tags", "origin", "+refs/heads/*:refs/remotes/origin/*")
            git(scratch, "switch", "-c", branch, develop)
            # Honor the operator's configured identity without modifying it.
            name = git(repo, "config", "user.name")
            email = git(repo, "config", "user.email")
            git(scratch, "-c", f"user.name={name}", "-c", f"user.email={email}",
                "merge", "--no-ff", "-m", MESSAGE, "-m", REVIEW, main)
            head = git(scratch, "rev-parse", "HEAD")
            if not matching_sync(scratch, head, main, develop):
                raise ValueError("merge is not the exact source-identical synchronization")
            if git(scratch, "show", "-s", "--format=%B", head) != f"{MESSAGE}\n\n{REVIEW}":
                raise ValueError("a hook altered the prepared synchronization message; inspect before publication")
            verify_origin(scratch)
            assert_tips(scratch, main, develop)
            # An empty expected remote ref permits creation only. Never
            # replace another writer's branch or push main/develop directly.
            try:
                git(scratch, "push", f"--force-with-lease={ref}:", "origin", f"{head}:{ref}")
            except subprocess.SubprocessError:
                # A concurrent invocation or a lost push response can leave
                # the exact branch installed. Reuse only after full proof.
                assert_tips(scratch, main, develop)
                recovered = existing_branch(scratch, ref, main, develop)
                if not recovered:
                    raise
                head = recovered
        assert_tips(scratch, main, develop)
        existing = existing_pr(scratch, main, develop)
        if existing:
            return existing
        if git(scratch, "ls-remote", "origin", ref) != f"{head}\t{ref}":
            raise ValueError("sync branch changed before PR creation")
        verify_origin(scratch)
        try:
            url = github("pr", "create", "-R", f"github.com/{REPOSITORY}", "--base", "develop", "--head", branch,
                         "--title", MESSAGE,
                         "--body", f"Refs #1639. Exact main {main} into develop {develop}. "
                                   f"Merge {head} has identical tree to develop. "
                                   "Normal protected checks and independent review apply.")
        except subprocess.SubprocessError:
            # GitHub rejects duplicate same-head PRs. Recover a concurrent
            # creation or lost response without retrying the write operation.
            assert_tips(scratch, main, develop)
            url = existing_pr(scratch, main, develop)
            if not url:
                raise
        assert_tips(scratch, main, develop)
        return url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="verify exact tips and reuse eligibility without publishing")
    args = parser.parse_args()
    # Keep explicit repository roots and object IDs authoritative. Normal
    # operator identity and credential helper configuration still apply.
    for key in tuple(os.environ):
        if key in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                   "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
                   "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT") or key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            os.environ.pop(key, None)
    os.environ["GIT_NO_REPLACE_OBJECTS"] = "1"
    try:
        print(sync(ROOT, args.verify))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"Back-sync failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
