#!/usr/bin/env python3
"""Positive read-only classifier used by the task mutation guard.

Exit 0 when every simple command in argv[1] is a known read with read-safe
arguments. Exit 3 (veto) when a known verb is used in a way that writes or runs
a program (e.g. `rg --pre`, `sort -o`, `env CMD`); the gate then treats the command as a mutation, so neither the
regex safelist nor a designing gate can admit it. Exit 4 (unproven) for a
compound command (`;` `&&` `||` `|`) not proven read-only, or a guarded verb fed
an unquoted expansion: the first-word safelist must not admit it, since `cat f;
bash evil.sh` starts with a read. Exit 1 otherwise (unknown). This is an allowlist: anything it does not
recognise is "not proven read-only" and the gate falls back to its normal
behaviour. It never authorizes a mutation; it only spares a read the cost of
a task gate (siege#1051, #1057; electinfo#348).
"""
import hashlib
import importlib.util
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
sys.dont_write_bytecode = True

# Bare read verbs whose arguments cannot make them write.
PLAIN = {
    "ls", "cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "which", "type",
    "stat", "du", "df", "ps", "pgrep", "echo", "pwd", "id", "whoami",
    "uname", "cut", "tr", "diff", "cmp", "comm", "sha256sum", "sha1sum",
    "md5sum", "od", "nl", "tac", "rev", "column", "true", "false", "test", "[", "sleep",
    "readlink", "realpath", "basename", "dirname", "seq", "expr", "strings",
    "hexdump", "getent", "free", "uptime", "lsof", "nproc", "findmnt", "lsblk", "dig", "host",
    "nslookup", "cd", "shasum",
}
# Verbs whose options can write or run programs: their arguments must reach the
# per-tool check exactly as bash will see them, so no unquoted expansion.
GUARDED = {"sed", "find", "sort", "uniq", "jq", "yq", "date", "rg", "git", "gh", "kubectl", "docker", "curl",
           "timeout", "nice", "time", "base64", "command", "awk", "/usr/bin/awk"}
SHELL_WORDS = {"do", "done", "then", "else", "fi", "!", "{", "}", "while", "until", "if", "elif"}
GIT_READ = {"log", "show", "diff", "status", "rev-parse", "rev-list", "ls-files", "ls-remote",
            "ls-tree", "describe", "blame", "grep", "cat-file", "for-each-ref", "merge-base",
            "shortlog", "show-ref", "name-rev", "count-objects", "whatchanged", "check-ref-format"}
REMOTE_WRITE = {"add", "set-url", "rename", "remove", "rm", "set-head", "set-branches", "prune", "update"}
GH_READ_VERBS = {"view", "list", "checks", "diff", "status"}
KUBECTL_READ = {"get", "describe", "logs", "top", "explain", "version", "api-resources", "api-versions",
                "cluster-info", "events"}
DOCKER_READ = {"ps", "images", "logs", "inspect", "version", "info", "top", "port", "history"}
# Management-command form (`docker image ls`): the object, then one of its read
# verbs. Every other verb under these objects writes or runs something (#1116).
DOCKER_MGMT_READ = {
    "image": {"ls", "list", "inspect", "history"},
    "container": {"ls", "list", "ps", "inspect", "logs", "top", "port"},
    "volume": {"ls", "list", "inspect"},
    "network": {"ls", "list", "inspect"},
}
SAFE_REDIRECT = re.compile(r"^(?:[12]?>{1,2}/dev/null|2>&1|>&2|1>&2)$")


def long_opt(a, *names):
    """True when `a` is any unambiguous prefix (3+ chars) of one of `names`,
    with or without =VALUE: getopt_long accepts abbreviations."""
    if not a.startswith("--"):
        return False
    n = a.split("=", 1)[0]
    return len(n) >= 3 and any(full.startswith(n) for full in names)


def short_has(a, letters, takes_arg=""):
    """True when `a` is a short-option cluster containing any of `letters`.
    Scanning stops at a letter in `takes_arg`: the rest of the cluster is that
    option's argument (`date -Iseconds` is -I with "seconds", not -s; #1071)."""
    if not (a.startswith("-") and not a.startswith("--") and len(a) > 1):
        return False
    for c in a[1:]:
        if c in letters:
            return True
        if c in takes_arg:
            return False
    return False


def hash_object_writes(args):
    """`git hash-object` writes only with -w/--write. -t takes an argument, so
    `-tw` sets the type to "w" and does not write, while `-wt blob` does (#1079)."""
    return any(long_opt(a, "--write") or short_has(a, "w", "t") for a in args)


def date_sets(args):
    """`date -s X`, `date --set=X`, or a bare MMDDhhmm operand sets the clock (#1087);
    only +FORMAT operands and the values of -d/-r/-f read."""
    takes = {"-d", "--date", "-r", "--reference", "-f", "--file"}
    i = 0
    while i < len(args):
        a = args[i]
        if long_opt(a, "--set") or short_has(a, "s", "dfIr"):
            return True
        if a in takes:
            i += 2
            continue
        if not a.startswith(("-", "+")):
            return True
        i += 1
    return False


def printf_unsafe(args):
    """printf -v NAME assigns a shell variable (`printf -v PATH /x; ls` changes
    what runs next); %n writes through an argument (#1087)."""
    return any(a.startswith("-v") for a in args[:1]) or any("%n" in a for a in args)


