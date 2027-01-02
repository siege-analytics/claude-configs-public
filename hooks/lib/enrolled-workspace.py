#!/usr/bin/env python3
"""Print the session workspace that the installed guard uses for a worktree (#1382).

The path comes only from the account's home directory and the repository's own
Git directory, after the installed enrollment record accepts the worktree. No
argument or environment value can name it. Nothing is printed for a repository
that is not enrolled or for a Craft session, which has its own workspace.
"""
import importlib.util
import os
from pathlib import Path
import pwd
import stat
import sys

sys.dont_write_bytecode, sys.pycache_prefix = True, os.devnull  # Installed package bytes are checked (#1943).


def enrolled_workspace(repo):
    source = Path(__file__).resolve().parents[2] / 'bin/project-settings-bootstrap.py'
    if not source.is_file():
        return None  # Consumer packages without the authoring bootstrap have no enrollment.
    spec = importlib.util.spec_from_file_location('enrolled_workspace_bootstrap', source)
    bootstrap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bootstrap)
    os.environ['HOME'] = pwd.getpwuid(os.getuid()).pw_dir
    common = bootstrap.common_directory(repo)
    if not bootstrap.anchor_path(Path.home(), common).is_file() or bootstrap.craft_process() or bootstrap.headless_process():
        return None
    scope = bootstrap.cli_binding(repo)[2]
    if scope.get('mode') != 'native-cli':
        raise ValueError('enrollment is not for the native command line')
    relative = Path('.local/state/siege/core-authoring') / bootstrap.state_path(Path.home(), common).name
    with bootstrap._physical_directory(Path.home(), relative, owned=True) as (descriptor, _):
        if stat.S_IMODE(os.fstat(descriptor).st_mode) & 0o077:
            raise ValueError('session state must be private')
    return Path.home() / relative


if __name__ == '__main__':
    try:
        workspace = enrolled_workspace(Path(sys.argv[1]).resolve(strict=True))
        if workspace:
            print(workspace)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print('test-guard: enrolled session evidence is unavailable: ' + str(error), file=sys.stderr)
