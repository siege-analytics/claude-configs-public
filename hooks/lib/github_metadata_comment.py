"""Typed standalone metadata posts, not Task authorization (#1245).

True selects the descriptive-post lane; None preserves existing single-command
checks; False declines this lane for malformed/dynamic/composed candidates.
No GitHub call or candidate executable is run. Both coordinator and destructive guards consume
this same recognizer; UMG owns the actual selected Task and remote target.
"""
import os
from pathlib import Path
import re
import sys
sys.dont_write_bytecode, sys.pycache_prefix = True, os.devnull  # Installed package bytes are checked (#1943).
import task_actions

def redirects_metadata(command):
    """An inline GitHub destination override cannot authorize a metadata write."""
    if 'GH_HOST' not in command and 'GH_REPO' not in command:
        return False
    from git_command import literal_prefix
    try:
        tokens = task_actions.shell_tokens(command)
    except ValueError:
        return False  # An unsupported shape retains its normal guards.
    segment = []
    for word, operator, _ in [*tokens, (';', True, ())]:
        if not operator:
            segment.append(word)
            continue
        if segment:
            try:
                arguments, environment = literal_prefix(segment, allow_env_options=True)
            except ValueError:
                arguments, environment = [], []
            if (set(environment) & {'GH_HOST', 'GH_REPO'} and arguments
                    and os.path.basename(arguments[0]) == 'gh'):
                position = 1
                if position < len(arguments):
                    position += task_actions._gh_repo_selector_width(arguments, position)
                if position < len(arguments) and arguments[position] in {'issue', 'pr'}:
                    position += 1
                    if position < len(arguments):
                        position += task_actions._gh_repo_selector_width(arguments, position)
                    writes = {'comment', 'create', 'edit', 'review', 'ready', 'close', 'reopen', 'merge'}
                    if position < len(arguments) and arguments[position] in writes:
                        return True
        segment = []
    return False


def metadata_comment(command, cwd, *, details=None):
    if redirects_metadata(command):
        return False
    try:
        lexed = task_actions.shell_tokens(command)
    except ValueError:
        return None  # Unparsed syntax never gains this lane; preserve old checks.
    # Hub tool calls may use a literal cd to the owning checkout before
    # opening an issue. Resolve the relative body against that actual cwd;
    # other compound metadata/state commands retain their existing checks.
    offset = 0
    while offset < len(lexed) and lexed[offset][0].startswith('CCP_TASK_ID=') and not any(lexed[offset][1:]):
        offset += 1
    if (len(lexed) >= offset + 6 and lexed[offset] == ('cd', False, ())
            and not any(lexed[offset + 1][1:]) and not lexed[offset + 1][0].startswith('-')
            and lexed[offset + 2] == ('&&', True, ())
            and [word for word, _, _ in lexed[offset + 3:offset + 6]] == ['gh', 'issue', 'create']):
        cwd = os.path.join(cwd or os.getcwd(), lexed[offset + 1][0])
        lexed = lexed[:offset] + lexed[offset + 3:]
    words = [word for word, _, _ in lexed]
    if any(operator for _, operator, _ in lexed) and any(
            words[i].rsplit('/', 1)[-1] == 'gh' and words[i + 1] in {'issue', 'pr'}
            and (words[i + 2] in {'comment', 'edit', 'review'} or words[i + 1:i + 3] == ['issue', 'create']) for i in range(len(words) - 2)):
        return False
    # Parse the existing binding metasyntax without changing the actual command
    # passed to UMG. Other environment/startup overrides take the old route.
    from git_command import SAFE_ENV, literal_prefix
    try:
        words, environment = literal_prefix(words, strict=True)
    except ValueError:
        return None
    if any(name not in SAFE_ENV for name in environment):
        return None
    start = 0
    if len(words) < start + 3 or words[start].rsplit('/', 1)[-1] != 'gh':
        return None
    resource, verb = words[start + 1:start + 3]
    if resource not in {'issue', 'pr'} or verb not in {'comment', 'edit', 'review', 'create'}:
        return None
    if verb == 'create' and resource != 'issue':
        return None
    if verb == 'review' and '--comment' not in words[start + 3:]:
        return None  # Approval/request-changes keep the existing transition proof.
    if any(operator or globs for _, operator, globs in lexed):
        return False
    args = words[start + 3:]
    values, flags, target = {}, set(), None
    value_flags = {'--body': 'body', '-b': 'body', '--body-file': 'file', '-F': 'file',
                   '--repo': 'repo', '-R': 'repo'}
    if verb == 'create':
        value_flags.update({'--title': 'title', '-t': 'title', '--label': 'label', '-l': 'label'})
    i = 0
    while i < len(args):
        word = args[i]
        flag, separator, attached = word.partition('=')
        if flag in value_flags:
            key = value_flags[flag]
            if key in values and key != 'label':
                return False
            if separator:
                value = attached
            else:
                i += 1
                if i == len(args):
                    return False
                value = args[i]
            if not value:
                return False
            values[key] = value
        elif word in {'--approve', '--request-changes'} and verb == 'review':
            return False
        elif word == '--comment' and resource == 'pr' and verb == 'review' and word not in flags:
            flags.add(word)
        elif word in {'--edit-last', '--create-if-none'} and verb == 'comment' and word not in flags:
            flags.add(word)
        elif not word.startswith('-') and target is None:
            target = word
        else:
            return None  # Unmodeled single-command flags keep the existing route.
        i += 1
    url = re.fullmatch(r'https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(issues|pull)/([0-9]+)', target or '')
    repository = values.get('repo', '')
    repo_match = re.fullmatch(r'(?:github\.com/)?([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)', repository, re.I) if repository else None
    if repository and not repo_match:
        return False
    repository = repo_match[1].casefold() if repo_match else ''
    if url:
        if url[2] != ('issues' if resource == 'issue' else 'pull') or repository and repository != url[1].casefold():
            return False
        repository, target = url[1].casefold(), url[3]
    if verb == 'create':
        if target is not None or not values.get('title', '').strip():
            return None
    elif target is None or not re.fullmatch(r'#?\+?[0-9]+', target):
        return None  # Other existing target forms retain their original checks.
    if target is not None:
        # gh parses numeric selectors with an optional #/+ and leading zeros.
        # Canonicalize the identity, without changing the actual command bytes.
        target = target.removeprefix('#').removeprefix('+').lstrip('0')
        if not target:
            return False
    if 'body' in values and 'file' in values:
        return False
    if not ({'body', 'file'} & values.keys()):
        return None
    if verb == 'review' and '--comment' not in flags:
        return None
    if 'file' in values:
        if values['file'] == '-':
            return False
        path = Path(values['file'])
        if not path.is_absolute():
            path = Path(cwd or os.getcwd()) / path
        try:
            if not path.is_file() or str(path).startswith(('/dev/', '/proc/')):
                return False
            with path.open('rb'):
                pass
        except OSError:
            return False
    if details is not None:
        details.update(resource=resource, operation=verb, repository=repository, selector=target)
        details['body_source'] = 'file' if 'file' in values else 'literal'
        # Preserve symlink/.. semantics: gh opens the original operand.
        details['body_path'] = str(path) if 'file' in values else ''
    return True