def base64_ok(args):
    """Both Darwin and GNU forms are readers only when output stays on stdout.

    Darwin -i takes an input path; GNU -i ignores garbage. Treating it as a
    value option conservatively is safe on both, unlike Darwin's -o output.
    Unknown switches are not certified, including future output options.
    """
    flags = {"-d", "-D", "--decode", "--ignore-garbage", "-h", "--help", "--version"}
    values = {"-i", "--input", "-b", "--break", "-w", "--wrap"}
    i, operands, ended = 0, 0, False
    while i < len(args):
        a = args[i]
        if ended or not a.startswith("-") or a == "-":
            operands += 1
        elif a == "--":
            ended = True
        elif a in flags:
            pass
        elif a.partition("=")[0] in values:
            if "=" not in a:
                i += 1
                if i >= len(args):
                    return False
        elif len(a) > 2 and a[:2] in {"-i", "-b", "-w"}:
            pass
        else:
            return False
        i += 1
    return operands <= 1


def git_file_effects(words):
    """Direct archive/dry-apply effects, within the existing trusted Git config boundary.

    Custom archive formats can run commands. Certify only built-in tar, with
    unambiguous default format inference; unknown selections stay guarded.
    """
    if not words or words[0] != 'git':
        return None
    i = 1
    while i < len(words):
        if words[i] == '-C':
            if i + 1 >= len(words):
                return None
            i += 2
        elif words[i].startswith('-C') and len(words[i]) > 2 or words[i] in {'--no-pager', '--no-optional-locks'}:
            i += 1
        else:
            break
    if i >= len(words) or words[i] not in {'archive', 'apply'}:
        return None
    sub, args = words[i], words[i + 1:]
    if sub == 'apply':
        dry, literal, i = False, False, 0
        modes = {'--check', '--stat', '--numstat', '--summary'}
        flags = modes | {'-R', '--reverse', '--recount', '--inaccurate-eof',
                         '--ignore-space-change', '--ignore-whitespace', '--allow-empty', '-z', '-v', '--verbose'}
        values = {'-p', '-C', '--directory', '--include', '--exclude'}
        while i < len(args):
            a = args[i]
            if literal or not a.startswith('-') or a == '-':
                pass  # patch inputs are reads, including stdin
            elif a == '--':
                literal = True
            elif a in flags:
                dry |= a in modes
            elif a in values:
                i += 1
                if i >= len(args):
                    return None
            elif a.startswith(('-p', '-C')) and a[2:].isdigit():
                pass
            elif a.partition('=')[0] in {'--directory', '--include', '--exclude'} and '=' in a:
                pass
            else:
                return None  # --apply, auxiliary outputs and unknown options are not readers
            i += 1
        return {'kind': 'apply-check', 'read_only': True, 'output': None} if dry else None
    error = {'error': 'Unproven git archive shape; use one explicit -o/--output and built-in --format=tar, without remote/helper options'}
    if args in (['--list'], ['-l']):
        return {'kind': 'archive', 'read_only': True, 'output': None}
    output, fmt, literal, operands, i = None, None, False, [], 0
    while i < len(args):
        a = args[i]
        if literal or not a.startswith('-'):
            operands.append(a)
        elif a == '--':
            literal = True
        elif a in {'-v', '--verbose', '--worktree-attributes'}:
            pass
        else:
            flag, equal, value = a.partition('=')
            if a.startswith('-o') and not a.startswith('--') and len(a) > 2:
                flag, value = '-o', a[2:]
            elif flag in {'-o', '--output', '--format', '--prefix'}:
                if not equal:
                    i += 1
                    if i >= len(args):
                        return error
                    value = args[i]
            else:
                return error
            if flag in {'-o', '--output'}:
                if output is not None or not value:
                    return error
                output = value
            elif flag == '--format':
                if fmt is not None or value != 'tar':
                    return error
                fmt = value
        i += 1
    if not operands or not operands[0]:
        return error
    if fmt is None and output is not None:
        name = output.rsplit('/', 1)[-1]
        if '.' in name and (name.count('.') != 1 or not name.endswith('.tar')):
            return error  # a configured format can match a longer filename suffix
    return {'kind': 'archive', 'read_only': output is None, 'output': output}


def git_option_fields(args, short_values="", long_values=(), short_optional="", long_optional=()):
    """Yield options separately from operands, preserving value boundaries."""
    i = 0
    while i < len(args):
        word = args[i]
        i += 1
        if word == "--":
            for operand in args[i:]:
                yield "", operand
            break
        if word.startswith("--"):
            option, equal, value = word.partition("=")
            # An exact optional-attached option wins over its longer,
            # required-value sibling. Ambiguity cannot establish that the
            # next argument is data and may be skipped.
            name = option.lower()
            separate_value = (name in long_values or
                              long_opt(name, *long_values) and not long_opt(name, *long_optional))
            if not equal and separate_value and i < len(args):
                value = args[i]
                i += 1
            yield option, value
        elif word.startswith("-") and len(word) > 1:
            for index, letter in enumerate(word[1:], 2):
                if letter in short_optional:
                    yield "-" + letter, word[index:]
                    break
                if letter in short_values:
                    value = word[index:]
                    if not value and i < len(args):
                        value = args[i]
                        i += 1
                    yield "-" + letter, value
                    break
                yield "-" + letter, ""
        else:
            yield "", word


