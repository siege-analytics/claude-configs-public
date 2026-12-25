"""Operator-installed GitHub PR grants, independent from worker Task files."""
from pathlib import Path
import json
import os
import re
import stat


def policy_path():
    return Path.home() / '.claude' / 'github-pr-policy.json'


def operator_pr_grant(repository, actor, author=None):
    """Fail closed without a private, regular operator policy for this actor/repo."""
    path = policy_path()
    try:
        if path.resolve() != path.absolute():
            return False
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'r', encoding='utf-8') as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1
                    or info.st_size > 65536):
                return False
            def unique(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError('duplicate PR policy field')
                    result[key] = value
                return result
            data = json.loads(stream.read(65537), object_pairs_hook=unique)
        if set(data) != {'schema_version', 'grants'} or data['schema_version'] != 1 or not isinstance(data['grants'], list):
            return False
        for grant in data['grants']:
            if (not isinstance(grant, dict) or set(grant) != {'repository', 'actors', 'authors'}
                    or not isinstance(grant['repository'], str)
                    or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+', grant['repository'])
                    or not all(isinstance(grant[k], list) and all(isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9-]+(?:\[bot\])?', v) for v in grant[k]) for k in ('actors', 'authors'))):
                return False
        if len({g['repository'].casefold() for g in data['grants']}) != len(data['grants']):
            return False
        return any(g['repository'].casefold() == repository.casefold()
                   and actor.casefold() in {v.casefold() for v in g['actors']}
                   and (author is None or author.casefold() in {v.casefold() for v in g['authors']})
                   for g in data['grants'] if g['repository'].casefold() != 'siege-analytics/claude-configs-public')
    except (OSError, ValueError, TypeError, AttributeError):
        return False
