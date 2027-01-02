#!/usr/bin/env python3
"""The one guard. It refuses what hooks/permitted-refusals.json lists and allows the rest.

It reads a shell command as data, sees through wrappers, and checks each real
command against the rules below. A command it does not know is allowed. It
keeps no state, writes no file, and knows nothing about tasks or sessions.

  guard.py                      a tool call, as JSON on standard input
  guard.py commit-msg FILE      native Git hook
  guard.py pre-push REMOTE URL  native Git hook
"""
import ast
import fnmatch
import glob
import json
import os
import re
import shlex
import subprocess
import sys

UNKNOWN = '\ue000'  # Stands for text that only the running shell would know.
SECRET = '\ue001'  # Stands for what a secret file holds.
PROTECTED = {'main', 'master', 'develop', 'dev', 'development', 'staging', 'next', 'integration'}
MAIN_ROLE = {'main', 'master', 'prod', 'production', 'trunk', 'stable', 'release'}
PROMOTABLE = re.compile(r'(develop|dev|development|next|integration|staging|develop-next)\Z|(release|release-backport|promote|hotfix)/.')
SECRET_FILE = re.compile(r'\.env$|\.env\.(?!(example|sample|template|dist)$)|credentials\.json|service-account.*\.json|\.pem$|\.key$|id_rsa|id_ed25519'
                         r'|\.p12$|\.pfx$|token\.json|\.secrets?$', re.I)
OWNER_MAY_WAIVE = {'data-destroyed', 'work-destroyed', 'production-write', 'access-changed', 'checks-skipped', 'history-forced'}
HOME = os.path.realpath(os.path.expanduser('~'))
ALLOW_LIST = '.claude/destructive-bash-allowlist.txt'
SCRATCH = ('/tmp/', '/private/tmp/', '/var/folders/', '/private/var/folders/')


class Refused(Exception):
    def __init__(self, rule, detail):
        super().__init__(detail)
        self.rule = rule


def query(cwd, *argv, any_status=False):
    """A fixed read. None when it cannot be answered."""
    try:
        done = subprocess.run(argv, cwd=cwd, text=True, capture_output=True, timeout=8,
                              env={k: v for k, v in os.environ.items() if k != 'GH_REPO'})
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return done.stdout.rstrip() if any_status or done.returncode == 0 else None


def our_repository(cwd):
    url = cwd and query(cwd, 'git', 'config', '--get', 'remote.origin.url') or ''
    match = re.search(r'[:/]([^/:]+)/[^/]+$', url)
    return bool(match) and match[1] in os.environ.get('CLAUDE_SCOPED_OWNERS', 'siege-analytics').split(':')


# --- reading the shell -------------------------------------------------------

REDIRECT = re.compile(r'(\d*)(<<<|<<-?|<>|<&|>>|>\||>&|<|>)|(&>>?)')
OPERATORS = ('&&', '||', ';;', '|&', '|', ';', '&', '(', ')')


def lex(text, i=0, until='', tokens=None):
    """Tokens: ('op', text), ('word', parts) or ('to', fd, operator, parts). Returns (tokens, end)."""
    tokens, heredocs, cases = [] if tokens is None else tokens, [], 0
    while i < len(text):
        c = text[i]
        if text.startswith('\\\n', i):
            i += 2
        elif c == '\n':
            i += 1
            for index, mark, literal, tabs in heredocs:
                lines = []
                while i < len(text):
                    end = text.find('\n', i)
                    end = len(text) if end < 0 else end
                    line, i = text[i:end], end + 1
                    if (line.lstrip('\t') if tabs else line) == mark:
                        break
                    lines.append(line + '\n')
                body = ''.join(lines)
                parts = [('lit', body, True)] if literal else quoted_parts(body, 0, None)[0]
                tokens[index] = ('to', tokens[index][1], '<<<', parts)
            heredocs = []
            i = min(i, len(text))
            tokens.append(('op', '\n'))
        elif c.isspace():
            i += 1
        elif c == '#':
            end = text.find('\n', i)
            i = len(text) if end < 0 else end
        elif c == until and not cases:
            return tokens, i + 1
        elif text.startswith('((', i) and (not tokens or tokens[-1][0] == 'op'):
            end = text.find('))', i)
            i = len(text) if end < 0 else end + 2
        elif (match := REDIRECT.match(text, i)) and not re.match(r'[<>]\(', text[i:i + 2]):
            operator = match[2] or '>'
            i = match.end()
            while i < len(text) and text[i] in ' \t':
                i += 1
            parts, i = word(text, i)
            descriptor = match[1] or ('0' if operator[0] == '<' else '1')
            if operator in ('<<', '<<-'):
                heredocs.append((len(tokens), ''.join(p[1] for p in parts if p[0] == 'lit'),
                                 any(p[-1] for p in parts), operator == '<<-'))
                parts = []
            tokens.append(('to', descriptor, operator, parts))
        elif (operator := next((o for o in OPERATORS if text.startswith(o, i)), None)):
            tokens.append(('op', operator))
            i += len(operator)
        else:
            start = i
            parts, i = word(text, i)
            if i == start:
                raise ValueError('unreadable shell text')
            plain = text[start:i]
            cases += (plain == 'case') - (plain == 'esac' and cases > 0)
            tokens.append(('word', parts))
    if until:
        raise ValueError('unclosed substitution')
    return tokens, i


def dollar(text, i):
    """Read what follows a dollar sign at i. Returns (part, end)."""
    if text.startswith('$((', i):
        end = text.find('))', i)
        if end < 0:
            raise ValueError('unclosed arithmetic')
        return ('lit', UNKNOWN), end + 2
    if text.startswith('$(', i):
        tokens, end = lex(text, i + 2, ')')
        return ('run', tokens), end
    if text.startswith('${', i):
        depth, end = 1, i + 2
        while end < len(text) and depth:
            depth += {'{': 1, '}': -1}.get(text[end], 0)
            end += 1
        if depth:
            raise ValueError('unclosed expansion')
        match = re.match(r'([A-Za-z_]\w*|[0-9@*])(?::?[-=](.*))?\Z', text[i + 2:end - 1], re.S)
        return ('var', match[1], match[2] or '') if match else ('lit', UNKNOWN), end
    match = re.compile(r'\$([A-Za-z_]\w*|[0-9@*])').match(text, i)
    if match:
        return ('var', match[1], ''), match.end()
    return ('lit', '$'), i + 1


def backtick(text, i):
    end = i + 1
    while end < len(text) and text[end] != '`':
        end += 2 if text[end] == '\\' else 1
    if end >= len(text):
        raise ValueError('unclosed backtick')
    return ('run', lex(re.sub(r'\\([`\\$])', r'\1', text[i + 1:end]))[0]), end + 1


def quoted_parts(text, i, closer):
    """Double-quoted text, or a whole heredoc body when closer is None."""
    parts, plain = [], ''
    while i < len(text):
        c = text[i]
        if c == closer:
            return parts + [('lit', plain, True)], i + 1
        if c == '\\' and i + 1 < len(text):
            plain += '' if text[i + 1] == '\n' else text[i + 1] if text[i + 1] in '$`"\\' else text[i:i + 2]
            i += 2
        elif c in '$`':
            part, i = dollar(text, i) if c == '$' else backtick(text, i)
            parts += [('lit', plain, True), (*part, True)]
            plain = ''
        else:
            plain += c
            i += 1
    if closer:
        raise ValueError('unclosed quote')
    return parts + [('lit', plain, True)], i


def ansi(text):
    def decode(match):
        value = match[1]
        if value[0] in 'xuU' and len(value) > 1:
            return chr(min(int(value[1:], 16), 0x10ffff))
        if value[0] in '01234567':
            return chr(int(value, 8) & 0xff)
        return {'n': '\n', 't': '\t', 'r': '\r', 'e': '\x1b', 'a': '\a', 'b': '\b', 'f': '\f', 'v': '\v'}.get(value, value)
    return re.sub(r'\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[0-7]{1,4}|.)', decode, text, flags=re.S)


def word(text, i):
    """One shell word: parts of (kind, value..., quoted)."""
    parts = []
    while i < len(text):
        c = text[i]
        if re.match(r'[<>]\(', text[i:i + 2]):
            tokens, end = lex(text, i + 2, ')')
            parts.append(('feed' if c == '<' else 'sink', tokens, False))
            i = end
        elif c.isspace() or c in ';&|()<>':
            break
        elif c == '\\':
            if text[i + 1:i + 2] != '\n':
                parts.append(('lit', text[i + 1:i + 2], True))
            i += 2
        elif c == "'" or text.startswith("$'", i):
            start = i + (2 if c == '$' else 1)
            end = start
            while end < len(text) and text[end] != "'":
                end += 2 if c == '$' and text[end] == '\\' else 1
            if end >= len(text):
                raise ValueError('unclosed quote')
            parts.append(('lit', ansi(text[start:end]) if c == '$' else text[start:end], True))
            i = end + 1
        elif c == '"' or text.startswith('$"', i):
            more, i = quoted_parts(text, i + (2 if c == '$' else 1), '"')
            parts += more
        elif c in '$`':
            part, i = dollar(text, i) if c == '$' else backtick(text, i)
            parts.append((*part, False))
        else:
            parts.append(('lit', c, False))
            i += 1
    return parts, i