def git_fetch_fields(args, *, pull=False):
    values = ("--depth", "--deepen", "--shallow-since", "--shallow-exclude", "--upload-pack",
              "--server-option", "--filter", "--negotiation-tip", "--refmap",
              "--submodule-prefix", "--recurse-submodules-default")
    optional = ("--recurse-submodules",)
    if pull:
        return git_option_fields(args, "osX", values + ("--strategy", "--strategy-option", "--cleanup"),
                                 short_optional="rSj", long_optional=optional + ("--jobs",))
    return git_option_fields(args, "jo", values + ("--jobs",), long_optional=optional)


def fetch_uses_stdin(args):
    return any(long_opt(option, "--stdin") for option, _ in git_fetch_fields(args))


def git_ok(args):
    # The version flag is global, repository-independent, and has no worktree
    # effects. Classify the exact form before repository-target resolution so
    # agents can inspect Git in a task directory before a checkout exists.
    if args == ["--version"]:
        return True
    effect = git_file_effects(["git"] + args)
    if effect is not None:
        return effect.get("read_only", False)
    i = 0
    while i < len(args):
        if args[i] == "--no-optional-locks":
            i += 1  # Inert global flag; does not select a target or run helpers.
        elif args[i] == "-C" and i + 1 < len(args):
            i += 2
        else:
            break
    if i >= len(args) or args[i].startswith("-"):
        return False
    sub, rest = args[i], args[i + 1:]
    # Options that run a program or write a file, for any subcommand.
    if any(long_opt(a, "--upload-pack", "--receive-pack", "--exec", "--open-files-in-pager", "--output",
                    "--ext-diff", "--textconv", "--help") for a in rest):
        return False   # --ext-diff runs the configured diff program; --help can launch a pager or browser
    if sub == "grep" and any(short_has(a, "O", "efABCm") for a in rest):
        return False   # -O<prog> runs <prog> on the matches
    if sub in {"ls-remote", "fetch"} and any(short_has(a, "u", "jo") for a in rest):
        return False   # -u <cmd> is --upload-pack
    if sub in {"log", "diff", "show"} and any(short_has(a, "o", "nSGLUMCB") for a in rest):
        return False
    if sub == "reflog":
        return not any(a in {"expire", "delete", "drop", "write"} for a in rest)
    if sub == "diff-files":
        # Plumbing defaults do not enable external diff/textconv. Certify only
        # the native worktree cleanliness probe, not common-diff-options.
        # Quiet alone is NOT a helper veto: trusted external helpers can still
        # execute when enabled. Keep the option vetoes above and exact grammar.
        return rest == ["--quiet"]
    if sub in GIT_READ:
        return True
    if sub == "fsck":
        flags = {'--full', '--strict', '--connectivity-only', '--no-dangling', '--dangling',
                 '--no-reflogs', '--reflogs', '--unreachable', '--cache', '--root', '--tags',
                 '--name-objects', '--progress', '--no-progress', '--verbose', '-v'}
        return all(a in flags or a and not a.startswith('-') for a in rest)
    if sub == "bundle":
        if rest[:1] == ['list-heads']:
            return len(rest) >= 2 and all(x and not x.startswith('-') for x in rest[1:])
        if rest[:1] == ['verify']:
            tail = rest[1:]
            if tail[:1] in (['-q'], ['--quiet']):
                tail = tail[1:]
            return len(tail) == 1 and bool(tail[0]) and not tail[0].startswith('-')
        return False
    if sub == "hash-object":   # computes object names; only -w writes into the object store
        return not hash_object_writes(rest)
    if sub == "fetch":   # remote-tracking refs only: no refspec that names a local ref
        return not fetch_uses_stdin(rest) and all(":" not in a and not a.startswith("+") for a in rest)
    if sub == "branch":
        return all(a in {"-a", "-r", "-v", "-vv", "--list", "--show-current", "--contains", "--merged",
                         "--no-merged", "--all", "--remotes"} or not a.startswith("-") and rest and rest[0] in
                   {"--list", "--contains", "--merged", "--no-merged"} for a in rest)
    if sub == "symbolic-ref":
        operands, options = [], True
        for arg in rest:
            if options and arg == "--":
                options = False
            elif options and arg in {"-q", "--quiet", "--short", "--recurse", "--no-recurse"}:
                continue
            else:
                operands.append(arg)
        return len(operands) == 1 and bool(operands[0]) and not operands[0].startswith("-")
    if sub == "remote":
        # `git remote [-v]`, `git remote [-v] show|get-url ...`. A leading -v does
        # not make what follows a listing: `git remote -v add|set-url ...` writes (#1087).
        r = [a for a in rest if a not in {"-v", "--verbose"}]
        return not r or (r[0] in {"show", "get-url"} and not any(a in REMOTE_WRITE for a in r))
    if sub == "worktree":
        return rest[:1] == ["list"]
    if sub == "tag":
        # List mode only, and no creating/signing/deleting option anywhere:
        # `git tag --list -a x` is not a listing (#1087).
        return (not rest or rest[0] in {"-l", "--list", "--contains"}) and not any(
            long_opt(a, "--annotate", "--sign", "--local-user", "--force", "--delete", "--message", "--file",
                     "--edit", "--create-reflog") or short_has(a, "asufdmFe", "n") for a in rest)
    if sub == "config":
        return bool(rest) and rest[0] in {"--get", "--get-all", "--list", "-l", "--get-regexp"} and not any(
            long_opt(a, "--add", "--unset", "--unset-all", "--replace-all", "--rename-section", "--remove-section",
                     "--edit") or a == "-e" for a in rest)
    if sub == "stash":
        return rest[:1] in (["list"], ["show"])
    return False


