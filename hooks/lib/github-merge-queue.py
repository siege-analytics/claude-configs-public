#!/usr/bin/env python3
"""Pinned queue admission only; higher-level merge authority is unchanged (#1207)."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
sys.dont_write_bytecode, sys.pycache_prefix = True, os.devnull  # Installed package bytes are checked (#1943).
import time
from urllib.parse import urlsplit
from urllib.parse import quote
from task_actions import shell_tokens, github_graphql, gh_merge_refusal

SHA = r'[0-9a-fA-F]{40}'
ID = r'[A-Za-z0-9_-]+'
REPO = r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*'
# Policy: these branches may use the exact, pinned queue route without a
# separate local task gate only when a fresh read confirms the live merge-queue
# rule. Without it, CLI merges retain the ordinary task path and GraphQL is denied.
QUEUE_EXEMPT_BASES = ('develop', 'main')
READY_QUERY = ('query($owner:String!,$name:String!,$pr:Int!){repository(owner:$owner,name:$name){nameWithOwner '
               'pullRequest(number:$pr){number state isDraft viewerDidAuthor isCrossRepository baseRefName headRefName '
               'headRefOid mergeStateStatus commits(last:1){nodes{commit{oid statusCheckRollup{'
               'contexts(first:100){nodes{... on CheckRun{isRequired(pullRequestNumber:$pr)} '
               '... on StatusContext{isRequired(pullRequestNumber:$pr)}}}}}}}}}}')
NODE_QUERY = 'query($id:ID!){node(id:$id){... on PullRequest{id number baseRefName headRefOid repository{nameWithOwner}}}}'


class ProofUnavailable(ValueError):
    """The bounded read could not run or answer; this is not a mismatch."""


def parse_admin_override(command):
    """Recognize the narrow admin form; recognition does not grant authority."""
    if not isinstance(command, str) or not re.fullmatch(r'[A-Za-z0-9 _=-]+', command.strip()):
        return None
    tokens = shell_tokens(command)
    if not tokens or any(operator or globs for _word, operator, globs in tokens):
        return None
    args = [word for word, _operator, _globs in tokens]
    if len(args) < 4 or args[:3] != ['gh', 'pr', 'merge']:
        return None
    if not re.fullmatch(r'[1-9][0-9]*', args[3]):
        return None
    values, booleans, index = {}, set(), 4
    value_flags = {'--match-head-commit'}
    boolean_flags = {'--admin', '--merge', '--squash', '--rebase'}
    while index < len(args):
        flag = args[index]
        if flag in value_flags:
            if flag in values or index + 1 >= len(args):
                return None
            values[flag] = args[index + 1]
            index += 2
        elif flag.startswith('--match-head-commit='):
            if '--match-head-commit' in values:
                return None
            values['--match-head-commit'] = flag.split('=', 1)[1]
            index += 1
        elif flag in boolean_flags:
            if flag in booleans:
                return None
            booleans.add(flag)
            index += 1
        else:
            return None
    head = values.get('--match-head-commit', '')
    strategies = booleans.intersection({'--merge', '--squash', '--rebase'})
    if ('--admin' not in booleans or len(strategies) != 1
            or not re.fullmatch(SHA, head)):
        return None
    return {'form': 'admin', 'number': int(args[3]), 'head': head.lower()}


def require(value, message, error=ValueError):
    if not value:
        raise error('pinned merge queue: ' + message)


def merge_flags(args, check_pins):
    """Collect literal merge flags and head pins for the canonical form.

    parse_admin_override validates the one supported admin shape. This parser
    labels it for local publication checks, but it never grants a
    queue exemption; the queue-required predicate rejects the admin form.
    """
    flags, pins, index = [], [], 3
    value_flags = {'--match-head-commit', '--repo', '-R', '--subject', '-t',
                   '--body', '-b', '--body-file', '-F', '--author-email', '-A'}
    while index < len(args):
        word = args[index]
        if word == '--':
            break
        flag, equal, value = word.partition('=')
        if word.startswith('-'):
            flags.append((flag, bool(equal)))
            if check_pins and flag.startswith('--match'):
                require(flag == '--match-head-commit', 'unsupported head pin option')
                if not equal:
                    value = args[index + 1] if index + 1 < len(args) else ''
                require(re.fullmatch(SHA, value), 'full head pin required')
                pins.append(value)
            if flag in value_flags and not equal:
                index += 1
        index += 1
    return flags, pins


def command_segments(tokens):
    """Inspect supported control segments, excluding redirection operands."""
    segment, index = [], 0
    while index < len(tokens):
        word, operator, _globs = tokens[index]
        if operator and word in {'&&', '||', ';', '|'}:
            yield segment
            segment = []
        elif operator and re.fullmatch(r'[0-9]*(?:>>|>&|<&|>\||>|<)|&>>|&>', word):
            index += 1  # The redirected filename is not a command or an option.
        elif not operator:
            segment.append(word)
        index += 1
    yield segment


def parse(command):
    """One complete literal command. No shell or GraphQL program extension."""
    admin_target = parse_admin_override(command)
    if admin_target is not None:
        return admin_target  # No queue proof or exemption is attached.
    refusal = gh_merge_refusal(command)
    if refusal:  # Any spelling, any segment (#1207 AC3).
        raise ValueError('pinned merge queue: ' + refusal)
    assignments, quoted = set(), set()
    tokens = shell_tokens(command, assignment_words=assignments, quoted_words=quoted)
    task_cwd = None
    if len(tokens) >= 4 and tokens[0] == ('cd', False, ()) and 0 not in quoted:
        path, operator, globs = tokens[1]
        if (operator or globs or not os.path.isabs(path) or os.path.normpath(path) != path
                or any(ord(char) < 32 or ord(char) == 127 for char in path)
                or any(char.isspace() and char not in ' \t' for char in command)
                or tokens[2] != ('&&', True, ()) or 3 not in assignments):
            return None
        task_cwd = path
        tokens = tokens[3:]
        assignments = {index - 3 for index in assignments if index >= 3}
    args = [word for word, _, _ in tokens]
    task_bound_cli = bool(args and args[0].startswith('CCP_TASK_ID='))
    if task_cwd and not task_bound_cli:
        return None
    if task_bound_cli:
        identity = args[0].split('=', 1)[1]
        if (0 not in assignments or tokens[0][1] or tokens[0][2] or not identity.strip()
                or any(ord(char) < 32 or ord(char) == 127 for char in identity)):
            return None
        args = args[1:]
    normalized = []
    for word in args:
        if word.startswith('-R='):
            normalized.extend(['-R', word[3:]])
        else:
            normalized.append(word)
    args = normalized
    # gh accepts a repository selector before the command group as well as
    # after it. Normalize only literal -R/--repo selectors so the same pinned
    # merge proof covers both CLI spellings without admitting wrappers.
    prefix_repo = None
    if args and args[0] == 'gh':
        index = 1
        while index < len(args):
            word = args[index]
            if word in {'--repo', '-R'}:
                if prefix_repo is not None or index + 1 >= len(args):
                    return None
                prefix_repo = args[index + 1]
                index += 2
            elif word.startswith('--repo='):
                if prefix_repo is not None:
                    return None
                prefix_repo = word.split('=', 1)[1]
                index += 1
            elif word.startswith('-R') and len(word) > 2:
                if prefix_repo is not None:
                    return None
                prefix_repo = word[2:]
                index += 1
            else:
                break
        if args[index:index + 2] == ['pr', 'merge']:
            args = ['gh', 'pr', 'merge', *args[index + 2:]]
            if prefix_repo is not None:
                args.extend(['--repo', prefix_repo])
    if task_bound_cli and args[:3] != ['gh', 'pr', 'merge']:
        return None
    if args[:3] not in (['gh', 'pr', 'merge'], ['gh', 'api', 'graphql']):
        return None
    if any(operator or globs for _, operator, globs in tokens):
        return None
    if args[:3] == ['gh', 'api', 'graphql']:
        try:
            document = github_graphql(args)
        except (ValueError, TypeError, KeyError):
            return None  # Ordinary action parser owns unsupported non-queue transport.
        if document.get('kind') != 'other-mutation' or 'enqueuePullRequest' not in document.get('fields', []):
            return None
    if args[:3] == ['gh', 'pr', 'merge']:
        flags, pins = merge_flags(args, True)
        require(len(pins) <= 1, 'one full head pin required')
        if not pins:
            return None  # Ordinary task-scoped merge, never a queue exemption.
        if any(operator or globs for _, operator, globs in tokens):
            return None  # Ordinary composition must cover every target; no queue exemption.
        canonical = {'--merge', '--match-head-commit', '--repo', '-R'}
        if any(flag not in canonical or equal for flag, equal in flags):
            return None  # Non-exempt CLI options retain all ordinary guards.
        if len(args) < 4 or not re.fullmatch(r'[1-9][0-9]*', args[3]):
            return None  # Branch/URL/default selectors are not the canonical queue form.
    require(not any(operator or globs for _, operator, globs in tokens), 'standalone command required')
    require('\x00' not in command and '\n' not in command and '\r' not in command, 'single line required')
    # Shell double quotes keep a backslash before ordinary characters but shell_tokens drops it,
    # and GraphQL decodes \uXXXX: the validated bytes must be the delivered bytes.
    require('\\' not in command, 'backslash escapes unsupported')
    if args[:3] == ['gh', 'pr', 'merge']:
        if len(args) < 7:
            return None
        fields = {}
        i = 4
        while i < len(args):
            flag = args[i]
            if flag not in {'--merge', '--match-head-commit', '--repo', '-R'}:
                return None
            key = '--repo' if flag == '-R' else flag
            if key in fields:
                return None
            if key == '--merge':
                fields[key] = True
                i += 1
            else:
                if i + 1 >= len(args):
                    return None
                fields[key] = args[i + 1]
                i += 2
        if fields.get('--merge') is not True:
            return None
        repo = fields.get('--repo', '')
        if (repo and not re.fullmatch(REPO, repo)) or (task_cwd and not repo):
            return None
        target = {'form': 'cli', 'number': int(args[3]), 'head': fields['--match-head-commit'].lower(), 'repo': repo}
        if task_cwd:
            target['task_cwd'] = task_cwd
        return target
    require(args[:3] == ['gh', 'api', 'graphql'], 'literal GraphQL endpoint required')
    fields = {}
    for i in range(3, len(args), 2):
        require(i + 1 < len(args) and args[i] == '-f', 'only literal -f fields supported')
        key, equal, value = args[i + 1].partition('=')
        require(equal and key not in fields and key in {'query', 'id', 'oid'}, 'unknown or duplicate GraphQL field')
        fields[key] = value
    query = fields.get('query', '')
    # Lexically exact operation/response grammar, allowing ordinary whitespace.
    def graphql_tokens(text):
        pattern = re.compile(r'"[^"\\\r\n]*"|[_A-Za-z][_0-9A-Za-z]*|[$!():{},]')
        words, end = [], 0
        for match in pattern.finditer(text):
            require(not text[end:match.start()].strip(), 'unsupported GraphQL token')
            words.append(match.group())
            end = match.end()
        require(not text[end:].strip(), 'unsupported GraphQL token')
        return words
    words = graphql_tokens(query)
    variable = 'mutation($id:ID!,$oid:GitObjectID!){enqueuePullRequest(input:{pullRequestId:$id,expectedHeadOid:$oid}){mergeQueueEntry{position state}}}'
    literal = 'mutation{enqueuePullRequest(input:{pullRequestId:"NODE",expectedHeadOid:"HEAD"}){mergeQueueEntry{position state}}}'
    if words == graphql_tokens(variable):
        require(set(fields) == {'query', 'id', 'oid'}, 'both bound GraphQL variables required')
        node, head = fields['id'], fields['oid']
    else:
        expected = graphql_tokens(literal)
        require(set(fields) == {'query'} and len(words) == len(expected), 'single exact enqueuePullRequest operation required')
        node_index, head_index = expected.index('"NODE"'), expected.index('"HEAD"')
        node, head = words[node_index], words[head_index]
        require(re.fullmatch('"' + ID + '"', node) and re.fullmatch('"' + SHA + '"', head), 'literal PR node and full expected head required')
        words[node_index], words[head_index] = '"NODE"', '"HEAD"'
        require(words == expected, 'single exact enqueuePullRequest operation required')
        node, head = node[1:-1], head[1:-1]
    require(re.fullmatch(ID, node) and re.fullmatch(SHA, head), 'literal PR node and full expected head required')
    return {'form': 'graphql', 'node': node, 'head': head.lower()}


def verify(target, cwd):
    """Fixed read-only lookups under one shared three-second execution budget.

    None grants no queue exemption and leaves the ordinary task path. A CLI
    proof that cannot be read returns None for that path; GraphQL has no
    ordinary path, so its unreadable proof denies.
    """
    try:
        if target.get('form') == 'admin' or target.get('task_cwd'):
            return None  # Exact Task worktree and admin paths keep ordinary publication checks.
        return _verify(target, cwd)
    except ProofUnavailable:
        if target['form'] == 'cli':
            return None  # Canonical pinned merge keeps its task scope; never an exemption.
        raise


def verify_admin_checkout(target, cwd):
    """Prove the admin CLI's resolved repo is this task checkout's origin."""
    if target.get('form') != 'admin' or os.environ.get('GH_REPO'):
        return False
    host = os.environ.get('GH_HOST', '')
    if host and host.casefold() != 'github.com':
        return False
    remote = subprocess.run(['git', '-C', cwd, 'remote', 'get-url', 'origin'],
                            check=True, capture_output=True, text=True, timeout=2)
    remote_url = remote.stdout.strip()
    if '://' in remote_url:
        parsed = urlsplit(remote_url)
        remote_host, path = parsed.hostname or '', parsed.path
    else:
        match = re.fullmatch(r'(?:[^@/:]+@)?([^:/]+):([^\s]+)', remote_url)
        if not match:
            return False
        remote_host, path = match.groups()
    if remote_host.casefold() != 'github.com':
        return False
    repo = path.strip('/')
    if repo.endswith('.git'):
        repo = repo[:-4]
    if not re.fullmatch(REPO, repo):
        return False
    env = dict(os.environ)
    env.pop('GH_REPO', None)
    env['GH_HOST'] = 'github.com'
    env['GH_PROMPT_DISABLED'] = '1'
    resolved = subprocess.run(['gh', 'repo', 'view', '--json', 'nameWithOwner',
                               '--jq', '.nameWithOwner'], cwd=cwd, env=env,
                              check=True, capture_output=True, text=True, timeout=3)
    selected = resolved.stdout.strip()
    return bool(re.fullmatch(REPO, selected) and selected.casefold() == repo.casefold())


def ready_merge(target, cwd):
    """Prove that this account's own pinned PR is ready on GitHub, or say why not (#1943).

    GitHub's merge state covers required checks and every other branch rule
    for the exact head. A review that GitHub does not require is not asked for.
    """
    require(target and target.get('form') == 'cli' and target.get('repo') and not target.get('task_cwd'),
            'use one literal command with --repo, --merge and a full head pin')
    owner, name = target['repo'].split('/')
    repository = _reader(cwd)(['api', '--hostname', 'github.com', 'graphql', '-f', 'query=' + READY_QUERY, '-f', 'owner=' + owner,
                               '-f', 'name=' + name, '-F', 'pr=' + str(target['number'])])['data']['repository']
    repo, pr = repository['nameWithOwner'], repository['pullRequest']
    commit = pr['commits']['nodes'][0]['commit']
    require(repo.casefold() == target['repo'].casefold() and pr['number'] == target['number'], 'PR repository mismatch')
    require(pr['headRefOid'] == commit['oid'] == target['head'],
            'PR head is now ' + pr['headRefOid'] + '; check that commit before pinning it')
    require(pr['state'] == 'OPEN' and pr['isDraft'] is False, 'PR must be open and not a draft')
    require(pr['viewerDidAuthor'] is True, 'without a Task only your own PR can be merged')
    if repo.casefold() == 'siege-analytics/claude-configs-public' and pr['baseRefName'] == 'main':
        require(pr['headRefName'] == 'develop' and pr['isCrossRepository'] is False, 'only develop is promoted to main')
    checks = ((commit['statusCheckRollup'] or {}).get('contexts') or {}).get('nodes') or []
    require(checks, 'GitHub shows no checks for this head')
    # UNSTABLE means that only checks which are not required are failing or
    # pending. Without a required check, nothing says which failures matter.
    states = {'CLEAN', 'HAS_HOOKS'} | ({'UNSTABLE'} if any(check.get('isRequired') is True for check in checks) else set())
    require(pr['mergeStateStatus'] in states, 'GitHub merge state is ' + str(pr['mergeStateStatus'])
            + '; required checks and branch rules must be satisfied first')
    return dict(target, repository=repo, base=pr['baseRefName'])


def _reader(cwd):
    """Fixed GitHub reads that share one three-second execution budget."""
    require((os.environ.get('GH_HOST') or 'github.com') == 'github.com', 'ambient GitHub host override unsupported', ProofUnavailable)
    spec = importlib.util.spec_from_file_location('queue_runner', Path(__file__).with_name('craft-settings-router.py'))
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    deadline = time.monotonic() + 3.0

    def read(args):
        remaining = deadline - time.monotonic()
        require(remaining > 0, 'read deadline exhausted', ProofUnavailable)
        try:
            result, output, _error = runner.execute_hook('cd -- ' + shlex.quote(cwd) + ' && ' + shlex.join(['gh'] + args), b'', dict(os.environ), remaining)
            require(result == 0 and len(output.encode()) <= 65536, 'bounded GitHub proof failed', ProofUnavailable)
            return json.loads(output)
        except ProofUnavailable:
            raise
        except ValueError as exc:  # Runner timeout/output bound and undecodable JSON.
            raise ProofUnavailable('pinned merge queue: bounded GitHub proof failed') from exc

    return read


def _verify(target, cwd):
    read = _reader(cwd)
    if target['form'] == 'graphql':
        answer = read(['api', '--hostname', 'github.com', 'graphql', '-f', 'query=' + NODE_QUERY, '-f', 'id=' + target['node']])
        data = answer.get('data') if isinstance(answer, dict) else None
        pr = data.get('node') if isinstance(data, dict) else None
        require(isinstance(pr, dict) and pr.get('id') == target['node'], 'PR node lookup failed')
        owner = pr.get('repository')  # The base repository, where the merge lands.
        repo = owner.get('nameWithOwner') if isinstance(owner, dict) else None
        require(isinstance(repo, str) and re.fullmatch(REPO, repo), 'invalid PR repository identity')
        number = pr.get('number')
        require(type(number) is int and number > 0, 'invalid PR number')
        require(isinstance(pr.get('headRefOid'), str) and re.fullmatch(SHA, pr['headRefOid']) and pr['headRefOid'].lower() == target['head'], 'PR head changed or invalid')
        require(isinstance(pr.get('baseRefName'), str) and pr['baseRefName'], 'missing destination branch')
        if pr['baseRefName'] not in QUEUE_EXEMPT_BASES:
            return None  # No exemption; the ordinary path does not model GraphQL.
        rules = read(['api', '--hostname', 'github.com', 'repos/' + repo + '/rules/branches/' + quote(pr['baseRefName'], safe='')])
        require(isinstance(rules, list), 'malformed effective branch rules')
        require(any(isinstance(rule, dict) and rule.get('type') == 'merge_queue' for rule in rules),
                'destination does not require a merge queue')
        return dict(target, repository=repo, number=number, base=pr['baseRefName'])
    args = ['pr', 'view', str(target['number']), '--json', 'id,number,url,headRefOid,baseRefName']
    if target['repo']:
        args += ['--repo', target['repo']]
    pr = read(args)
    require(isinstance(pr, dict), 'missing PR identity')
    match = re.fullmatch(r'https://github\.com/(' + REPO + r')/pull/([1-9][0-9]*)', pr['url'])
    require(match and int(match[2]) == pr['number'] and isinstance(pr['number'], int), 'invalid PR URL identity')
    repo = match[1]
    require(isinstance(pr.get('headRefOid'), str) and re.fullmatch(SHA, pr['headRefOid']) and pr['headRefOid'].lower() == target['head'], 'PR head changed or invalid')
    require(isinstance(pr.get('id'), str) and re.fullmatch(ID, pr['id']), 'invalid PR node identity')
    require(pr['number'] == target['number'] and (not target['repo'] or target['repo'].lower() == repo.lower()), 'PR repository mismatch')
    require(isinstance(pr['baseRefName'], str) and pr['baseRefName'], 'missing destination branch')
    if pr['baseRefName'] not in QUEUE_EXEMPT_BASES:
        return None  # Not an exempt base: the ordinary task path applies.
    rules = read(['api', '--hostname', 'github.com', 'repos/' + repo + '/rules/branches/' + quote(pr['baseRefName'], safe='')])
    require(isinstance(rules, list), 'malformed effective branch rules')
    if not any(isinstance(rule, dict) and rule.get('type') == 'merge_queue' for rule in rules):
        return None  # Confirmed ordinary merge: retain task and publication checks.
    return dict(target, repository=repo, number=pr['number'], node=pr['id'], base=pr['baseRefName'])


def audit(target, session, directory):
    """Permission decision is durable before allow; this is not enqueue success."""
    root = Path(directory)
    require(session and root.is_absolute() and root.name == session, 'bound own-session directory required')
    for part in [root, *root.parents]:
        require(not part.is_symlink(), 'symlinked session path rejected')
    require(root.is_dir(), 'own session directory does not exist')
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            os.mkdir('data', mode=0o700, dir_fd=root_fd)
        except FileExistsError:
            pass  # Existing directory is checked with O_NOFOLLOW below.
        data_fd = os.open('data', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
        try:
            fd = os.open('merge-queue-decisions.jsonl', os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=data_fd)
        finally:
            os.close(data_fd)
    finally:
        os.close(root_fd)
    try:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.getuid(), 'unsafe audit file')
        record = dict(schema_version=1, decision='allow-enqueue', session=session, pr=target['number'],
                      repository=target['repository'], head=target['head'], node=target['node'], base=target['base'],
                      form=target['form'], time=time.time(), remote_success=False)
        blob = (json.dumps(record, sort_keys=True) + '\n').encode()
        require(os.write(fd, blob) == len(blob), 'incomplete audit write')
        os.fsync(fd)
    finally:
        os.close(fd)


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 4 and sys.argv[1] == '--admin-checkout':
        # This proves only the literal admin command shape and repository
        # identity. The task mutation guard still requires the ordinary task scope,
        # exact pinned PR head, review evidence, and publication checks.
        try:
            target = parse_admin_override(sys.argv[2])
        except BaseException:  # noqa: B036 - uncertainty never means safe
            sys.exit(4)
        if not target:
            sys.exit(1)
        try:
            verified = verify_admin_checkout(target, sys.argv[3])
        except BaseException:  # noqa: B036 - uncertainty never means safe
            sys.exit(4)
        sys.exit(0 if verified else 3)
    if len(sys.argv) == 3 and sys.argv[1] == '--merge-refusal':
        # destructive-guard protocol: 0 = clear, 3 = refuse. Any other status
        # (an import failure before this line exits 1; a predicate fault
        # exits 4) is neither: the guard then applies its text fallback.
        try:
            reason = (None if parse_admin_override(sys.argv[2]) is not None
                      else gh_merge_refusal(sys.argv[2]))
        except BaseException:  # noqa: B036 - a fault is never "clear"
            sys.exit(4)
        if reason:
            print('pinned merge queue: ' + reason)
            sys.exit(3)
        sys.exit(0)
    if len(sys.argv) == 3 and sys.argv[1] == '--pinned-head':
        target = parse(sys.argv[2])
        if target and target.get('form') in {'cli', 'admin'}:
            print(target['head'])
            sys.exit(0)
        sys.exit(1)
    # Pure grammar inspection has no authority. Guard exemptions use the fresh
    # queue predicate; UMG separately owns admission and the single audit.
    try:
        target = parse(sys.argv[2]) if len(sys.argv) in {3, 4} else None
        matched = target is not None and (
            len(sys.argv) == 3 and sys.argv[1] == '--classify'
            or len(sys.argv) == 4 and sys.argv[1] == '--queue-required'
            and (verify(target, sys.argv[3]) is not None or bool(ready_merge(target, sys.argv[3]))))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, ImportError, SyntaxError):
        matched = False
    sys.exit(0 if matched else 1)