# --- following the shell -----------------------------------------------------

SHELLS = {'sh', 'bash', 'zsh', 'dash', 'ksh', 'ash', 'fish'}
WRAPPERS = {'env', 'command', 'exec', 'builtin', 'nohup', 'time', 'timeout', 'gtimeout', 'nice', 'ionice', 'stdbuf',
            'setsid', 'sudo', 'doas', 'su', 'caffeinate', 'chrt', 'taskset', 'flock', 'script', 'watch', 'parallel',
            'docker', 'podman', 'kubectl', 'uv', 'poetry', 'noglob', 'arch', 'xargs', 'ssh', 'busybox', 'unbuffer'}
LAKE_TOOLS = {'spark-sql', 'beeline', 'hive', 'trino', 'presto', 'databricks', 'dbsqlcli'}
SPARK_TOOLS = {'spark-submit', 'pyspark', 'spark-shell'}
RULED = {'git', 'gh', 'glab', 'rm', 'chmod', 'aws', 'mc', 'psql', 'mysql', 'dropdb', 'pg_restore', 'terraform', 'tofu', 'curl', 'cp', 'mv', 'tee', 'ln', 'sed', 'perl', 'helm',
         'truncate', 'touch', 'dd', 'install', 'rsync', 'ditto', 'unlink', 'chown', 'find', 'eval', 'echo', 'printf', 'cat',
         'make', 'source', '.'} | LAKE_TOOLS | SPARK_TOOLS
OPENERS, CLOSERS = {'if', 'while', 'until', '{'}, {'fi', 'done', 'esac', '}'}
SKIPPED = {'then', 'else', 'elif', 'do', '!', 'coproc'}
NAME = re.compile(r'[A-Za-z_]\w*\+?=')
STDIN = {'-', '/dev/stdin', '/dev/fd/0', '/proc/self/fd/0'}


def program(argv):
    return os.path.basename(argv[0]).lower() if argv else ''


def is_python(name):
    return bool(re.fullmatch(r'python(\d+(\.\d+)*)?|pypy\d*', name))