KUBECTL_VALUE_FLAGS = {"-n", "--namespace", "--context", "--cluster", "--user", "-s", "--server", "--kubeconfig",
                       "--token", "--as", "--as-group", "--request-timeout", "--certificate-authority",
                       "--client-certificate", "--client-key", "--tls-server-name", "-v", "--v"}
KUBECTL_BOOL_FLAGS = {"--insecure-skip-tls-verify", "-A", "--all-namespaces"}


def kubectl_ok(args):
    """The subcommand is the first word that is not a global option or its value:
    in `kubectl -n get delete pod x`, `get` is the namespace and kubectl runs
    `delete` (#1089). An unknown option before the subcommand is not proven."""
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--") and "=" in a:
            i += 1
        elif a in KUBECTL_VALUE_FLAGS:
            i += 2
        elif a in KUBECTL_BOOL_FLAGS:
            i += 1
        elif a.startswith("-"):
            return False
        else:
            break
    rest = args[i:]
    return bool(rest) and (rest[0] in KUBECTL_READ or rest[:2] in (["config", "view"], ["config", "get-contexts"],
                                                                   ["config", "current-context"]))


def ss_kills(args):
    # -K kills sockets (#1089); -D/--diag=FILE writes raw socket data to FILE (#1092 review).
    return any(long_opt(a, "--kill", "--diag") or short_has(a, "KD", "fAFN") for a in args)


def gh_api_rest_read(args):
    """Prove one body-free REST GET, consuming pflag option values/clusters.

    GH defaults to GET without fields; explicit GET is equivalent here.
    Field/input flags remain outside this proof even when GET is requested.
    https://cli.github.com/manual/gh_api
    """
    endpoint, method, i, help_requested = None, None, 0, False
    values = {"--method", "--header", "--hostname", "--jq", "--template", "--preview", "--cache"}
    flags = {"--include", "--paginate", "--silent", "--slurp", "--verbose", "--help"}
    while i < len(args):
        arg = args[i]
        if arg.startswith("--"):
            name, equal, value = arg.partition("=")
            if name in flags and not equal:
                help_requested |= name == "--help"
                i += 1
                continue
            if name not in values:
                return False
            if not equal:
                i += 1
                if i >= len(args):
                    return False
                value = args[i]
            if name == "--method":
                if method is not None or value != "GET":
                    return False
                method = value
        elif arg.startswith("-"):
            cluster = arg[1:]
            if not cluster:
                return False
            while cluster:
                flag, cluster = cluster[0], cluster[1:]
                if flag in "ish":
                    help_requested |= flag == "h"
                    continue
                if flag not in "XHqtp":
                    return False
                value = cluster
                if not value:
                    i += 1
                    if i >= len(args):
                        return False
                    value = args[i]
                elif value.startswith("="):
                    value = value[1:]
                if flag == "X":
                    if method is not None or value != "GET":
                        return False
                    method = value
                break  # The rest of a short cluster is this flag's value.
        else:
            if endpoint is not None:
                return False
            endpoint = arg
        i += 1
    if not endpoint:
        return help_requested
    try:
        path = urlsplit(endpoint).path.strip("/")
    except ValueError:
        return False
    return path not in {"graphql", "api/graphql"}


def gh_ok(args):
    if any(long_opt(a, "--web") or short_has(a, "w", "HpqtRJLSB") for a in args[1:]):
        return False   # --web/-w launches a browser (#1089)
    # Project schema/membership reads do not extend other resource verbs.
    if args[:2] in (["project", "field-list"], ["project", "item-list"]):
        return not any(long_opt(a, "--hostname") for a in args[2:])
    if len(args) >= 2 and args[0] in {"pr", "issue", "run", "repo", "release", "workflow", "label", "project", "search"}:
        return args[1] in GH_READ_VERBS or args[0] == "search" or args[:2] == ["run", "watch"]
    if args[:2] == ["api", "graphql"]:
        from task_actions import github_graphql
        try:
            return github_graphql(["gh"] + args).get("kind") == "query"
        except (ValueError, TypeError, KeyError):
            return False
    if args[:1] == ["api"]:
        return gh_api_rest_read(args[1:])
    return args[:2] in (["auth", "status"],)


def sed_substitution_ok(args):
    """One slash-delimited stdin substitution, never a script/file program."""
    index, seen = 0, set()
    while index < len(args) and args[index] in {'-E', '-r', '-n'}:
        option = args[index]
        if option in seen or option in {'-E', '-r'} and seen & {'-E', '-r'}:
            return False
        seen.add(option)
        index += 1
    if len(args) != index + 1:
        return False  # No file operands, late options or extra expressions.
    script = args[index]
    if not script.startswith('s/') or len(script) > 4096 or any(c in script for c in '\n\r\0;'):
        return False
    index, delimiters = 2, 0
    while index < len(script):
        if script[index] == '\\':
            index += 2  # A backslash escapes exactly one following character.
            continue
        if script[index] == '/':
            delimiters += 1
            if delimiters == 2:
                # GNU sed's e flag executes and w writes; neither is a reader.
                # https://www.gnu.org/software/sed/manual/sed.html
                return script[index + 1:] in {'', 'g', 'p', 'gp', 'pg'}
        index += 1
    return False


def sed_ok(args):
    # Preserve exactly `sed -n Np [FILE]`, including rejection of late -i.
    if len(args) >= 2 and args[0] == '-n' and re.fullmatch(r"[0-9]+(,[0-9$]+)?p", args[1]) is not None:
        rest = args[2:]
        # Multiple literal input files are still reads; do not confuse them
        # with late options or script operands.
        return not any(a.startswith('-') for a in rest)
    return sed_substitution_ok(args)