class Shell:
    """Walk commands without running them. Rules see each real command once."""

    def __init__(self, cwd):
        self.cwd, self.vars, self.branches, self.files, self.saved = cwd, {}, {}, {}, set()
        self.exported, self.depth, self.in_cluster = {}, 0, False

    def code(self, text, stdin=''):
        if self.depth > 12:
            raise ValueError('too deeply nested')
        self.depth, tokens = self.depth + 1, []
        try:
            lex(text, tokens=tokens)
        except ValueError:  # The shell still runs the complete lines before the fault.
            while tokens and tokens.pop() != ('op', '\n'):
                pass
            self.walk(tokens, stdin)
            raise
        else:
            return self.walk(tokens, stdin)
        finally:
            self.depth -= 1

    def expand(self, parts, sinks, stdin=''):
        """Return the words that these parts become."""
        words, started = [''], False
        for index, part in enumerate(parts):
            kind, value, quoted = part[0], part[1], part[-1]
            if kind == 'lit':
                if index == 0 and value == '~' and not quoted and (len(parts) == 1 or parts[1][1] == '/'):
                    value = HOME
                words[-1] += value
                started = started or quoted or bool(value)
                continue
            if kind == 'run':
                value = self.walk(value, stdin).rstrip('\n')
            elif kind == 'feed':
                name = '/dev/fd/feed%d' % len(self.files)
                self.files[name] = self.walk(value, stdin)
                value, quoted = name, True
            elif kind == 'sink':
                sinks.append(value)
                value, quoted = '/dev/fd/sink', True
            else:
                known = {'HOME': HOME, 'PWD': self.cwd or UNKNOWN, 'TMPDIR': os.environ.get('TMPDIR', UNKNOWN)}
                value = self.vars.get(value, known.get(value, part[2] or UNKNOWN))
            if isinstance(value, list):
                value, quoted = ' '.join(value), False
            if quoted:
                words[-1] += value
                started = True
                continue
            pieces = value.split()
            if pieces:
                started = True
                words[-1] += pieces[0]
                words += pieces[1:]
        return words if started else []

    def walk(self, tokens, stdin):
        outputs, groups, segment, piped, last = [], [], [], None, ''
        for token in [*tokens, ('op', '\n')]:
            if token[0] != 'op':
                segment.append(token)
                continue
            operator = token[1]
            segment, opened, closed = self.keywords(segment, groups, outputs, piped)
            inherited = next((g[0] for g in reversed(groups) if g[0] is not None), stdin)
            if any(t[0] == 'word' for t in segment) or segment and closed is None:
                last = self.simple(segment, piped if piped is not None and not opened else inherited)
                outputs.append(last)
            elif closed is not None:
                last = closed
            segment = []
            if operator == '(':
                groups.append((piped, len(outputs), (self.cwd, dict(self.vars))))
                piped = None
            elif operator == ')':
                if groups and groups[-1][2]:
                    _, start, (self.cwd, self.vars) = groups.pop()
                    last = '\n'.join(outputs[start:])
            elif operator in ('|', '|&'):
                piped = last
                if len(outputs) and last:
                    outputs.pop()  # The pipe takes it; only the last part is shown.
            else:
                piped = None
        return '\n'.join(filter(None, outputs))

    def keywords(self, segment, groups, outputs, piped):
        """Drop leading shell keywords; remember what a piped group reads."""
        opened, closed = False, None
        while segment and segment[0][0] == 'word' and all(p[0] == 'lit' and not p[-1] for p in segment[0][1]):
            plain = ''.join(p[1] for p in segment[0][1])
            if plain in ('for', 'select', 'case') and len(segment) > 1:
                words = [w for t in segment[1:] if t[0] == 'word' for w in self.expand(t[1], [])]
                if plain != 'case' and words:
                    self.vars[words[0]] = words[2:] or [UNKNOWN]
                groups.append((piped, len(outputs), None))
                return [], True, None
            if plain in OPENERS:
                groups.append((piped, len(outputs), None))
                opened = True
            elif plain in CLOSERS:
                if groups:
                    closed = '\n'.join(outputs[groups.pop()[1]:])
            elif plain not in SKIPPED:
                break
            segment = segment[1:]
        return segment, opened, closed

    def simple(self, segment, stdin):
        argv, env, targets, sinks, feeds, seen = [], {}, [], [], {}, True
        for token in segment:
            if token[0] == 'to':
                value = ' '.join(self.expand(token[3], sinks, stdin))
                descriptor, operator = token[1], token[2]
                if operator == '<<<':
                    feeds[descriptor] = value
                elif operator in ('<', '<>'):
                    feeds[descriptor] = stdin if value in STDIN else self.files.get(self.path(value), '')
                elif operator == '<&':
                    feeds[descriptor] = feeds.get(value, stdin if value == '0' else '')
                elif operator == '>&' and re.fullmatch(r'\d+|-', value):
                    seen = seen and descriptor != '1'
                else:
                    targets.append(value)
                    if descriptor == '1':
                        seen = False
                        sinks = [] if value != '/dev/fd/sink' else sinks
            elif token[0] == 'word':
                lead = ''.join(p[1] for p in token[1] if p[0] == 'lit' and not p[-1])
                words = self.expand(token[1], sinks, stdin)
                if not argv and NAME.match(lead) and words:
                    name, _, value = ' '.join(words).partition('=')
                    env[name.rstrip('+')] = value
                else:
                    argv += words
        self.files.update({'/dev/fd/' + fd: text for fd, text in feeds.items() if fd != '0'})
        stdin = feeds.get('0', stdin)
        for target in targets:
            check_write(self.path(target))
        if not argv:
            self.vars.update(env)
            self.exported.update({k: v for k, v in env.items() if k in self.exported or k in os.environ})
            return ''
        output = self.command(argv, env, stdin)
        for target in targets:
            path = self.path(target)
            self.files[path] = output
            check_switch(path, '', output)
        for sink in sinks:
            self.walk(sink, output)
        return output if seen else ''

    def path(self, value):
        if UNKNOWN in value or not os.path.isabs(value) and self.cwd is None:
            return value
        return os.path.normpath(os.path.join(self.cwd or '/', value))

    def text_of(self, name, stdin):
        """What a named file holds, when this command wrote it or the disk has it."""
        path = self.path(name)
        if name in STDIN:
            return stdin
        if path in self.files:
            return self.files[path]
        names = sorted(glob.glob(path + '/*.y*ml')) if os.path.isdir(path) else [path]
        try:
            return '\n---\n'.join(open(n, encoding='utf-8', errors='replace').read(1 << 20) for n in names if os.path.isfile(n))
        except OSError:
            return ''

    def command(self, argv, env, stdin):
        name, rest = program(argv), argv[1:]
        if name in SHELLS:
            return self.inner_shell(rest, stdin)
        if is_python(name) or name in SPARK_TOOLS:
            self.python(name, rest, stdin)
            return UNKNOWN
        if name in ('echo', 'printf'):
            return shown(name, rest)
        if name == 'eval':
            return self.code(' '.join(rest), stdin)
        if name == 'make' and SWITCH.search(' '.join(rest)):
            raise Refused('production-write', 'this turns public money figures on')
        if name in ('source', '.', 'make'):
            files = rest[rest.index('-f') + 1:] if name == 'make' and '-f' in rest else rest if name != 'make' else []
            if files:
                self.code(stdin if files[0] in STDIN else self.files.get(self.path(files[0]), ''), stdin)
            return ''
        if name in ('cd', 'pushd'):
            target = next((w for w in rest if not w.startswith('-') or w == '-'), HOME)
            self.cwd = None if UNKNOWN in target or target == '-' else self.path(target) if self.cwd or os.path.isabs(target) else None
            return ''
        if name in ('export', 'declare', 'local', 'readonly', 'typeset'):
            self.vars.update(w.split('=', 1) for w in rest if NAME.match(w))
            if name == 'export':
                self.exported.update({k: self.vars[k] for k in (w.split('=')[0] for w in rest) if k in self.vars})
            return ''
        if name == 'unset' and rest[:1] != ['-f']:
            self.exported.update(dict.fromkeys(rest, ''))
            return ''
        if name == 'read' and rest:
            self.vars[rest[-1]] = stdin.strip()
            return ''
        if name in ('cat', 'tee', 'head', 'tail', 'tr', 'sort', 'uniq'):
            texts = [self.files[self.path(w)] for w in rest if self.path(w) in self.files and name != 'tee']
            output = '\n'.join(texts) if texts and '-' not in rest else '\n'.join([*texts, stdin])
            if any(SECRET_FILE.search(os.path.basename(w)) for w in rest):
                output += SECRET
            if name == 'tee':
                for path in (self.path(w) for w in rest if not w.startswith('-')):
                    check_write(path)
                    check_switch(path, '', output)
                    self.files[path] = output
            return output
        if name in WRAPPERS:
            inner = self.wrapped(name, rest, env, stdin)
            if inner is not None:
                return inner
        if name == 'find':
            start = next((w for w in rest if not w.startswith('-')), '.')
            if {'-name', '-iname', '-path', '-ipath', '-regex', '-mtime', '-mmin', '-newer', '-empty', '-size'} & set(rest):
                start = os.path.join(start, 'found')  # A filter picks some things inside it.
            if '-delete' in rest:
                self.command(['rm', '-r', start], env, stdin)
            for flag in ('-exec', '-execdir', '-ok', '-okdir'):
                if flag in rest:
                    tail = rest[rest.index(flag) + 1:]
                    tail = tail[:next((i for i, w in enumerate(tail) if w in (';', '+')), len(tail))]
                    self.command([w.replace('{}', start) for w in tail] or ['true'], env, stdin)
            return ''
        check_command(self, argv, {**self.exported, **env}, stdin)
        return UNKNOWN

    def inner_shell(self, rest, stdin):
        index, wants_code = 0, False
        while index < len(rest) and re.match(r'[-+].', rest[index]):
            option = rest[index]
            index += 1
            if option == '--':
                break
            if (option in ('-n', '-nc') or option == '-o' and rest[index:index + 1] == ['noexec']) and not {'+o', '+n'} & set(rest):
                return ''  # Only checks the syntax.
            if option.startswith('--'):
                index += option in ('--rcfile', '--init-file')
                continue
            wants_code = wants_code or 'c' in option
            index += option[-1] in 'oO' or 'o' in option[1:-1]
        operands = rest[index:]
        saved = self.cwd, dict(self.vars), dict(self.branches)
        try:
            if wants_code and operands:
                self.vars.update({str(i): w for i, w in enumerate(operands[1:])})
                self.vars['@'] = operands[2:]
                return self.code(operands[0], stdin)
            if operands and operands[0] not in STDIN and '-s' not in rest:
                return self.code(self.files.get(self.path(operands[0]), ''), stdin)
            return self.code(stdin.replace(UNKNOWN, ' '))
        finally:
            self.cwd, self.vars, self.branches = saved

    def python(self, name, rest, stdin):
        code = None
        for index, value in enumerate(rest):
            if re.fullmatch(r'-[A-Za-z]*c', value) and index + 1 < len(rest) and not value.startswith(('-W', '-X')):
                code = rest[index + 1]
            elif value.startswith('-c') and len(value) > 2:
                code = value[2:]
            elif value.startswith('-') and value != '-' or index and rest[index - 1] in ('-W', '-X'):
                continue
            else:
                code = stdin if value in STDIN else self.files.get(self.path(value), '')
            break
        if name in SPARK_TOOLS:
            code = '\n'.join([code or '', *rest])
        python_code(self, stdin if code is None else code)

    def wrapped(self, name, rest, env, stdin):
        """Follow the command that a wrapper runs. None when the wrapper is itself the command."""
        if name == 'kubectl':
            words = [v for o, v in options(rest, *KUBE_OPTIONS) if not o]
            if words[:1] != ['exec']:
                return None
            own = rest[:rest.index('--')] if '--' in rest else rest
            self.in_cluster = True
            forwards = any(re.fullmatch(r'-[a-z]*i[a-z]*|--stdin(=true)?', w) for w in own)
            stdin, rest = stdin if forwards else '', rest[rest.index('--') + 1:] if '--' in rest else rest[rest.index('exec') + 2:]
        elif name in ('docker', 'podman') and not {'exec', 'run'} & set(rest[:4]):
            return None
        elif name == 'ssh':
            outside, self.cwd, self.in_cluster = (self.cwd, self.in_cluster), None, True
            try:
                while rest and rest[0].startswith('-'):
                    rest = rest[1 + bool(re.fullmatch('-[A-Za-z]*[bcDEeFIiJLlmOopQRSWw]', rest[0])):]
                return self.code(' '.join(rest[1:]), stdin)
            finally:
                self.cwd, self.in_cluster = outside
        elif name == 'xargs':
            mark = next((w[2:] or rest[i + 1] for i, w in enumerate(rest[:-1]) if w.startswith('-I')), None)
            if mark:
                rest = [w.replace(mark, stdin.strip()) for w in rest]
            else:
                items = stdin.split('\0') if {'-0', '--null'} & set(rest) else words_of(stdin)
                if rest[-1:] == ['-c']:
                    return '\n'.join(map(self.code, items))
                rest = [*rest, *items]
            stdin = ''
        env = dict(env, GH_REPO='') if name == 'env' and {'-i', '-'} & set(rest) else dict(env)
        for index, value in enumerate(rest):
            if NAME.match(value) and not re.search(r'\s', value):
                env.update([value.split('=', 1)])
            elif program([value]) in WRAPPERS | RULED | SHELLS or is_python(program([value])):
                return self.command(rest[index:], env, stdin)
            elif value in ('-S', '--split-string', '-c', '--command') or re.match(r'(-S|--split-string=|--command=).', value):
                text = re.sub(r'^(-S|-c|--split-string=?|--command=?)', '', value)
                tail = rest[index + 1:]
                return self.code(' '.join([text, *tail[:not text], *map(shlex.quote, tail[not text:])]), stdin)
            elif name in ('watch', 'parallel') and ' ' in value:
                return self.code(value, stdin)
        return ''