def find_ok(args):
    bad = {"-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprint0", "-fprintf", "-fls"}
    return not any(a in bad for a in args)


def awk_ok(args):
    """Parse only inline record-copy / stdout-print rules, never general awk.

    Each rule is an optional /regex/ followed by a nonempty brace block. Statements copy $0 to ordinary
    lowercase scalars or print fields, NR/NF and previously copied scalars.
    A record-count predicate alone is the ordinary implicit-print filter.
    Only a one-character field separator is accepted as an option. No call,
    special-variable assignment, external program or output target is parsed.
    """
    if args and args[0] == '-F':
        if len(args) < 3 or len(args[1]) != 1:
            return False
        args = args[2:]
    elif args and args[0].startswith('-F'):
        if len(args[0]) != 3:
            return False
        args = args[1:]
    if not args or not args[0] or len(args[0]) > 8192:
        return False
    for operand in args[1:]:
        if (not operand or operand.startswith('-') and operand != '-'
                or re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', operand)
                or operand.startswith(('/inet/', '/inet4/', '/inet6/'))):
            return False
    program, tokens, i = args[0], [], 0
    predicate = r'(?:NR|FNR|NF)\s*(?:<=|>=|==|!=|<|>)\s*[0-9]{1,9}'
    if re.fullmatch(predicate, program.strip()):
        return True
    while i < len(program):
        char = program[i]
        if char in ' \t':
            i += 1
        elif char == '/':
            start = i
            i += 1
            while i < len(program) and program[i] != '/':
                if program[i] in '\r\n':
                    return False
                if program[i] == '\\':
                    i += 1
                    if i == len(program) or program[i] in '\r\n':
                        return False
                i += 1
            if i == len(program):
                return False
            i += 1
            tokens.append(program[start:i])
        elif char == '$':
            field = re.match(r'\$[0-9]{1,4}(?![0-9])', program[i:])
            if field is None:
                return False
            tokens.append(field[0])
            i += len(field[0])
        elif char in '{}=,;':
            tokens.append(char)
            i += 1
        else:
            name = re.match(r'[A-Za-z_][A-Za-z0-9_]*', program[i:])
            if name is None:
                return False
            tokens.append(name[0])
            i += len(name[0])
    forbidden = {'print', 'printf', 'system', 'getline', 'close', 'fflush', 'next',
                 'nextfile', 'delete', 'function', 'return', 'break', 'continue',
                 'while', 'for', 'if', 'else', 'do', 'exit', 'length', 'substr',
                 'index', 'match', 'split', 'sub', 'gsub', 'sprintf', 'tolower',
                 'toupper', 'atan2', 'cos', 'sin', 'exp', 'log', 'sqrt', 'int',
                 'rand', 'srand'}
    assigned, printed, i = set(), False, 0

    def printable(token):
        return token in assigned | {'NR', 'FNR', 'NF'} or re.fullmatch(r'\$[0-9]{1,4}', token) is not None

    while i < len(tokens):
        if tokens[i].startswith('/'):
            i += 1
        if i == len(tokens) or tokens[i] != '{':
            return False
        i += 1
        statements = 0
        while i < len(tokens) and tokens[i] != '}':
            if tokens[i] == 'print':
                i += 1
                if i == len(tokens):
                    return False
                if tokens[i] not in {';', '}'}:
                    if not printable(tokens[i]):
                        return False
                    i += 1
                    while i < len(tokens) and tokens[i] == ',':
                        i += 1
                        if i == len(tokens) or not printable(tokens[i]):
                            return False
                        i += 1
                printed = True
            else:
                name = tokens[i]
                if (not re.fullmatch(r'[a-z][a-z0-9_]*', name) or name in forbidden
                        or tokens[i + 1:i + 3] != ['=', '$0']):
                    return False
                assigned.add(name)
                i += 3
            statements += 1
            if i < len(tokens) and tokens[i] == ';':
                i += 1
            elif i == len(tokens) or tokens[i] != '}':
                return False
        if not statements or i == len(tokens):
            return False
        i += 1
        if i < len(tokens) and tokens[i] == ';':
            i += 1
    return printed


def simple_ok(words):
    while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
        return False   # an env prefix can change what a tool does; not proven read-only
    if not words:
        return True
    w, args = words[0], words[1:]
    if w in SHELL_WORDS:
        return simple_ok(args)
    if w == "for":   # for NAME in WORDS  (the loop body is a later simple command)
        return True
    if w in {"timeout", "nice", "time"}:
        # Only `timeout DURATION CMD...`, `nice CMD...`, `time CMD...`: no wrapper
        # options, and the wrapped command is checked exactly as given.
        rest = args
        if w == "timeout":
            if not rest or re.fullmatch(r"[0-9.]+[smhd]?", rest[0]) is None:
                return False
            rest = rest[1:]
        if not rest or rest[0].startswith("-"):
            return False
        return simple_ok(rest)
    if w == "command":
        # Lookup only: do not unwrap a command executor or broaden option grammar.
        return (len(args) >= 2 and args[0] in {"-v", "-V"}
                and all(name and not name.startswith("-") for name in args[1:]))
    if w in PLAIN:
        return True
    if w == "curl":
        # curlrc is disabled only when -q is first (curl.se/docs/manpage.html).
        # Prove this exact transfer-free diagnostic, never other curl effects.
        return args == ["-q", "--version"]
    if w == "base64":
        return base64_ok(args)
    if w == "printf":
        return not printf_unsafe(args)
    if w == "sort":
        return not any(long_opt(a, "--output", "--compress-program") or short_has(a, "o", "kStT") for a in args)
    if w == "uniq":
        return len([a for a in args if not a.startswith("-")]) <= 1   # a second operand is an output file
    if w == "jq":
        flags = {"-r", "-c", "-e", "-s", "-S", "-M", "-C", "-j", "-a", "--raw-output", "--compact-output",
                 "--exit-status", "--slurp", "--sort-keys", "--monochrome-output", "--color-output", "--join-output"}
        opts = [a for a in args if a.startswith("-")]
        return all(o in flags for o in opts) and len([a for a in args if not a.startswith("-")]) <= 2
    if w == "yq":
        return not any(long_opt(a, "--inplace", "--split-exp") or short_has(a, "is", "poI") for a in args)
    if w == "date":
        return not date_sets(args)
    if w == "rg":
        return not any(long_opt(a, "--pre", "--pre-glob") for a in args)   # --pre CMD runs CMD per file
    if w == "sed":
        return sed_ok(args)
    if w == "find":
        return find_ok(args)
    if w in {"awk", "/usr/bin/awk"}:
        return awk_ok(args)
    if w == "git":
        return git_ok(args)
    if w == "gh":
        return gh_ok(args)
    if w == "kubectl":
        return kubectl_ok(args)
    if w == "ss":
        return not ss_kills(args)
    if w == "docker":
        if args == ["buildx", "version"]:
            return True
        if len(args) >= 2 and args[0] in DOCKER_MGMT_READ:
            return args[1] in DOCKER_MGMT_READ[args[0]]
        return bool(args) and args[0] in DOCKER_READ
    return False   # env/printenv are not admitted: they print credentials into the transcript


EXPANDS = set("$_{(@*#?!-0123456789'") | set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")


def segment_expansions(command, *, strict_globs=False):
    """Split `command` at unquoted ; & | ( ) and newlines and return, for each
    simple command, (text, expansions): what bash will expand into extra or
    option-shaped words. That is `$` starting a real expansion outside single
    quotes (word splitting / ${X:--delete} / $'..'; a bare `$` before `"` or at a
    word's end is literal), an unquoted glob character that starts a word or sits
    in a word whose first character is `-` (only then can it produce an option:
    `*` matching `-delete`, `--pre*=x` matching `--pre=x`; #1087), and brace
    expansion in unquoted text. Quoted text is literal, so `--jq '{a,b}'` and
    `contents/f.py?ref=x` are not expansions."""
    segs, cur, bare, found, q, i, word_start = [], [], [], set(), None, 0, True
    fresh, dash = True, False   # no content in the current word yet; word starts with "-"

    def close():
        if re.search(r"\{[^{}\s]*(,|\.\.)[^{}\s]*\}", "".join(bare)):
            found.add("{")
        segs.append(("".join(cur), set(found)))

    def content(ch):
        nonlocal fresh, dash
        if fresh:
            fresh, dash = False, ch == "-"

    while i < len(command):
        c = command[i]
        nxt = command[i + 1] if i + 1 < len(command) else ""
        if q is None and c in ";&|()\n":
            close()
            cur, bare, found, word_start, fresh, dash = [], [], set(), True, True, False
            i += 1
            continue
        cur.append(c)
        if q == "'":
            if c == "'":
                q = None
            else:
                content(c)
            bare.append("x")
            word_start = False
        elif q == '"':
            if c == "\\":
                cur.append(nxt)
                content(nxt)
                i += 1
            elif c == '"':
                q = None
            else:
                content(c)
                if c == "$" and nxt in EXPANDS and nxt != "'":
                    found.add("$")
            bare.append("x")
            word_start = False
        else:
            if c == "\\":
                cur.append(nxt)
                content(nxt)
                i += 1
                bare.append("x")
                word_start = False
            elif c in "'\"":
                q = c
                bare.append("x")
                word_start = False
            elif c in " \t<>":
                bare.append(c)
                word_start, fresh, dash = True, True, False
            else:
                content(c)
                if c == "$" and (nxt in EXPANDS or nxt == '"'):   # $"…" is a locale string: bash drops the $
                    found.add("$")
                elif c in "*?[" and (strict_globs or word_start or dash):
                    found.add(c)
                bare.append(c)
                word_start = False
        i += 1
    close()
    return segs


def lead_verbs(text):
    """The verb a simple command runs, plus the one a wrapper runs."""
    try:
        words = shlex.split(text)
    except ValueError:
        return {"?"}
    words = [w for w in words if w not in SHELL_WORDS]
    out = set()
    while words:
        out.add(words[0])
        if words[0] in {"timeout", "nice", "time"}:
            words = words[2:] if words[0] == "timeout" else words[1:]
            continue
        break
    return out


# Verbs only the legacy regex safelist admits, with the options that make them
# write or run a program. The classifier never proves these read-only; it only
# vetoes the unsafe forms so the safelist cannot admit them.
VETO_ONLY = {"env", "file", "tree", "xxd", "ag", "ack"}


def veto_only_unsafe(w, args):
    if w == "env":
        return bool(args)   # env OPTS / env NAME=V CMD runs a program
    if w == "file":
        return any(long_opt(a, "--compile") or short_has(a, "C", "mfFeP") for a in args)
    if w == "tree":
        return any(short_has(a, "o", "LPI") for a in args)   # -o FILE writes FILE
    if w == "xxd":
        return any(short_has(a, "r", "cglos") for a in args)   # -r, -revert: patch a file back
    if w in {"ag", "ack"}:
        return any(long_opt(a, "--pager") for a in args)   # --pager CMD runs CMD
    return False