def words_of(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def shown(name, rest):
    if name == 'echo':
        decode = '-E' not in rest[:1]
        while rest and re.fullmatch(r'-[neE]+', rest[0]):
            rest = rest[1:]
        plain = ' '.join(rest)
        return ansi(plain) if decode and '\\' in plain else plain
    if not rest:
        return ''
    form, values = ansi(rest[0]), rest[1:]
    needed = len(re.findall(r'%[sbqd]', form))
    def fill(items):
        items = iter(items)
        show = {'s': str, 'd': str, 'b': ansi, 'q': shlex.quote}
        return re.sub(r'%([sbqd%])', lambda m: '%' if m[1] == '%' else show[m[1]](next(items, '')), form)
    return ''.join(fill(values[i:i + needed]) for i in range(0, max(len(values), 1) if needed else 1, needed or 1))


RUNNER = re.compile(r'(?:^|\.)(system|popen|run|call|check_call|check_output|getoutput|getstatusoutput|exec\w*|spawn\w*|eval)$', re.I)


def python_code(shell, code):
    """Inline Python or Spark: raw object storage writes, table losses, and commands it starts."""
    joined = re.sub(r'["\']\s*\+\s*["\']', '', code)
    if shell.in_cluster and re.search(r'\bwrite\s*\.\s*format\(', code) and 'saveAsTable' not in code:
        raise Refused('production-write', 'this writes files from inside the cluster instead of through the catalog')
    if re.search(r's3a?://', joined) and re.search(r'\.\s*write\b(?!\s*\()|["\']write["\']|\bwrite(To|Stream)\b|\bsaveAsTextFile\b|\b(s3fs|fsspec|smart_open)\b[\s\S]*\bwrite\b', code):
        raise Refused('production-write', 'this writes files straight to object storage instead of through the catalog')
    if re.search(r'spark|delta|trino|iceberg', code, re.I) and 'local[' not in code:
        check_lake(code)
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return
    def text(node):
        found = sorted((n for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, (str, bytes))),
                       key=lambda n: (n.lineno, n.col_offset))
        return [n.value.decode('latin-1') if isinstance(n.value, bytes) else n.value for n in found]
    def runs(name):
        return RUNNER.search(name or '')
    if not any(isinstance(n, ast.Call) and runs(ast.unparse(n.func)) or isinstance(n, ast.ImportFrom)
               and any(runs(a.name) for a in n.names) for n in ast.walk(tree)):
        return
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple, ast.Call)) and (words := text(node)):
            shell.command(words, {}, '')
            if isinstance(node, (ast.Call, ast.Tuple)) and len(words) > 2:
                shell.command([words[0], *words[2:]], {}, '')  # exec-style: path, then the name, then arguments
        for value in text(node) if isinstance(node, ast.Constant) else ():
            if ' ' in value and value != code:
                try:
                    shell.code(value)
                except ValueError:
                    python_code(shell, value)


# --- rules: files ------------------------------------------------------------

def check_write(path):
    """Installed guard files, and the owner's allow-list, are not ours to change."""
    if not os.path.isabs(path) or path.startswith('/dev/'):
        return
    root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    places = [HOME + '/.claude/hooks', HOME + '/.local/share/siege/authoring']
    if not any(os.path.exists(os.path.join(parent, '.git')) for parent in (root, os.path.dirname(root), os.path.dirname(os.path.dirname(root)))):
        places.append(root + '/hooks')  # An installed copy, not a source checkout.
    for candidate in {path, os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))}:
        if (any((candidate + '/').startswith(place + '/') for place in places)
                or candidate in (HOME + '/.claude', HOME + '/.local/share/siege')
                or re.search(r'/\.craft-agent/workspaces/[^/]+/hooks(/|$)|/\.git/hooks(/|$)', candidate)
                or candidate.endswith('/' + ALLOW_LIST)):
            raise Refused('guard-tampered', 'this changes installed guard files: ' + path)


SWITCH = re.compile(r'PUBLIC_MONEY\w*\W{0,6}?\s*(?:\\?["\']?value\\?["\']?\s*[:=]\s*)?\\?["\']?(true|1|yes|on|enabled)\b', re.I)


def check_switch(path, before, after):
    """Public money figures are turned on by the owner. Only settings files and commands count, not prose."""
    settings = re.search(r'\.(ya?ml|json|env|toml|tf|tfvars|conf|properties|ini)$|(^|/)\.env[^/]*$', path)
    if settings and SWITCH.search(after) and not SWITCH.search(before):
        raise Refused('production-write', 'this turns public money figures on')


def holds_work(path):
    """What would be lost with this checkout: uncommitted changes, or commits no remote has."""
    if (path + '/').startswith(SCRATCH) or not os.path.exists(os.path.join(path, '.git')):
        return False
    return bool(query(path, 'git', 'status', '--porcelain') or os.path.isdir(os.path.join(path, '.git'))
                and query(path, 'git', 'log', '--branches', '--not', '--remotes', '-1', '--format=%h'))


def options(args, valued='', long_valued=()):
    """Yield (option, value); a bare operand has an empty option."""
    index = 0
    while index < len(args):
        item = args[index]
        index += 1
        if item == '--':
            yield from (('', operand) for operand in args[index:])
            return
        if item.startswith('--'):
            name, equal, value = item.partition('=')
            if not equal and len(name) > 3 and any(full.startswith(name) for full in long_valued) and index < len(args):
                value = args[index]
                index += 1
            yield name, value
        elif item.startswith('-') and len(item) > 1:
            for position, flag in enumerate(item[1:], 2):
                if flag in valued:
                    value = item[position:].removeprefix('=')
                    if not value and index < len(args):
                        value = args[index]
                        index += 1
                    yield '-' + flag, value
                    break
                yield '-' + flag, ''
        else:
            yield '', item


def means(option, *names):
    """Git accepts any unique beginning of a long option."""
    return option in names or len(option) > 4 and any(name.startswith(option) for name in names if name.startswith('--'))


# --- rules: commands ---------------------------------------------------------

PERSONAL = {'Documents', 'Desktop', 'Downloads', 'Library', 'Pictures', '.ssh', '.aws', '.kube', '.gnupg', '.config', '.claude'}
MANAGED = re.compile(r's3a?://(?:hive-warehouse|silver|gold|bronze|bullion|platinum|quicksilver)(?:/|$)', re.I)
SQL_WRITE = re.compile(r'\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER)\b', re.I)
LAKE_LOSS = re.compile(r'\b(?:DROP\s+(?:TABLE|SCHEMA|DATABASE|CATALOG)|TRUNCATE\s+TABLE|DELETE\s+FROM|VACUUM'
                       r'|INSERT\s+OVERWRITE(?:\s+TABLE)?|CREATE\s+OR\s+REPLACE\s+TABLE)\s+(?:IF\s+EXISTS\s+)?([\w.`"{}-]+)', re.I)
LAKE_CALL = re.compile(r'DeltaTable[\s\S]*\.(vacuum|delete)\s*\(|\bexpire_snapshots\b|\bremove_orphan_files\b|\bexpireSnapshots\b'
                       r'|retentionDurationCheck\.enabled\W+false|RetentionDuration\W+(interval\s+)?0|\bRETAIN\s+0\b'
                       r'|mode\(\s*["\']overwrite["\']\s*\)[\s\S]*\.(saveAsTable|insertInto)\s*\(', re.I)
TRIAL = re.compile(r'(^|[.`"])(dev|test|tmp|temp|scratch|sandbox|local)(?=[_.`"\d]|$)', re.I)


def check_lake(text):
    names = LAKE_LOSS.findall(text)
    if any(not TRIAL.search(name) for name in names) or not names and LAKE_CALL.search(text):
        raise Refused('data-destroyed', 'this removes or overwrites table data, or the history that could restore it')


def check_command(shell, argv, env, stdin):
    name, rest = program(argv), argv[1:]
    flags = ''.join(w[1:] for w in rest if re.match(r'-[A-Za-z]', w))
    paths = [w for w in rest if not w.startswith('-')]
    everything = ' '.join([*rest, stdin])
    if name in ('gh', 'curl'):
        sent = [v for o, v in options(rest, 'dFT' if name == 'curl' else 'F', ('--data', '--data-binary', '--form', '--upload-file', '--body-file',
                                                                            '--notes-file', '--input', '--field')) if o and o != '--body']
        sent += paths[2:] * (paths[:2] == ['gist', 'create'])
        if SECRET in everything or any(SECRET_FILE.search(os.path.basename(v.rpartition('@')[2])) and '://' not in v for v in sent):
            raise Refused('secret-staged', 'this sends the contents of a secret file')
    if name == 'git':
        check_git(shell, rest, env)
    elif name in ('gh', 'glab'):
        check_hub(shell, name, rest, env)
    elif name == 'kubectl':
        check_kube(shell, rest, stdin)
    elif name == 'helm' and SWITCH.search(everything):
        raise Refused('production-write', 'this turns public money figures on')
    elif name == 'rm' and (re.search('[rR]', flags) or '--recursive' in rest):
        for path in paths:
            plain = re.sub(r'/+', '/', path)
            plain = re.sub(r'(?<=/)\.?\*$|(?<=.)/$', '', plain).rstrip('/') or ('/' if path.startswith('/') else plain)
            if plain in ('.', '..', '*', '~') or shell.path(plain) in ('/', HOME, os.path.expanduser('~'), os.path.dirname(HOME)):
                if plain != '*' or shell.cwd in ('/', HOME):
                    raise Refused('data-destroyed', 'recursive deletion of ' + path)
            target = shell.path(plain)
            if os.path.dirname(target) == '/' and target != '/tmp' or os.path.dirname(target) == HOME and os.path.basename(target) in PERSONAL:
                raise Refused('data-destroyed', 'recursive deletion of ' + path)
            if os.path.basename(target) == '.git' and holds_work(os.path.dirname(target)):
                raise Refused('work-destroyed', path + ' holds work that is saved nowhere else')
            if holds_work(shell.path(path)) and shell.path(path) not in shell.saved:
                raise Refused('work-destroyed', path + ' is a checkout with work that is saved nowhere else')
    elif name == 'chmod' and ('R' in flags or '--recursive' in rest):
        if any(re.fullmatch(r'0?[0-7]?[0-7][0-7][2367]|([ugoa]*[oa][ugoa]*)?[+=][rxXst]*w\S*', p) for p in paths[:1]):
            raise Refused('access-changed', 'this makes a whole tree writable by everyone')
    elif name == 'aws':
        words = [v for o, v in options(rest, '', AWS_OPTIONS) if not o]
        if words[:1] == ['s3'] and words[1:2] and words[1] in ('rm', 'mv', 'rb') and any('s3://' in w for w in words):
            raise Refused('data-destroyed', 'this removes objects from S3')
        if words[:2] == ['s3', 'sync'] and '--delete' in rest and words[-1].startswith('s3://'):
            raise Refused('data-destroyed', 'this removes objects from S3')
        if words[:1] and words[0] in ('rds', 'ec2') and re.match('delete-(db|snapshot|volume)', ' '.join(words[1:])):
            raise Refused('data-destroyed', 'this deletes a database, a volume or a backup')
        if words[:1] == ['iam'] and not re.match('(get|list|simulate|generate)-', ' '.join(words[1:])) or re.match('s3api put-(bucket-(policy|acl)|public-access-block)', ' '.join(words)):
            raise Refused('access-changed', 'this changes who has access')
        if words[:1] == ['s3api'] and words[1:] and words[1].startswith('delete-'):
            raise Refused('data-destroyed', 'this removes objects from S3')
        if words[:1] == ['s3'] and words[1:2] and words[1] in ('cp', 'sync') and MANAGED.match(words[-1]):
            raise Refused('production-write', 'this copies files into a catalog-managed bucket')
    elif name == 'mc':
        words = [v for o, v in options(rest, 'C', ('--attr', '--config-dir', '--tags', '--storage-class')) if not o]
        if words[:1] in (['rm'], ['rb']):
            raise Refused('data-destroyed', 'this removes stored objects')
        if words and (words[0] in ('cp', 'mirror') and MANAGED.match(words[-1]) or words[0] == 'mv' and any(map(MANAGED.match, words[1:]))):
            raise Refused('production-write', 'this changes files in a catalog-managed bucket')
    elif name in ('psql', 'mysql', 'dropdb', 'pg_restore'):
        check_database(shell, name, rest, env, stdin)
    elif name in ('terraform', 'tofu') and (paths[:1] == ['destroy'] or paths[:1] == ['apply'] and '-destroy' in rest):
        raise Refused('data-destroyed', 'this destroys everything the configuration describes')
    elif name in LAKE_TOOLS:
        check_lake(everything)
    elif name == 'curl':
        found = list(options(rest, 'XdHoFuT', ('--request', '--data', '--json', '--header')))
        url = next((match for w in rest if (match := re.search(r'api\.github\.com/(\S*)', w))), None)
        method = next((v for o, v in found if o in ('-X', '--request')), '')
        if url and (method or any(o in ('-d', '-F', '-T') or o.startswith(('--data', '--json')) for o, _ in found)):
            check_api(url[1], method or 'POST', [])
    written = []
    if name in ('rm', 'unlink', 'truncate', 'touch', 'chmod', 'chown', 'mv') or name in ('sed', 'perl') and 'i' in flags:
        written = paths
        if name in ('sed', 'perl') and SWITCH.search(everything):
            raise Refused('production-write', 'this turns public money figures on')
    elif name in ('cp', 'install', 'rsync', 'ditto', 'ln'):
        into = [v for o, v in options(rest, 't', ('--target-directory',)) if o in ('-t', '--target-directory')] if name != 'rsync' else []
        written = into or paths[-1:]
    elif name == 'dd':
        written = [w[3:] for w in paths if w.startswith('of=')]
    for path in written:
        check_write(shell.path(path))


def check_database(shell, name, rest, env, stdin):
    """A local database is yours to change. In one that cannot be named, only losses are refused."""
    host, text = env.get('PGHOST', ''), ' '.join([*rest, stdin])
    hidden = shell.in_cluster or UNKNOWN in host
    for option, value in options(rest, 'hcdfpUjnt', ('--host', '--command', '--dbname', '--file', '--port', '--username')):
        if option in ('-f', '--file'):
            text += ' ' + shell.text_of(value, stdin)
        elif option not in ('-c', '--command'):
            found = re.search(r'://(?:[^@/]*@)?([^:/?]+)|\bhost=(\S+)', value)
            host = value if option in ('-h', '--host') else (found[1] or found[2]) if found else host
            hidden = hidden or UNKNOWN in value
    text = re.sub(r"'[^']*'", "''", text)
    if name == 'dropdb' or name == 'pg_restore' and {'-c', '--clean'} & set(rest):
        text = 'DROP'
    remote = host and not re.fullmatch(r'localhost|127\.\S*|::1|/.*', host)
    if hidden and re.search(r'\b(DROP|TRUNCATE|DELETE)\b', text, re.I) or remote and SQL_WRITE.search(text):
        raise Refused('production-write', 'this changes data in a remote database')


AWS_OPTIONS = ('--metadata', '--expected-size', '--cli-binary-format', '--profile', '--region', '--endpoint-url', '--output',
               '--query', '--exclude', '--include', '--acl', '--storage-class', '--content-type', '--sse', '--sse-kms-key-id')
KUBE_OPTIONS = 'nscflpo', ('--namespace', '--context', '--kubeconfig', '--cluster', '--user', '--server', '--filename', '--selector',
                           '--patch', '--type', '--output', '--container', '--kustomize', '--request-timeout', '--as', '--token')
LASTING = re.compile(r'(pvc?|persistentvolume(claim)?s?|ns|namespaces?|secrets?|sts|statefulsets?|crds?|customresourcedefinitions?'
                     r'|\w*clusters?|\w*backups?|\w*databases?|\w*datacenters?|volumesnapshot\w*|sc|storageclass(es)?)\Z')
GRANTS = re.compile(r'(secrets?|(cluster)?roles?|(cluster)?rolebindings?|networkpolic(y|ies)|netpol|ing|ingress(es)?)\Z')


def check_kube(shell, rest, stdin):
    """Judge by what is lost or opened, not by the verb: workloads come back from code."""
    found = list(options(rest, *KUBE_OPTIONS))
    words = [value for option, value in found if not option]
    given = {option for option, _ in found}
    if not words or given & {'--dry-run'}:
        return
    verb, operands = words[0], words[1:]
    files = [value for option, value in found if option in ('-f', '--filename')]
    text = '\n'.join(shell.text_of(name, stdin) for name in files)
    kinds = re.findall(r'^[\s{-]*["\']?kind["\']?\s*:\s*["\']?(\w+)', text, re.M) + re.findall(r'"kind"\s*:\s*"(\w+)"', text)
    named = [w for w in operands if '/' in w] or [k for w in operands[:1] for k in w.split(',')]
    kinds = [re.split(r'[/.]', kind)[0].lower() for kind in [*kinds, *named]]
    if SWITCH.search(' '.join(rest)):
        raise Refused('production-write', 'this turns public money figures on')
    if verb == 'delete':
        if '--all' in given:
            raise Refused('data-destroyed', 'this deletes everything of a kind')
        lasting = next(filter(LASTING.match, kinds), None)
        if lasting or not kinds:
            raise Refused('data-destroyed', 'deleting %s loses what cannot be made again from code' % (lasting or 'things this cannot name'))
    if verb in ('delete', 'create', 'apply', 'patch', 'replace', 'edit', 'set') and any(map(GRANTS.match, kinds)):
        raise Refused('access-changed', 'this changes cluster secrets, roles or network access')


# --- rules: Git --------------------------------------------------------------

def protected_ref(name):
    return any(fnmatch.fnmatchcase(ref, name) for branch in PROTECTED for ref in (branch, 'heads/' + branch, 'refs/heads/' + branch))


def check_setting(key, value, removing=False):
    if key.lower() == 'core.hookspath':
        raise Refused('checks-skipped', 'this changes which Git hooks run')
    if key.lower() == 'commit.gpgsign' and (removing or value.lower() in ('false', 'no', 'off', '0', '')):
        raise Refused('checks-skipped', 'this turns commit signing off')