def finite_github_list(command):
    """Return concrete commands for the bounded repo-list loop.

    One loop, literal owner/repo words, one gh pr/issue list and exactly one
    repository variable operand. No arbitrary expansion, shell pipeline or
    command substitution enters this proof.
    """
    slug = r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*'
    match = re.fullmatch(r'\s*for (r|repo|repository|repo_slug) in (' + slug
                         + r'(?:[ \t]+' + slug + r'){0,63})[ \t]*(?:;|\n)\s*do\s+(gh (?:pr|issue) list[ \t]+[^\r\n]+?)[ \t]*(?:;|\n)\s*done\s*', command)
    if match is None:
        return None
    name, repositories, body = match.groups()
    variable = r'\$(?:' + re.escape(name) + r'|\{' + re.escape(name) + r'\})'
    repo_argument = re.compile(r'(?<!\S)(--repo|-R)[ \t]+(?:"' + variable
                               + r'"|' + variable + r')(?=\s|$)')
    if len(list(repo_argument.finditer(body))) != 1:
        return None
    # Replacing only the repository argument retains quoting and all other
    # syntax for the ordinary classifier. Reject compound command bodies and
    # additional expansion, including any shell continuation or heredoc.
    concrete = []
    for repository in repositories.split():
        candidate = repo_argument.sub(lambda value: value[1] + ' ' + repository, body)
        segments = segment_expansions(candidate)
        if (len(segments) != 1 or segments[0][1] or re.search(r'\$\(|`|<\(|>\(|<<|[<>]', candidate)
                or main(candidate) != 0):
            return None
        concrete.append(candidate)
    return concrete