GIT_VALUES = {'commit': ('mFCct', ('--message', '--file', '--author', '--date', '--template', '--trailer', '--fixup', '--squash')),
              'clone': ('ubcoj', ('--config', '--branch', '--upload-pack', '--origin', '--depth')),
              'switch': ('cC', ('--create', '--force-create', '--orphan')), 'checkout': ('bB', ('--orphan',)),
              'restore': ('s', ('--source',)), 'push': ('o', ('--push-option', '--repo', '--exec', '--receive-pack')),
              'merge': ('m', ('--message',)), 'tag': ('m', ('--message',)), 'rebase': ('x', ('--exec', '--onto')),
              'clean': ('e', ('--exclude',)), 'stash': ('m', ('--message',)), 'fetch': ('', ('--refmap', '--depth'))}


def check_git(shell, args, env):
    cwd, index, config = shell.cwd, 0, {}
    pairs = [(env.get('GIT_CONFIG_KEY_%d' % i, ''), env.get('GIT_CONFIG_VALUE_%d' % i, '')) for i in range(10)]
    pairs += re.findall(r"'?([\w.-]+)'?='?([^' ]*)", env.get('GIT_CONFIG_PARAMETERS', ''))
    while index < len(args) and args[index].startswith('-'):
        option, _, value = args[index].partition('=')
        takes = args[index] in ('-C', '-c', '--git-dir', '--work-tree', '--namespace', '--config-env', '--exec-path')
        value = args[index + 1] if takes and index + 1 < len(args) else value if option.startswith('--') else args[index][2:]
        if option.startswith('-C') or option == '--work-tree':
            cwd = None if UNKNOWN in value or cwd is None and not os.path.isabs(value) else os.path.normpath(os.path.join(cwd or '/', value))
        elif option.startswith('-c') or option == '--config-env':
            pairs.append(value.partition('=')[::2] if '=' in value else (value, 'true'))
        index += 2 if takes else 1
    for key, value in pairs:
        check_setting(key, value)
        config[key.lower()] = value
    if index >= len(args):
        return
    verb, rest = args[index], args[index + 1:]
    where = cwd if cwd and os.path.isdir(cwd) else None
    alias = config.get('alias.' + verb.lower()) or (where and query(where, 'git', 'config', '--get', 'alias.' + verb)
                                                    if re.fullmatch(r'[\w-]+', verb) else None)
    if alias and shell.depth < 8:
        inner = Shell(cwd)
        inner.branches, inner.saved, inner.depth = shell.branches, shell.saved, shell.depth + 1
        inner.code((alias[1:] if alias.startswith('!') else 'git ' + alias) + ' ' + ' '.join(map(shlex.quote, rest)))
        return
    def branch():
        return shell.branches.get(cwd) or where and query(where, 'git', 'symbolic-ref', '--quiet', '--short', 'HEAD') or ''
    found = list(options(rest, *GIT_VALUES.get(verb, ('', ()))))
    operands = [value for option, value in found if not option]
    for option, value in found:
        if means(option, '--no-gpg-sign'):
            raise Refused('checks-skipped', 'this skips commit signing')
        if verb in ('commit', 'push', 'merge', 'rebase', 'am') and (
                option != '--no-ver' and means(option, '--no-verify') or verb == 'commit' and option == '-n'):
            raise Refused('checks-skipped', 'this skips the Git hooks')
        if verb == 'clone' and (option == '-c' or means(option, '--config')):
            check_setting(*value.partition('=')[::2])
    if verb == 'config':
        removing = any(means(o, '--unset', '--unset-all', '--remove-section') for o, _ in found) or operands[:1] in (['unset'], ['remove-section'])
        reading = any(o.startswith('--get') or o in ('--list', '-l') for o, _ in found) or operands[:1] in (['get'], ['list'])
        operands = operands[operands[:1] in (['set'], ['unset'], ['remove-section'], ['rename-section']):]
        if removing and operands and operands[0].lower() in ('core', 'commit'):
            raise Refused('checks-skipped', 'this removes Git hook or signing settings')
        if operands and not reading and (len(operands) > 1 or removing):
            check_setting(operands[0], ' '.join(operands[1:]), removing)
    elif verb == 'commit' and branch() in PROTECTED and our_repository(where):
        raise Refused('protected-branch', 'this commits directly to ' + branch() + '. Make a branch: git switch -c feature/name')
    elif verb in ('add', 'stage'):
        names = operands
        if where and UNKNOWN not in ' '.join(rest):
            listed = query(where, 'git', 'add', '--dry-run', *[w for w in rest if w not in ('-p', '-i', '-e', '-v')]) or ''
            names = names + re.findall(r"^add '(.*)'$", listed, re.M)
        for path in names:
            if SECRET_FILE.search(os.path.basename(path.rstrip('/'))):
                raise Refused('secret-staged', path + ' looks like a secret file')
    elif verb in ('fetch', 'pull'):
        for ref in operands[1:]:
            if (ref.startswith('+') or {'-f', '--force'} & {o for o, _ in found}) and ':' in ref and protected_ref(ref.rsplit(':', 1)[1]):
                raise Refused('protected-branch', 'this overwrites a protected local branch')
    elif verb == 'update-ref' and operands and protected_ref(operands[0]) and our_repository(where):
        raise Refused('history-forced', 'this moves the protected branch ' + operands[0])
    elif verb in ('push', 'send-pack'):
        check_push(shell, found, operands, branch, where)
    if verb in ('switch', 'checkout'):
        made = [v for o, v in found if o in ('-b', '-B', '-c', '-C') or means(o, '--create', '--force-create', '--orphan')]
        if made or operands and '--' not in rest and where and query(where, 'git', 'rev-parse', '--verify', '--quiet', 'refs/heads/' + operands[0]):
            shell.branches[cwd] = (made or operands)[0]
    if verb == 'commit' or verb == 'stash' and operands[:1] in ([], ['push'], ['save']):
        shell.saved.add(cwd)
    elif where and cwd not in shell.saved and not (cwd + '/').startswith(SCRATCH):
        check_lost_work(verb, rest, found, operands, where)


def check_lost_work(verb, rest, found, operands, where):
    """Refuse only when something not saved elsewhere would really go."""
    given = {option for option, _ in found}
    def changed(*paths):
        listed = query(where, 'git', 'status', '--porcelain', '--untracked-files=no', *(['--', *paths] if paths else [])) or ''
        return [line for line in listed.splitlines() if paths and line[1:2] == 'M' or not paths]
    lost = ''
    if verb == 'reset' and '--hard' in given and changed():
        lost = 'uncommitted changes'
    elif verb == 'clean' and ('-f' in given or '--force' in given) and not given & {'-n', '--dry-run'}:
        lost = query(where, 'git', 'clean', '-n', *[w for w in rest if w not in ('-f', '--force', '-q')]) and 'files that Git does not track'
    elif verb in ('checkout', 'switch') and given & {'-f', '--force', '--discard-changes'} and changed():
        lost = 'uncommitted changes'
    elif verb in ('checkout', 'restore') and not given & {'-b', '-B'} and (verb == 'checkout' or '--staged' not in given and '-S' not in given
                                                                            or given & {'--worktree', '-W'}):
        after = rest[rest.index('--') + 1:] if '--' in rest else operands if verb == 'restore' else operands[
            bool(operands) and operands[0] != '.' and query(where, 'git', 'rev-parse', '--verify', '--quiet', operands[0] + '^{commit}') is not None:]
        if after and changed(*after):
            lost = 'uncommitted changes'
    elif verb == 'branch' and ('-D' in given or given & {'-d', '--delete'} and given & {'-f', '--force'}):
        for name in operands:
            held = query(where, 'git', 'for-each-ref', '--format=%(refname)', '--contains', name, 'refs/heads', 'refs/remotes') or ''
            if set(held.splitlines()) == {'refs/heads/' + name}:
                lost = 'commits that are only on ' + name
    elif verb == 'reflog' and operands[:1] == ['expire'] and any(o.startswith('--expire') for o in given) or verb == 'gc' and '--prune=now' in rest:
        lost = 'the history that could restore deleted commits'
    elif verb == 'stash' and operands[:1] in (['drop'], ['clear']) and query(where, 'git', 'stash', 'list'):
        lost = 'stashed changes'
    elif verb == 'worktree' and operands[:1] == ['remove'] and given & {'-f', '--force'}:
        lost = any(holds_work(os.path.join(where, path)) for path in operands[1:]) and 'uncommitted changes'
    if lost:
        raise Refused('work-destroyed', 'this loses ' + lost + '. Commit or stash them first')


def check_push(shell, found, operands, branch, where):
    def has(*names):
        return any(means(option, *names) for option, _ in found)
    if has('--mirror'):
        raise Refused('history-forced', 'a mirror push replaces every branch')
    remote, refs = ('origin', operands) if has('--repo') else (operands[0] if operands else 'origin', operands[1:])
    force = has('-f', '--force', '--force-with-lease') or any(ref.startswith('+') for ref in refs)
    targets = []
    for ref in refs:
        source, colon, target = ref.lstrip('+').partition(':')
        target = target if colon else source
        target = branch() if target in ('HEAD', '@') else target
        if has('-d', '--delete') or colon and not source:
            if protected_ref(target):
                raise Refused('history-forced', 'this deletes the protected branch ' + target)
            if not ref_merged(where, remote, target.removeprefix('refs/heads/')):
                raise Refused('work-destroyed', 'this deletes ' + target + ', which is not merged')
            continue
        targets.append((source or 'HEAD', target))
    if not refs and not has('--tags') and not force:
        targets = [('HEAD', branch())]
    if force and (has('--all', '--branches') or any(re.search(r'[*?\[]', target) for _, target in targets)):
        raise Refused('history-forced', 'a force push must name the branch it replaces')
    if has('--all', '--branches') and our_repository(where):
        raise Refused('protected-branch', 'this pushes every branch, protected ones too. Name your branch')
    if force and not refs:
        targets = [('HEAD', branch())]
        if not targets[0][1]:
            raise Refused('history-forced', 'a force push must name the branch it replaces')
    for source, target in targets:
        if target and protected_ref(target):
            if force:
                raise Refused('history-forced', 'this replaces the history of ' + target)
            if our_repository(where):
                raise Refused('protected-branch', 'this pushes directly to ' + target + '. Push a branch and open a pull request')
        elif force and where:
            authors = query(where, 'git', 'log', '--format=%ae', 'refs/remotes/%s/%s' % (remote, target.removeprefix('refs/heads/')), '--not', source) or ''
            if set(authors.split()) - {query(where, 'git', 'config', 'user.email')}:
                raise Refused('work-destroyed', 'this drops commits that someone else pushed to ' + target)


def ref_merged(where, remote, name):
    """A branch may be deleted once its work is somewhere else."""
    if not where or UNKNOWN in name:
        return False
    for base in ('develop', 'main', 'master'):
        if query(where, 'git', 'merge-base', '--is-ancestor', 'refs/remotes/%s/%s' % (remote, name), 'refs/remotes/%s/%s' % (remote, base)) is not None:
            return True
    return (query(where, 'gh', 'pr', 'list', '--head', name, '--state', 'merged', '--json', 'number', '--jq', 'length') or '0') != '0'


# --- rules: GitHub and GitLab ------------------------------------------------

ACCESS = re.compile(r'/(branches/[^/]+/protection|rulesets|collaborators|keys|secrets|hooks|environments|invitations'
                    r'|actions/permissions|installation|teams)(/|$)|^(orgs|user|admin)/.*(keys|secrets|members|memberships|hooks)')
GRAPH_ACCESS = re.compile(r'\b(\w*(BranchProtection|Ruleset|DeployKey|RepositoryInvitation)\w*|(delete|archive|transfer|update)Repository\b'
                          r'|updateEnvironment\w*|deleteEnvironment)\s*\(', re.I)
HUB_SHORT = {'set': 'bRoe', 'api': 'XfFHqtp', 'create': 'BHtbFlampRrT', 'new': 'BHtbFlampRrT', 'edit': 'BtbFmR', 'merge': 'bFtAR'}
HUB_LONG = ('--repo', '--base', '--head', '--label', '--title', '--body', '--body-file', '--method', '--raw-field', '--field', '--jq',
            '--assignee', '--milestone', '--project', '--reviewer', '--template', '--input', '--header', '--hostname', '--match-head-commit',
            '--subject', '--author-email', '--visibility', '--target-branch', '--source-branch', '--description', '--default-branch',
            '--add-label', '--remove-label', '--add-assignee', '--remove-assignee', '--add-reviewer', '--remove-reviewer', '--env', '--org')
READY = ('query($owner:String!,$name:String!,$pr:Int!){repository(owner:$owner,name:$name){pullRequest(number:$pr){'
         'state isDraft viewerDidAuthor authorAssociation author{__typename login} isCrossRepository baseRefName headRefName headRefOid mergeStateStatus isMergeQueueEnabled '
         'commits(last:1){nodes{commit{statusCheckRollup{contexts(first:100){nodes{'
         '... on CheckRun{name conclusion isRequired(pullRequestNumber:$pr)} '
         '... on StatusContext{context state isRequired(pullRequestNumber:$pr)}}}}}}}}}}')


def check_api(path, method, fields):
    path = re.sub(r'^(https?://[^/]+)?/*(api/v3/)?', '', path).split('?')[0].rstrip('/\'"')
    values = dict(w.split('=', 1) for w in fields if '=' in w)
    if method.upper() in ('GET', 'HEAD'):
        return
    if re.search(r'/pulls/[^/]+/merge$', path) or path.endswith('/merges') and protected_ref(values.get('base', 'main')):
        raise Refused('merge-unproven', 'merge with gh pr merge, which shows the required checks')
    if (match := re.search(r'/git/refs/(heads/.+)$', path)) and protected_ref(match[1]):
        raise Refused('history-forced', 'this moves or deletes the protected branch ' + match[1][6:])
    if '/contents/' in path and protected_ref(values.get('branch', 'main')):
        raise Refused('protected-branch', 'this commits directly to a protected branch')
    if ACCESS.search(path) or re.fullmatch(r'repos/[^/]+/[^/]+', path):
        raise Refused('access-changed', 'this changes access, credentials or protection: ' + path)


def check_hub(shell, tool, args, env):
    leading = [value for option, value in options(args, 'R', ('--repo', '--hostname')) if not option]
    kind = 'api' if leading[:1] == ['api'] else (leading[1:2] or [''])[0]
    found = list(options(args, HUB_SHORT.get(kind, 'R') if tool == 'gh' else 'Rbsldatm', HUB_LONG))
    words = [value for option, value in found if not option]
    def last(*names):
        return next((value for option, value in reversed(found) if option in names), '')
    given = {option for option, _ in found}
    if len(words) < 2 or '--help' in given or '-h' in given:
        return
    repo = last('-R', '--repo') or env.get('GH_REPO', os.environ.get('GH_REPO', ''))
    where = shell.cwd if shell.cwd and os.path.isdir(shell.cwd) else None
    group, verb = words[:2]
    if group == 'api':
        check_hub_api(words[1], found, given, last)
    elif group in ('pr', 'mr') and verb in ('create', 'new', 'edit', 'update'):
        check_promotion(shell, tool, verb, words, last, found, repo, where)
    elif group == 'pr' and verb == 'merge':
        check_merge(words, given, last('--match-head-commit'), repo, where)
    elif group == 'variable' and SWITCH.search('='.join([words[2] if words[2:] else '', last('--body', '-b')])):
        raise Refused('production-write', 'this turns public money figures on')
    elif (group in ('secret', 'ssh-key', 'gpg-key') and verb not in ('list', 'ls') or group == 'auth' and verb in ('login', 'logout', 'refresh')
          or group == 'ruleset' and verb not in ('list', 'ls', 'view', 'check')
          or group == 'repo' and (verb in ('delete', 'archive', 'unarchive', 'rename', 'transfer')
                                  or verb == 'deploy-key' and words[2:3] != ['list']
                                  or verb == 'edit' and given & {'--visibility', '--default-branch'})):
        raise Refused('access-changed', 'this changes access, credentials or the repository itself')


def check_hub_api(path, found, given, last):
    fields = [value for option, value in found if option in ('-f', '-F', '--field', '--raw-field')]
    if path != 'graphql':
        check_api(path, last('-X', '--method') or ('POST' if fields or '--input' in given else 'GET'), fields)
        return
    text = ' '.join(fields)
    if not re.search(r'\bmutation\b', text):
        return
    if re.search(r'\bmergePullRequest\s*\(', text):
        raise Refused('merge-unproven', 'merge with gh pr merge, which shows the required checks')
    if re.search(r'\b(mergeBranch|createCommitOnBranch|updateRefs?|deleteRef)\s*\(', text):
        raise Refused('protected-branch', 'this changes a branch without a pull request')
    if GRAPH_ACCESS.search(text):
        raise Refused('access-changed', 'this changes access, credentials or protection')