def readonly_script_commands(path, digest):
    """Read, hash and parse one own-session script snapshot as literal argv.

    The snapshot is never passed to a shell. Each executable and its options
    must satisfy the existing read-only grammar. The execution entrypoint
    repeats this validation after hook inspection, so replacement of a file
    between the two accesses cannot introduce a new program.
    """
    from task_actions import shell_tokens
    workspace = os.environ.get('CRAFT_AGENT_WORKSPACE')
    if not workspace or not os.path.isabs(workspace) or not re.fullmatch(r'[a-f0-9]{64}', digest):
        raise ValueError('read-only script requires a host-bound workspace and exact SHA-256')
    spec = importlib.util.spec_from_file_location('script_session_resolver', Path(__file__).with_name('resolve-think-gate.py'))
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    root = resolver.own_session_data_root(workspace)
    candidate = Path(path)
    if (not root or not candidate.is_absolute() or str(candidate) != os.path.abspath(path)
            or str(candidate.resolve()) != str(candidate)
            or not candidate.is_relative_to(root)):
        raise ValueError('read-only script must be an exact regular file in the owning session data directory')
    fd = os.open(candidate, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
            raise ValueError('read-only script must be a bounded singly linked regular file')
        data = stream.read(65537)
    if len(data) > 65536 or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('read-only script SHA-256 mismatch')
    commands = []
    for line in data.decode('utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        for command in finite_github_list(line) or [line]:
            tokens = shell_tokens(command)
            if not tokens or any(operator or globs for _, operator, globs in tokens):
                raise ValueError('script lines must contain one literal read command or a bounded repo-list loop')
            words = [word for word, _, _ in tokens]
            if (words[0] in SHELL_WORDS | {'for', 'cd', 'command', 'sleep'} or not simple_ok(words)
                    or main(command) != 0):
                raise ValueError('script command is outside the read-only argv grammar')
            commands.append(words)
            if len(commands) > 100:
                raise ValueError('read-only script exceeds 100 commands')
    if not commands:
        raise ValueError('read-only script contains no verified read commands')
    return commands


def readonly_script_invocation(command):
    """The installed helper only, never a general Python -c/script exemption."""
    if re.search(r'[$`<>&|;\\\r\n]', command):
        return False
    try:
        words = shlex.split(command)
        if (len(words) != 6 or words[0] not in {'python3', '/usr/bin/python3'}
                or words[1] != str(Path(__file__).resolve())
                or words[2] != '--run-script' or words[4] != '--sha256'):
            return False
        readonly_script_commands(words[3], words[5])
        return True
    except (OSError, ValueError, ImportError, RuntimeError):
        return False


def main(command):
    if not command.strip():
        return 1
    if command.lstrip().startswith(("python3 ", "/usr/bin/python3 ")) and readonly_script_invocation(command):
        return 0
    if command.lstrip().startswith("for ") and finite_github_list(command) is not None:
        return 0
    if re.search(r"\$\(|`|<\(|>\(|<<", command):
        return 1
    # A verb whose options can write must not receive anything bash will expand
    # into an option: $VAR / ${X:--delete} / $'..' / a glob matching `-delete` /
    # brace expansion. Not provable either way, so "unproven" (4), never 0.
    segments = segment_expansions(command)
    for text, exp in segments:
        if exp and lead_verbs(text) & (GUARDED | VETO_ONLY | {"?"}):
            return 4
    if any(lead_verbs(text) & {"awk", "/usr/bin/awk"} for text, _ in segments):
        # A glob may also become an awk NAME=VALUE assignment, not just an option.
        for text, exp in segment_expansions(command, strict_globs=True):
            if exp and lead_verbs(text) & {"awk", "/usr/bin/awk"}:
                return 4
    if "\n" in command.strip("\n") or "\r" in command:
        return 1   # multi-line commands are not proven read-only (siege#1057 safelist policy)
    try:
        # A newline separates commands in bash; it must here too (#349 re-review:
        # `ls<newline>bash evil.sh` was proven read-only by its first line).
        lex = shlex.shlex(command, posix=True, punctuation_chars=";&|<>\n")
        lex.whitespace = " \t\r"   # keep newlines as tokens, not whitespace
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        return 1
    words = []
    compound = False
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t and set(t) <= set(";\n"):
            t = ";"   # any run of ; and newlines separates commands
        if t in {";", "&&", "||", "|", "&", ";;"}:
            if t == "&":
                return 1   # backgrounding is not investigation
            compound = True
            if not simple_ok(words):
                return compound_verdict(verdict(words), True)
            words = []
        elif set(t) <= set("<>&|"):
            # Redirection operator: the operator plus its target must be a safe sink.
            target = tokens[i + 1] if i + 1 < len(tokens) else ""
            joined = (words.pop() if words and words[-1] in {"1", "2"} else "") + t + target
            if t == "<" and target:   # reading a file is fine
                i += 2
                continue
            if not SAFE_REDIRECT.match(joined):
                return 1
            i += 2
            continue
        elif "\n" in t:
            return 1   # a newline inside a word (quoting or a \ continuation): not proven
        else:
            words.append(t)
        i += 1
    return 0 if simple_ok(words) else compound_verdict(verdict(words), compound)


def compound_verdict(rc, compound):
    return 4 if rc == 1 and compound else rc


def verdict(words):
    """3 when the failing simple command carries an option known to write or run
    a program; else 1 (merely not proven). Unproven is not a mutation: a known
    verb outside the allowlist (`git hash-object`) must not be blocked harder
    than an unknown one."""
    return 3 if unsafe([x for x in words if x not in SHELL_WORDS]) else 1


def unsafe(words):
    if not words:
        return False
    w, args = words[0], words[1:]
    if w in {"timeout", "nice", "time"}:
        rest = args[1:] if w == "timeout" else args
        return unsafe(rest)
    if w in VETO_ONLY:
        return veto_only_unsafe(w, args)
    if w == "rg":
        return any(long_opt(a, "--pre", "--pre-glob") for a in args)
    if w == "sort":
        return any(long_opt(a, "--output", "--compress-program") or short_has(a, "o", "kStT") for a in args)
    if w == "yq":
        return any(long_opt(a, "--inplace", "--split-exp") or short_has(a, "is", "poI") for a in args)
    if w == "date":
        return date_sets(args)
    if w == "base64":
        return not base64_ok(args)
    if w == "printf":
        return printf_unsafe(args)
    if w == "ss":
        return ss_kills(args)
    if w == "sed":
        return any(long_opt(a, "--in-place") or short_has(a, "i", "efl") for a in args)
    if w == "find":
        return not find_ok(args)
    if w == "uniq":
        return len([a for a in args if not a.startswith("-")]) > 1
    if w == "git":
        if any(long_opt(a, "--upload-pack", "--receive-pack", "--exec", "--open-files-in-pager", "--output")
               for a in args):
            return True
        i = 0
        while i < len(args) and args[i] in {"-C", "-c"}:
            i += 2
        sub = next((a for a in args[i:] if not a.startswith("-")), "")
        rest = args[args.index(sub) + 1:] if sub in args else []
        if any(long_opt(a, "--ext-diff", "--textconv", "--help") for a in args):
            return True
        if sub == "remote" and any(a in REMOTE_WRITE for a in rest):
            return True   # `git remote -v add|set-url ...` (#1087)
        if sub == "tag" and (any(long_opt(a, "--annotate", "--sign", "--local-user", "--force", "--delete",
                                          "--message", "--file", "--edit", "--create-reflog")
                                 or short_has(a, "asufdmFe", "n") for a in rest)
                             or (rest and not rest[0].startswith("-"))):
            return True   # creating, signing or deleting a tag, or `git tag NAME`
        if sub == "config" and any(long_opt(a, "--add", "--unset", "--unset-all", "--replace-all", "--rename-section",
                                            "--remove-section", "--edit") or a == "-e" for a in rest):
            return True
        return (sub == "grep" and any(short_has(a, "O", "efABCm") for a in args)
                or sub == "fetch" and fetch_uses_stdin(rest)
                or sub in {"ls-remote", "fetch"} and any(short_has(a, "u", "jo") for a in args)
                or sub == "hash-object" and hash_object_writes(args))
    if w == "gh" and any(long_opt(a, "--web") or short_has(a, "w", "HpqtRJLSB") for a in args[1:]):
        return True   # --web/-w launches a browser (#1089)
    if w == "gh" and args[:1] == ["api"]:
        return not gh_api_rest_read(args[1:])
    return False


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == '--run-script' and sys.argv[3] == '--sha256':
        try:
            commands = readonly_script_commands(sys.argv[2], sys.argv[4])
            deadline = time.monotonic() + 120
            for command in commands:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ValueError('read-only script exceeded its execution budget')
                subprocess.run(command, check=True, timeout=min(remaining, 60))
        except (OSError, ValueError, ImportError, RuntimeError, subprocess.SubprocessError) as error:
            print(f'read-only script refused: {error}', file=sys.stderr)
            sys.exit(2)
        sys.exit(0)
    sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else ""))