def check_promotion(shell, tool, verb, words, last, found, repo, where):
    base = last('--base', '-B') if tool == 'gh' else last('--target-branch', '-b')
    head = (last('--head', '-H') if tool == 'gh' else last('--source-branch', '-s')).rpartition(':')[2]
    create = verb in ('create', 'new')
    if not create and not base or any('hotfix-direct-to-main' in v.split(',') for o, v in found if o in ('--label', '-l')):
        return
    here = shell.branches.get(shell.cwd) or where and query(where, 'git', 'symbolic-ref', '--quiet', '--short', 'HEAD') or ''
    if not base and tool == 'gh':
        base = where and query(where, 'git', 'config', '--get', 'branch.%s.gh-merge-base' % (head or here)) or query(
            where, 'gh', 'repo', 'view', *([repo] if repo else []), '--json', 'defaultBranchRef', '--jq', '.defaultBranchRef.name')
    elif not base:
        answer = query(where, 'glab', *(['-R', repo] if repo else []), 'repo', 'view', '--output', 'json') or ''
        base = (re.search(r'"default_branch"\s*:\s*"([^"]+)"', answer) or ['', ''])[1]
    if base not in MAIN_ROLE:
        return
    if not create:
        head = query(where, 'gh', 'pr', 'view', *words[2:3], *(['--repo', repo] if repo else []), '--json', 'headRefName', '--jq', '.headRefName')
    if (head or here) and not PROMOTABLE.match(head or here):
        raise Refused('promotion-source', '%s goes to %s through develop. Use develop as the base' % (head or here, base))


def outsider(pull, owner, where):
    """Neither a teammate nor an app the repository's owner owns. GitHub calls every app's association NONE."""
    author = pull.get('author') or {}
    if author.get('__typename') == 'Bot':
        return (query(where, 'gh', 'api', 'apps/' + author['login'], '--jq', '.owner.login') or '').lower() != owner.lower()
    return pull.get('authorAssociation') not in ('OWNER', 'MEMBER', 'COLLABORATOR')


def check_merge(words, given, pin, repo, where):
    """An open pull request from the team, at the head you checked, with its required checks passed."""
    if '--admin' in given:
        raise Refused('merge-unproven', '--admin merges past the required checks')
    if '--disable-auto' in given:
        return
    url = query(where, 'gh', 'pr', 'view', *words[2:3], *(['--repo', repo] if repo else []), '--json', 'url', '--jq', '.url') or ''
    match = re.search(r'github\.com/([^/]+)/([^/]+)/pull/(\d+)', url)
    answer = match and query(where, 'gh', 'api', 'graphql', '-f', 'query=' + READY, '-f', 'owner=' + match[1], '-f', 'name=' + match[2], '-F', 'pr=' + match[3])
    try:
        pull = json.loads(answer or '')['data']['repository']['pullRequest']
        checks = ((pull['commits']['nodes'][0]['commit']['statusCheckRollup'] or {}).get('contexts') or {}).get('nodes') or []
    except (ValueError, KeyError, TypeError, IndexError):
        raise Refused('merge-unproven', 'GitHub did not say whether the checks passed. Try again') from None
    if pull['baseRefName'] in MAIN_ROLE and (not PROMOTABLE.match(pull['headRefName']) or pull['isCrossRepository']):
        raise Refused('promotion-source', '%s goes to %s through develop' % (pull['headRefName'], pull['baseRefName']))
    required = [check for check in checks if check.get('isRequired')]
    results = {check.get('name') or check.get('context'): (check.get('conclusion') or check.get('state') or 'PENDING')
               for check in required or checks}
    waits = '--auto' in given or pull.get('isMergeQueueEnabled')  # GitHub merges later, when the checks pass.
    bad = [name for name, result in results.items() if result not in ('SUCCESS', 'NEUTRAL', 'SKIPPED')
           and not (waits and result in ('PENDING', 'EXPECTED', 'QUEUED', 'IN_PROGRESS'))]
    problem = ('it is not open' if pull['state'] != 'OPEN' else 'it is a draft' if pull['isDraft']
               else 'it comes from a fork or from outside the team'
               if not pull['viewerDidAuthor'] and (pull['isCrossRepository'] or outsider(pull, match[1], where))
               else 'not green: ' + ', '.join(bad[:5]) if bad else 'no check has run on it' if not checks
               else 'GitHub says ' + pull['mergeStateStatus'].lower() + ', so a required check or rule is not met'
               if not waits and pull['mergeStateStatus'] not in ('CLEAN', 'HAS_HOOKS', 'UNSTABLE')
               else 'name the head you checked: --match-head-commit ' + pull['headRefOid'] if pin.lower() != pull['headRefOid'] else '')
    if problem:
        raise Refused('merge-unproven', problem)


# --- entry points ------------------------------------------------------------

# Used only when a command cannot be read at all, for example an unclosed quote.
PLAIN_TEXT = (
    ('data-destroyed', r'(^|[;&|]\s*)(sudo\s+)?rm\s+-\w*[rR]\w*\s+(-\S+\s+)*(/|~|\$HOME|\.)/?\*?(\s|;|$)|\baws\s+s3\s+(rm|mv)\s+s3:'),
    ('history-forced', r'\bgit\b[^;|&\n]*\bpush\b(?=[^;|&\n]*(\s-f\b|--force|\s\+))[^;|&\n]*\b(main|master|develop|staging)\b'),
    ('checks-skipped', r'\bgit\b[^;|&\n]*\b(commit|push|merge|rebase)\b[^;|&\n]*--no-verify\b'),
    ('merge-unproven', r'\bgh\b[^;|&\n]*\bpr\b[^;|&\n]*\bmerge\b[^;|&\n]*--admin\b'),
    ('secret-staged', r'\bgit\b[^;|&\n]*\badd\b[^;|&\n]*(\.env\b|\.pem\b|id_rsa|credentials\.json)'))


def check_text(command, cwd):
    try:
        Shell(cwd).code(command)
    except Refused:
        raise
    except Exception:  # A fault in this file must never lock a session.
        for rule, pattern in PLAIN_TEXT:
            if re.search(pattern, command):
                raise Refused(rule, 'this command could not be read, and it looks like this rule') from None


def waived(command, cwd):
    """The owner's allow-list: one pattern per line, for a command that stands alone."""
    top = query(cwd, 'git', 'rev-parse', '--show-toplevel')
    for folder in filter(None, (top, HOME)):
        try:
            with open(os.path.join(folder, ALLOW_LIST), encoding='utf-8') as lines:
                patterns = [line.strip() for line in lines if line.strip() and not line.startswith('#')]
        except OSError:
            continue
        if any(re.search(pattern, command) for pattern in patterns) and not re.search(r'[;&|`\n]|\$\(', command):
            return True
    return False


def check_edit(tool, given, path):
    check_write(path)
    before = ''
    if os.path.isfile(path):
        with open(path, encoding='utf-8', errors='replace') as source:
            before = source.read()
    after = str(given.get('content') or given.get('new_source') or before)
    for edit in given.get('edits') or [given]:
        if edit.get('old_string'):
            after = after.replace(edit['old_string'], edit.get('new_string', ''), -1 if edit.get('replace_all') else 1)
    check_switch(path, before, after)


def tool_call(raw):
    event = json.loads(raw)
    given, tool = event.get('tool_input') or {}, event.get('tool_name')
    cwd = event.get('cwd') or os.getcwd()
    path, command = given.get('file_path') or given.get('path') or given.get('notebook_path'), given.get('command')
    if tool in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit') and path:
        check_edit(tool, given, os.path.normpath(os.path.join(cwd, os.path.expanduser(path))))
    elif isinstance(command, str):
        try:
            check_text(command, cwd)
        except Refused as refused:
            if refused.rule not in OWNER_MAY_WAIVE or not waived(command, cwd):
                raise


def commit_message(path):
    with open(path, encoding='utf-8', errors='surrogateescape') as source:
        lines = source.readlines()
    kept = [line for line in lines if not re.match(r'\s*Co-Authored-By\s*:|.*Generated (with|by) .*(Claude|Codex|Copilot)', line, re.I)]
    if kept != lines:
        with open(path, 'w', encoding='utf-8', errors='surrogateescape') as target:
            target.writelines(kept)
        print('note: removed attribution lines from the commit message.', file=sys.stderr)
    branch = query(None, 'git', 'symbolic-ref', '--quiet', '--short', 'HEAD')
    if branch in PROTECTED and our_repository('.'):
        raise Refused('protected-branch', 'this commits directly to ' + branch + '. Make a branch: git switch -c feature/name')


def pre_push(updates):
    for line in updates.splitlines():
        fields = line.split()
        if len(fields) == 4 and protected_ref(fields[2]) and set(fields[3]) != {'0'}:
            if set(fields[1]) == {'0'}:
                raise Refused('history-forced', 'this deletes the protected branch ' + fields[2])
            raise Refused('protected-branch', 'this pushes directly to ' + fields[2] + '. Push a branch and open a pull request')


def main(argv):
    try:
        if argv[:1] == ['commit-msg']:
            commit_message(argv[1])
        elif argv[:1] == ['pre-push']:
            pre_push(sys.stdin.read())
        else:
            tool_call(sys.stdin.read())
    except Refused as refused:
        print('Refused (%s): %s.' % (refused.rule, refused), file=sys.stderr)
        return 2
    except Exception as fault:  # Say so and let the action through.
        print('note: the guard could not check this: ' + type(fault).__name__, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
