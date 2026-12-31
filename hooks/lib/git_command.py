#!/usr/bin/env python3
"""Bounded literal Git normalization for operation policy, never execution.

Reuse the action parser's shell token boundary, resolve -C and -c once, and
read aliases without running them. Unknown global options, dynamic wrappers and
shell aliases are unresolved operations, not authorization from a task gate.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys

# Read-only guards must not mutate their installed package when importing.
sys.dont_write_bytecode = True

from task_actions import UnknownShape, shell_tokens, released_read_verdict, action as classify_action
from branch_source import check as check_branch_source, task_release_source
from task_actions import child_helper_removal

PROTECTED = {"main", "master", "develop", "dev", "development", "staging", "next", "integration"}
BUILTINS = set("add am annotate apply archive bisect blame branch bundle cat-file check-attr check-ignore check-mailmap check-ref-format checkout checkout-index cherry cherry-pick clean clone column commit config count-objects credential describe diff diff-files diff-index diff-tree difftool fast-export fast-import fetch filter-branch fmt-merge-msg for-each-ref format-patch fsck gc get-tar-commit-id grep hash-object help index-pack init instaweb interpret-trailers log ls-files ls-remote ls-tree mailinfo mailsplit maintenance merge merge-base merge-file merge-index merge-one-file merge-tree mergetool mktag mktree multi-pack-index mv name-rev notes pack-objects pack-redundant pack-refs patch-id prune prune-packed pull push range-diff read-tree rebase reflog remote repack replace request-pull rerere reset restore rev-list rev-parse revert rm send-email send-pack shortlog show show-branch show-index show-ref sparse-checkout stage stash status stripspace submodule subtree switch symbolic-ref tag unpack-file unpack-objects update-index update-ref update-server-info var verify-commit verify-pack verify-tag version whatchanged worktree write-tree".split())
SAFE_ENV = {"CCP_TASK_ID", "LANG", "LC_ALL", "LC_CTYPE", "GIT_PAGER", "PAGER", "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS"}


class UnresolvedLiteralDispatch(UnknownShape):
    """A known executable wrapper is not a proof of absent Git code."""


class UnknownGitSubcommand(UnknownShape):
    """No Git builtin or configured alias has this name."""


class MetadataUnreadable(UnknownShape):
    """A fixed read-only Git query failed: unresolved, not a violation."""


class PolicyViolation(UnknownShape):
    """A positively identified violation, never relaxed for unbound sessions."""


# Unbound-session fallback (#1913). Only shapes whose every Git invocation is
# still visible to a plain shell lexer may be relaxed. Indirection keeps the
# strict path: anything able to hide or redirect a Git operation.
_INDIRECTION = {"eval", "exec", "source", ".", "pushd", "popd", "env", "xargs", "sudo", "command",
                "builtin", "nohup", "time", "timeout", "watch", "flock", "nice", "parallel", "find"}
_SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "ash", "fish"}
_KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "for", "in", "!",
             "{", "}", "(", ")", "case", "esac"}
_OPERATORS = {";", "&&", "||", "|", "&", "(", ")", ";;", "|&"}
_RISKY_ASSIGNMENT = re.compile(r"^(?:GIT_[A-Z0-9_]*|(?:LD|DYLD)_[A-Z0-9_]*|PATH|CDPATH|HOME|BASH_ENV|BASHOPTS|SHELLOPTS|ENV|ZDOTDIR|XDG_CONFIG_HOME|PAGER|EDITOR|VISUAL)=")
_BRANCH_WRITERS = {"branch", "switch", "checkout", "worktree", "update-ref", "symbolic-ref", "reset",
                   "merge", "rebase", "cherry-pick", "revert", "am", "pull", "commit", "stash"}
_COMMIT_MESSAGE_OPTIONS = {"-F", "--file", "-C", "-c", "--reuse-message", "--reedit-message",
                           "--fixup", "--squash", "-t", "--template"}


_PLAIN_SUBSTITUTION = re.compile(r"\s*(?:cat|printf|echo|date|basename|dirname|pwd|head|tail|wc)(?:\s[^$`;&|<>()\\]*)?\s*")


def _hidden_shell_code(command):
    """Shell features a token lexer cannot see through.

    Comments (an unquoted # at word start), heredocs, process substitution and
    any command substitution other than a plain text reader such as
    "$(cat msg.txt)". Mid-word # and quoted text are data, as in Bash.
    """
    quote, i, word_start = "", 0, True
    while i < len(command):
        c = command[i]
        if quote == "'":
            if c == "'":
                quote = ""
            i += 1
            continue
        if c == "\\":
            if command[i + 1:i + 2] in {"\n", "\r"}:
                return True  # Line continuation splices words the lexer splits.
            i += 2
            word_start = False
            continue
        if c == "`":
            return True
        if c == "$" and command[i + 1:i + 2] == "(":
            depth, j = 1, i + 2
            while j < len(command) and depth:
                depth += {"(": 1, ")": -1}.get(command[j], 0)
                j += 1
            if depth or not _PLAIN_SUBSTITUTION.fullmatch(command[i + 2:j - 1]):
                return True
            i, word_start = j, False
            continue
        if quote == '"':
            if c == '"':
                quote = ""
            i += 1
            continue
        if c in "\"'":
            quote, word_start = c, False
            i += 1
            continue
        if c == "#" and word_start:
            return True
        if c in "<>" and command[i + 1:i + 2] in {"(", "<"} and command[i:i + 2] != "<>":
            return True
        word_start = c.isspace() or c in ";&|()<>"
        i += 1
    return bool(quote)


def _lexed(command):
    # shlex returns punctuation as plain strings even when the shell quoted
    # it. Such data cannot be interpreted as a connector or redirection.
    tokens = shell_tokens(command, inspection_expansions=True)
    if any(not operator and word and set(word) <= set(";&|()<>\n")
           for word, operator, _ in tokens):
        raise UnknownShape("quoted punctuation is an operand")
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    return [";" if word == "\n" or set(word) == {"\n"} else word for word in lexer]


def _redirect(word):
    return bool(word) and set(word) <= set("<>&") and word not in {"&", "&&"}


def _wrapped_git_candidate(words, cwd):
    """A word named git needs a subcommand before it is executable evidence."""
    args = words[1:]
    globals_with_values = ("--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source")
    for option, value in _policy_options(args, "Cc", globals_with_values):
        if _expanding(option) or _expanding(value):
            return True  # An expanded verb or global selector cannot establish scope.
        if not option:
            sub = value
            break
    else:
        return False
    if sub in BUILTINS:
        return True
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", sub):
        return False
    if cwd is None:
        return True  # Alias metadata cannot be checked in an unresolved cwd.
    try:
        return prefix(words, cwd) is not None
    except UnknownGitSubcommand:
        return False
    except UnknownShape:
        return True  # A configured executable alias or unresolved target stays strict.


def _wrapped_git_write(words, cwd):
    """An opaque executable with Git argv cannot certify a mutation's target."""
    for index, word in enumerate(words[1:], 1):
        suffix = words[index:]
        if (os.path.basename(word) == "git" and released_read_verdict(shlex.join(suffix)) != 0
                and _wrapped_git_candidate(suffix, cwd)):
            # Known readers can legitimately take literal Git arguments as data.
            return released_read_verdict(shlex.join(words)) != 0
    return False


def _git_calls(tokens, cwd):
    """Literal Git calls with their effective cwd, or None when any is hidden."""
    if any(word and set(word) <= set(";&|()<>") and word not in _OPERATORS
           and not _redirect(word) for word in tokens):
        return None  # A merged punctuation token is not a proved word boundary.
    calls, cur, start = [], cwd, True
    i = 0
    while i < len(tokens):
        word = tokens[i]
        if _redirect(word):
            i += 2  # The redirection target is data; the command continues.
            continue
        if word in _OPERATORS or set(word) <= set("|;()") and word:
            start = True
            i += 1
            continue
        if not start:
            i += 1
            continue
        if word in _KEYWORDS:
            i += 1
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
            if _RISKY_ASSIGNMENT.match(word):
                return None
            i += 1
            continue
        start = False
        base = os.path.basename(word)
        if "$" in word or "`" in word or base in _INDIRECTION or base in _SHELLS or base.startswith("git-"):
            return None
        if base in {"export", "readonly", "unset"}:
            end = i + 1
            while end < len(tokens) and tokens[end] not in _OPERATORS:
                end += 1
            names = [arg.partition("=")[0] for arg in tokens[i + 1:end]]
            if not all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
                       and not _RISKY_ASSIGNMENT.match(name + "=") for name in names):
                return None
            i = end
            continue
        if base in {"declare", "typeset", "set", "local", "alias", "unalias"}:
            return None
        if base == "cd":
            # Only a straight && chain makes a successful cd a prerequisite
            # for the later Git call in the same shell.
            if any(t in _OPERATORS - {"&&"} or t in _KEYWORDS
                   or (t != "&&" and t and set(t) <= set(";&|()")) for t in tokens):
                return None
            target = tokens[i + 1] if i + 1 < len(tokens) else "~"
            if (target.startswith(("-", "~")) or ".." in target.split("/")
                    or tokens[i + 2:i + 3] not in ([], ["&&"])
                    or os.environ.get("CDPATH") and not target.startswith(("/", "./"))):
                return None
            if cur is None or _expanding(target):
                cur = None  # Unknown directory: only non-writing calls may relax.
            else:
                cur = os.path.normpath(os.path.join(cur, os.path.expanduser(target)))
            i += 2
            continue
        if base != "git":
            end = i + 1
            while end < len(tokens) and tokens[end] not in _OPERATORS:
                end += 1
            if _wrapped_git_write(tokens[i:end], cur):
                return None
            i += 1
            continue
        j, target = i + 1, cur
        while j < len(tokens) and tokens[j].startswith("-"):
            option = tokens[j]
            if option.startswith("-C") and (len(option) > 2 or j + 1 < len(tokens)):
                value = option[2:] or tokens[j + 1]
                if _expanding(value) or target is None:
                    target = None  # Unknown repository: only non-writing calls may relax.
                else:
                    target = os.path.realpath(os.path.join(target, value))
                j += 2 if option == "-C" else 1
                continue
            if option not in {"--no-pager", "--paginate", "--no-optional-locks"}:
                return None
            j += 1
        if j >= len(tokens) or "$" in tokens[j] or tokens[j] not in BUILTINS:
            return None  # Hidden or alias subcommand.
        args = []
        k = j + 1
        while k < len(tokens) and tokens[k] not in _OPERATORS:
            if _redirect(tokens[k]):
                k += 2  # Skip the target; later words are still this call's args.
                continue
            args.append(tokens[k])
            k += 1
        calls.append({"sub": tokens[j], "args": args, "cwd": target})
        i = k
    return calls


def _protected_checkout(cwd):
    if cwd is None:
        return True  # An unknown target cannot show an unprotected branch.
    if not os.path.isdir(cwd):
        return True  # A target that cannot be inspected is not shown safe.
    try:
        return inspect_git(cwd, "symbolic-ref", "--quiet", "--short", "HEAD") in PROTECTED
    except UnknownShape:
        return True  # Unknown branch state cannot relax the policy.


def _commit_messages(args):
    """Literal -m values, or None when another message source is involved."""
    values, i = [], 0
    while i < len(args):
        word = args[i]
        if word in {"-m", "--message"} and i + 1 < len(args):
            values.append(args[i + 1]); i += 2; continue
        if word.startswith("--message="):
            values.append(word.split("=", 1)[1])
        elif word.startswith("-m") and len(word) > 2 and not word.startswith("--"):
            values.append(word[2:])
        elif word.split("=", 1)[0] in _COMMIT_MESSAGE_OPTIONS:
            return None
        elif re.match(r"-[A-Za-z]", word) and not word.startswith("--"):
            # Short clusters: the first message-taking flag consumes the rest.
            for index, flag in enumerate(word[1:], start=2):
                if flag in "FCct":
                    return None
                if flag == "m":
                    rest = word[index:]
                    if rest:
                        values.append(rest)
                    elif i + 1 < len(args):
                        values.append(args[i + 1]); i += 1
                    break
        i += 1
    return values


# Subcommands whose expanded operands are only paths or read selectors; a glob
# such as `git add *.py` there cannot change refs, hooks or configuration.
_PATH_OPERAND_SUBCOMMANDS = {"add", "status", "diff", "log", "show", "ls-files", "grep", "blame",
                             "rev-parse", "describe", "shortlog", "ls-tree", "cat-file", "check-ignore"}


def _expanding(word):
    """A word Bash may still rewrite: parameters, braces, globs, escapes."""
    return any(char in word for char in "$`{}*?[\\")


_PROGRAM_OPTIONS = ("--open-files-in-pager", "--output", "--ext-diff", "--textconv",
                    "--exec", "--upload-pack", "--receive-pack")
_DESTRUCTIVE_OPTIONS = ("--no-verify", "--no-gpg-sign", "--mirror", "--delete", "--all",
                        "--force", "--force-with-lease", "--force-if-includes")


def _long_option(word, names):
    """True when word names one of these long options, abbreviated or not."""
    name = word.split("=", 1)[0].lower()
    return name.startswith("--") and len(name) >= 3 and any(full.startswith(name) for full in names)


def _non_message_args(args):
    """Arguments other than -m/--message values, which are data."""
    out, i = [], 0
    while i < len(args):
        word = args[i]
        if word in {"-m", "--message"}:
            i += 2
            continue
        if not (word.startswith("--message=") or (word.startswith("-m") and not word.startswith("--"))):
            out.append(word)
        i += 1
    return out


def unbound_relaxable(command, cwd, policy):
    """Whether an unparseable command may proceed for a session with no Task.

    The answer is True only when a plain shell lexer sees every Git call and
    none of them is a violation this policy would identify: a commit on a
    protected checkout, branch creation or rewrite, a ticketless literal
    message, or a destructive marker. Anything hidden stays strict.
    """
    if _hidden_shell_code(command) or "$'" in command or '$"' in command:
        return False  # ANSI-C and locale quoting can spell any word.
    try:
        tokens = _lexed(command)
    except (UnknownShape, ValueError):
        return False
    calls = _git_calls(tokens, cwd)
    if calls is None:
        return False
    for call in calls:
        sub, args = call["sub"], call["args"]
        # Options and refspecs Bash would still rewrite (a variable such as
        # F=--force, braces, globs) cannot be checked as text. Message values
        # remain data, so `-m "$MSG"` is unresolved rather than hidden.
        # Options that run a program or write a file are never read-only.
        # Git accepts any unique prefix of a long option, so match prefixes.
        if any(_long_option(word, _PROGRAM_OPTIONS) or re.fullmatch(r"-[A-Za-z]*O.*", word)
               for word in args):
            return False
        if sub not in _PATH_OPERAND_SUBCOMMANDS and any(_expanding(word) for word in _non_message_args(args)):
            return False
        if policy == "branch":
            if sub in _BRANCH_WRITERS - {"commit"} and sub not in {"stash"}:
                return False  # Creation/topology is proved only by the typed path.
            if sub == "commit" and _protected_checkout(call["cwd"]):
                return False
        elif policy == "destructive":
            if destructive_reason({"args": [sub, *args], "config": []}):
                return False
            lowered = [word.lower() for word in args]
            if any(_long_option(word, _DESTRUCTIVE_OPTIONS) or word.startswith("--force")
                   or "hookspath" in word or "gpgsign" in word
                   for word in lowered):
                return False
            if sub in {"commit", "push", "merge", "rebase"} and any(
                    re.fullmatch(r"-[A-Za-z]*[nf][A-Za-z]*", word) for word in args):
                return False
            if sub == "push" and any(word.startswith("+") or ":+" in word or word.startswith(":")
                                     for word in args):
                return False
        elif policy == "ticket" and sub == "commit":
            messages = _commit_messages(args)
            if messages is None:
                return False  # File/reuse sources need the typed provenance proof.
            literal = [value for value in messages if "$" not in value and "`" not in value]
            if messages and len(literal) == len(messages):
                if not ticket_reference("\n\n".join(literal)):
                    return False
    return True


def task_unbound(command):
    """No Task selected for this action (#1913): parse failures may allow."""
    import contextlib
    import importlib.util
    import io
    from pathlib import Path
    workspace = os.environ.get("CRAFT_AGENT_WORKSPACE") or str(Path(__file__).resolve().parents[2])
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            spec = importlib.util.spec_from_file_location(
                "git_task_presence", Path(__file__).with_name("resolve-think-gate.py"))
            resolver = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(resolver)
            return resolver.session_task_unbound(workspace, command)
    except Exception:
        return False  # Unknown Task presence keeps the strict path.


def inspect_git(cwd, *args, config=()):
    """Only fixed read-only Git queries; candidate executable/aliases never run."""
    result = subprocess.run(["git", "-C", cwd, *config, *args], text=True,
                            capture_output=True, timeout=3, check=False)
    if result.returncode not in (0, 1):
        raise MetadataUnreadable("Git repository metadata could not be read")
    return result.stdout.strip() if result.returncode == 0 else ""


def literal_prefix(words, *, strict=False, allow_env_options=False):
    """Unwrap only the existing literal assignment/command/env boundary."""
    args = list(words)
    environment = []
    while args and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", args[0]):
        environment.append(args.pop(0).split("=", 1)[0])
    child = child_helper_removal(args)
    if child is not None:
        return child[0], environment
    if args and os.path.basename(args[0]) in {"command", "env"}:
        wrapper = os.path.basename(args.pop(0))
        if wrapper == "command" and args[:1] == ["--"]:
            args.pop(0)
        if wrapper == "command" and allow_env_options and args[:1] == ["-p"]:
            args.pop(0)
        if wrapper == "env" and allow_env_options:
            while args and args[0].startswith("-"):
                option = args.pop(0)
                if option in {"-i", "--ignore-environment"}:
                    continue
                if option in {"-u", "--unset"} and args:
                    args.pop(0)
                    continue
                if option.startswith("--unset="):
                    continue
                args.insert(0, option)
                break
        while args and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", args[0]):
            environment.append(args.pop(0).split("=", 1)[0])
        if args and args[0].startswith("-") and (strict or any(os.path.basename(a) == "git" for a in args)):
            error = UnresolvedLiteralDispatch if strict else UnknownShape
            raise error("environment wrapper options are unresolved")
    return args, environment


def prefix(words, cwd):
    """Resolve literal executable/global options, preserving command -c aliases."""
    original = list(words)
    while original and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", original[0]):
        original.pop(0)
    child = child_helper_removal(original)
    removals = child[1] if child is not None else ()
    args, environment = literal_prefix(words)
    if not args or os.path.basename(args[0]) != "git":
        if args and os.path.basename(args[0]) in {"sudo", "exec", "nice", "timeout"} and any(os.path.basename(a) == "git" for a in args[1:]):
            raise UnknownShape("Git executable wrapper is unresolved")
        return None
    if any(key not in SAFE_ENV for key in environment):
        raise UnknownShape("environment-dependent Git targeting is unresolved")
    args.pop(0)
    config = []
    while args and args[0].startswith("-"):
        option = args.pop(0)
        if option in {"-C", "-c"}:
            if not args:
                raise UnknownShape("Git global option is missing its value")
            value = args.pop(0)
        elif option.startswith(("-C", "-c")) and len(option) > 2:
            value, option = option[2:], option[:2]
        elif option in {"--no-pager", "--paginate", "--no-optional-locks"}:
            continue
        elif option in {"--version", "-v", "--help", "-h"} and not args:
            return {"cwd": cwd, "args": ["version"], "config": config}
        else:
            raise UnknownShape("unsupported Git global option: " + option)
        if option == "-C":
            if value:
                cwd = os.path.realpath(os.path.join(cwd, value))
        else:
            if not re.match(r"^[A-Za-z][A-Za-z0-9.-]*(?:=.*)?$", value):
                raise UnknownShape("invalid literal Git configuration")
            key = value.partition("=")[0].lower()
            safe_keys = {"user.name", "user.email", "core.abbrev", "core.quotepath", "log.date",
                         "diff.algorithm", "diff.renames", "commit.gpgsign", "core.hookspath"}
            if key not in safe_keys and not key.startswith(("color.", "advice.", "alias.")):
                raise UnknownShape("Git configuration override is not proven target/execution safe: " + key)
            config.extend(["-c", value])
    if not args:
        return None
    for alias_depth in range(8):
        if args[0] in BUILTINS:
            return {"cwd": cwd, "args": args, "config": config, "child_environment_unset": removals}
        alias = inspect_git(cwd, "config", "--get", "alias." + args[0], config=config)
        if not alias:
            if alias_depth:
                raise UnknownShape("Git alias target is unresolved")
            raise UnknownGitSubcommand("unknown or executable Git alias: " + args[0])
        if alias.startswith("!"):
            raise UnknownShape("unknown or executable Git alias: " + args[0])
        parsed = shell_tokens(alias)
        if any(operator or glob for _, operator, glob in parsed):
            raise UnknownShape("dynamic Git alias cannot be normalized")
        args = [word for word, _, _ in parsed] + args[1:]
        if not args or args[0].startswith("-"):
            raise UnknownShape("Git alias has unsupported global options")
    raise UnknownShape("recursive Git alias cannot be normalized")


PARENT_TARGET_MUTATORS = {"alias", "unalias", "cd", "pushd", "popd", "eval", "source", ".", "export", "unset", "declare", "typeset", "readonly", "set", "local", "if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac", "select", "function", "!"}


def directory_target(words):
    """Resolve only an explicit literal absolute cd; other mutators are unknown."""
    if not words:
        return None
    raw = list(words)
    environment = []
    for _ in range(5):
        leading = list(raw)
        while leading and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", leading[0]):
            leading.pop(0)
        if leading and leading[0] != os.path.basename(leading[0]) and os.path.basename(leading[0]) in {"command", "env", "builtin"} and any(word in PARENT_TARGET_MUTATORS for word in leading[1:]):
            raise UnknownShape("external wrappers do not prove parent cwd; use an explicit tool cwd or git -C /absolute/repo")
        if raw[:1] == ["builtin"]:
            raw = raw[1:]
            if raw[:1] == ["--"]:
                raw = raw[1:]
            continue
        try:
            dispatch, bound = literal_prefix(raw, strict=True)
        except UnknownShape as error:
            raise UnknownShape("target wrapper is unproved; remove overrides and use an explicit tool cwd or git -C /absolute/repo") from error
        environment.extend(bound)
        if raw[:1] == ["env"] and any(word in PARENT_TARGET_MUTATORS for word in dispatch):
            raise UnknownShape("external environment wrapper cannot prove parent cwd; use an explicit tool cwd or git -C /absolute/repo")
        if dispatch == raw:
            break
        raw = dispatch
    else:
        if any(word in PARENT_TARGET_MUTATORS for word in raw):
            raise UnknownShape("directory wrapper depth is unproved; use an explicit tool cwd or git -C /absolute/repo")
        return None
    dispatch = raw
    if any(name not in SAFE_ENV for name in environment):
        raise UnknownShape("target/startup environment is unproved; remove overrides and use an explicit tool cwd or git -C /absolute/repo")
    if not dispatch or dispatch[0] not in PARENT_TARGET_MUTATORS:
        if dispatch and (dispatch[0] in {"command", "builtin", "exec", "sudo", "time", "nice", "timeout", "env"} or dispatch[0].startswith("-")) and any(word in PARENT_TARGET_MUTATORS for word in dispatch[1:]):
            raise UnknownShape("directory wrapper is unproved; use an explicit tool cwd or git -C /absolute/repo")
        return None
    if dispatch[0] != "cd" or any(name not in SAFE_ENV for name in environment):
        raise UnknownShape("parent-shell directory state is unproved; use an explicit tool cwd or git -C /absolute/repo")
    args = dispatch[1:]
    physical = False
    while args and args[0].startswith("-"):
        option = args.pop(0)
        if option == "--":
            break
        if option not in {"-P", "-L"}:
            raise UnknownShape("unsupported cd option; use an explicit tool cwd or git -C /absolute/repo")
        physical = option == "-P"
    if len(args) != 1 or not os.path.isabs(args[0]) or (not physical and ".." in args[0].split("/")):
        raise UnknownShape("cd target is unproved; use an explicit tool cwd or git -C /absolute/repo")
    target = os.path.realpath(args[0])
    if not os.path.isdir(target) or not os.access(target, os.X_OK):
        raise UnknownShape("cd target is unavailable; use an explicit tool cwd or git -C /absolute/repo")
    return target


def _print_substitutions(command):
    """Return unevaluated child programs only for a standalone literal printer."""
    if not re.match(r"^\s*(?:echo|printf)\s", command) or not ("$(" in command or "`" in command):
        return []
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("git_substitutions", Path(__file__).with_name("classify-catalog-command.py"))
    syntax = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(syntax)
    masked, substitutions, processes, malformed = syntax._mask_substitutions(command)
    if malformed or processes or not substitutions:
        return []
    tokens = shell_tokens(masked)
    if any(operator or glob for _, operator, glob in tokens) or released_read_verdict(masked) != 0:
        return []
    return substitutions


def invocations(command, cwd, depth=0, *, strict=False, companions=None, redirect_probe=False, inspection_comments=False, inspect_prints=False):
    """Literal commands only. Preserve quote boundaries through shell_tokens."""
    if depth > 4:
        raise UnknownShape("nested Git wrapper exceeds inspection limit")
    printed = _print_substitutions(command) if inspect_prints else []
    if printed:
        found = []
        for program in printed:
            found.extend(invocations(program, cwd, depth + 1, strict=strict, companions=companions,
                                     redirect_probe=redirect_probe, inspection_comments=inspection_comments, inspect_prints=inspect_prints))
        return found
    parsed = shell_tokens(command, inspection_comments=inspection_comments)
    groups, words = [], []
    piped = False
    pending_redirect = False
    for word, operator, glob in parsed:
        if glob:
            raise UnknownShape("Git pathname expansion requires explicit operands")
        if pending_redirect:
            if operator:
                raise UnknownShape("Git redirection target is unresolved")
            pending_redirect = False
            continue
        if operator:
            if redirect_probe and re.fullmatch(r"[0-9]*(?:>>|>&|<&|>\||>|<)|&>>|&>", word):
                pending_redirect = True
                continue
            if word not in {";", "&&", "||", "|"}:
                raise UnknownShape("Git redirection/background shape is unresolved")
            if piped and not words:
                raise UnknownShape("empty Git pipeline member")
            groups.append((words, piped or word == "|"))
            piped = word == "|"
            words = []
        else:
            words.append(word)
    if piped and not words:
        raise UnknownShape("empty Git pipeline member")
    groups.append((words, piped))
    if pending_redirect:
        raise UnknownShape("Git redirection target is missing")
    found = []
    for words, pipeline in groups:
        if not words:
            continue
        target = directory_target(words)
        if target is not None:
            if any(operator and word != "&&" for word, operator, _ in parsed):
                raise UnknownShape("directory control flow is unproved; use an explicit tool cwd or git -C /absolute/repo")
            cwd = target
            continue
        dispatch, environment = literal_prefix(words, strict=True) if strict else (words, [])
        if strict and dispatch:
            base = os.path.basename(dispatch[0])
            if base in {"sudo", "exec", "nice", "timeout", "time", "command", "env"}:
                raise UnresolvedLiteralDispatch("literal executable wrapper is unresolved")
            if base in {"bash", "sh", "zsh", "dash", "ksh", "ash", "eval"}:
                if any(name not in SAFE_ENV for name in environment):
                    raise UnresolvedLiteralDispatch("shell environment targeting is unresolved")
                if base != "eval" and (base in {"ksh", "ash"} or dispatch[1:2] != ["-c"]):
                    raise UnresolvedLiteralDispatch("literal shell flags are unresolved")
                if base == "eval" and dispatch[1:2] and dispatch[1].startswith("-"):
                    raise UnresolvedLiteralDispatch("eval flags are unresolved")
        if dispatch and os.path.basename(dispatch[0]) in {"bash", "sh", "zsh", "dash"} and dispatch[1:2] == ["-c"]:
            if len(dispatch) < 3:
                raise UnknownShape("shell Git wrapper is missing code")
            if strict and dispatch[2].startswith("-"):
                raise UnresolvedLiteralDispatch("shell command/options boundary is unresolved")
            nested = invocations(dispatch[2], cwd, depth + 1, strict=strict, companions=companions, redirect_probe=redirect_probe, inspection_comments=inspection_comments, inspect_prints=inspect_prints)
            found.extend({**item, "pipeline": True} if pipeline else item for item in nested)
            continue
        if dispatch and (dispatch[0] == "eval" or strict and os.path.basename(dispatch[0]) == "eval"):
            nested = invocations(" ".join(dispatch[1:]), cwd, depth + 1, strict=strict, companions=companions, redirect_probe=redirect_probe, inspection_comments=inspection_comments, inspect_prints=inspect_prints)
            found.extend({**item, "pipeline": True} if pipeline else item for item in nested)
            continue
        if strict and dispatch and (os.path.basename(dispatch[0]).startswith("git-") or
                       dispatch[0] in {"!", "if", "then", "elif", "while", "until"} and
                       any(os.path.basename(word) == "git" for word in dispatch[1:])):
            raise UnknownShape("unsupported Git control or dashed builtin; use literal git commit")
        item = prefix(words, cwd)
        if not item and dispatch and _wrapped_git_write(dispatch, cwd):
            raise UnknownShape("executable wrapper has unresolved Git mutation arguments")
        if item:
            if pipeline:
                item["pipeline"] = True
            found.append(item)
        elif companions is not None:
            companions.append(words)
    return found


def in_scope(cwd):
    origin = inspect_git(cwd, "config", "--get", "remote.origin.url")
    match = re.search(r"(?:[:/])([^/:]+)/[^/]+(?:\.git)?$", origin)
    owners = os.environ.get("CLAUDE_SCOPED_OWNERS")
    if not owners:
        # Consumer overlays already configure this same-package shell helper.
        # Reuse that fixed declaration rather than silently reverting their
        # Python operation checks to the upstream owner-only default.
        from pathlib import Path
        try:
            declaration = Path(__file__).with_name("scope-check.sh").read_text()
        except OSError as error:
            raise UnknownShape("cannot read installed owner scope; repair the same-package scope-check.sh") from error
        configured = re.findall(r'^SCOPED_OWNERS="\$\{CLAUDE_SCOPED_OWNERS:-([^}]+)\}"$', declaration, re.MULTILINE)
        if len(configured) != 1:
            raise UnknownShape("installed Git owner scope declaration is unavailable or ambiguous; repair the same-package scope-check.sh")
        owners = configured[0]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+(?::[A-Za-z0-9_.-]+)*", owners):
        raise UnknownShape("installed Git owner scope is invalid")
    return bool(match and match[1] in owners.split(":"))


def _policy_options(args, short_values="", long_values=(), short_optional=""):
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
            if not equal and _long_option(option, long_values) and i < len(args):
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


def _config_write_reason(args):
    value_options = ("--file", "--type", "--blob", "--default", "--value", "--comment", "--url")
    fields = list(_policy_options(args, "ft", value_options))
    operands = [value for option, value in fields if not option]
    flags = [option for option, _ in fields if option]
    read_modes = ("--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "--get-color", "--get-colorbool")
    write_options = ("--add", "--unset", "--unset-all", "--replace-all", "--rename-section",
                     "--remove-section", "--edit", "--append", "--all", "--fixed-value")
    modifiers = ("--local", "--global", "--system", "--worktree", "--includes", "--bool", "--int",
                 "--bool-or-int", "--bool-or-str", "--path", "--expiry-date", "--null", "--name-only",
                 "--show-origin", "--show-scope", "--show-names", "--regexp")
    known = read_modes + write_options + modifiers + value_options
    if any(flag not in {"-f", "-t", "-z", "-e", "-l"} and not _long_option(flag, known)
           and not (flag.startswith("--no-") and _long_option("--" + flag[5:], known)) for flag in flags):
        return "Git configuration options do not establish a known write target"
    section_options = ("--remove-section", "--rename-section")
    if any(_long_option(flag, section_options) for flag in flags):
        sections = operands
    elif operands[:1] in (["remove-section"], ["rename-section"]):
        sections = operands[1:]
    else:
        sections = []
    if any(section.lower() in {"core", "commit"} for section in sections):
        return "changing a Git configuration section containing hook or signing policy"
    if any(_long_option(flag, read_modes) or flag == "-l" for flag in flags) or operands[:1] in (["get"], ["list"]):
        return ""
    unsetting = operands[:1] == ["unset"] or any(_long_option(flag, ("--unset", "--unset-all")) for flag in flags)
    explicit_write = unsetting or any(_long_option(flag, ("--add", "--replace-all")) for flag in flags)
    if operands[:1] in (["set"], ["unset"]):
        operands = operands[1:]
        explicit_write = True
    if not operands or (len(operands) == 1 and not explicit_write):
        return ""  # The legacy one-key form reads its value.
    if operands[0].lower() == "core.hookspath":
        return "changing the configured Git hook directory"
    if operands[0].lower() == "commit.gpgsign" and (unsetting or len(operands) > 1 and operands[1].lower() in {"false", "off", "no", "0", ""}):
        return "disabling Git commit signing"
    return ""


def _protected_destination(destination):
    import fnmatch
    return any(fnmatch.fnmatchcase(ref, destination) for branch in PROTECTED
               for ref in (branch, "heads/" + branch, "refs/heads/" + branch))


def destructive_reason(item):
    args, config = item["args"], item["config"]
    sub, rest = args[0], args[1:]
    if any(value.partition("=")[0].lower() == "core.hookspath" for value in config[1::2]):
        return "hook registration bypass via -c core.hooksPath"
    if any(value.partition("=")[0].lower() == "commit.gpgsign" and "=" in value
           and value.partition("=")[2].lower() in {"false", "no", "off", "0", ""} for value in config[1::2]):
        return "sign bypass via Git configuration"
    if sub == "config":
        return _config_write_reason(rest)
    if sub == "commit":
        fields = _policy_options(rest, "mFCct", ("--message", "--file", "--reuse-message", "--reedit-message",
                                                  "--author", "--date", "--template", "--cleanup", "--trailer",
                                                  "--fixup", "--squash", "--pathspec-from-file"), short_optional="Su")
    elif sub == "clone":
        fields = _policy_options(rest, "ubcojT", ("--upload-pack", "--branch", "--config", "--origin", "--depth",
                                                 "--filter", "--reference", "--reference-if-able", "--template",
                                                 "--separate-git-dir", "--shallow-since", "--shallow-exclude", "--jobs"))
    else:
        fields = _policy_options(rest, "o" if sub in {"push", "send-pack"} else "",
                                 ("--push-option", "--repo", "--exec", "--receive-pack", "--upload-pack"))
    for option, value in fields:
        if _long_option(option, ("--no-gpg-sign",)):
            return "sign bypass via --no-gpg-sign"
        if sub in {"commit", "push", "merge", "rebase"} and _long_option(option, ("--no-verify",)):
            return "hook bypass via --no-verify"
        if sub == "commit" and option == "-n":
            return "hook bypass via --no-verify"
        if sub == "clone" and (option == "-c" or _long_option(option, ("--config",))):
            key, separator, setting = value.partition("=")
            if separator and (reason := _config_write_reason([key, setting])):
                return reason
        if sub == "clone" and (option == "-u" or _long_option(option, ("--upload-pack",))):
            return "clone transport program override"
    if sub in {"fetch", "pull"}:
        value_options = ("--refmap", "--depth", "--deepen", "--shallow-since", "--shallow-exclude",
                         "--upload-pack", "--jobs", "--server-option", "--filter", "--negotiation-tip",
                         "--submodule-prefix", "--recurse-submodules-default")
        if sub == "pull":
            # Rebase mode, signing key and job count are optional attached
            # values on pull. A following repository is still an operand.
            fields = _policy_options(rest, "osX", tuple(opt for opt in value_options if opt != "--jobs")
                                     + ("--strategy", "--strategy-option", "--cleanup"), short_optional="rSj")
        else:
            fields = _policy_options(rest, "jo", value_options)
        seen_remote = False
        for option, value in fields:
            if sub == "fetch" and _long_option(option, ("--stdin",)):
                return "fetch destinations on standard input cannot be inspected"
            if not option and not seen_remote:
                seen_remote = True
                continue
            if (not option or _long_option(option, ("--refmap",))) and ":" in value:
                if _protected_destination(value.rsplit(":", 1)[-1]):
                    return "fetch refspec writes a protected local branch"
        return ""
    if sub not in {"push", "send-pack"}:
        return ""
    force = mirror = all_refs = deleting = uncertain = False
    operands, remote = [], None
    value_flags = {"--push-option", "--repo", "--receive-pack", "--exec", "--remote"}
    bool_flags = {"--dry-run", "--porcelain", "--verbose", "--quiet", "--progress", "--tags",
                  "--prune", "--atomic", "--follow-tags", "--no-follow-tags", "--set-upstream",
                  "--no-thin", "--thin", "--ipv4", "--ipv6", "--signed", "--no-signed", "--verify",
                  "--force-if-includes", "--no-force-if-includes", "--recurse-submodules"}
    for option, value in _policy_options(rest, "o", value_flags):
        if not option:
            operands.append(value)
        elif _long_option(option, ("--repo",)):
            remote = value
        elif option == "-f" or _long_option(option, ("--force", "--force-with-lease")):
            force = True
        elif _long_option(option, ("--mirror",)):
            mirror = True
        elif _long_option(option, ("--all", "--branches")):
            all_refs = True
        elif option == "-d" or _long_option(option, ("--delete",)):
            deleting = True
        elif sub == "send-pack" and _long_option(option, ("--stdin",)):
            return "send-pack destinations on standard input cannot be inspected"
        elif option not in {"-u", "-v", "-q", "-n", "-4", "-6", "-o"} and not _long_option(option, bool_flags | value_flags):
            uncertain = True
    if mirror:
        return "mirror push can replace protected refs"
    refs = operands if remote is not None else operands[1:]
    force = force or any(ref.startswith("+") for ref in refs)
    for ref in refs:
        source, separator, destination = ref.partition(":")
        if (deleting or separator and not source) and _protected_destination(destination if separator else ref):
            return "deletion of a protected branch"
    if not force:
        return ""
    if all_refs or uncertain or not refs:
        return "force-push destination is not explicit"
    for ref in refs:
        destination = ref.rsplit(":", 1)[-1].lstrip("+")
        if any(char in destination for char in "*?["):
            return "force-push destination is not explicit"
        if _protected_destination(destination):
            return "force-push to protected branch"
    return ""


def authorized(cwd):
    message = inspect_git(cwd, "log", "-1", "--format=%B")
    parsed = subprocess.run(["git", "-C", cwd, "interpret-trailers", "--parse", "--no-divider"],
                            input=message, text=True, capture_output=True, timeout=3, check=False)
    if parsed.returncode != 0:
        raise UnknownShape("Git authorization trailers could not be read")
    return bool(re.search(r"^Authorized:[ \t]+\S", parsed.stdout, re.MULTILINE))


def ticket_reference(message):
    """The existing platform-neutral traceability grammar, applied per message."""
    if re.search('(?i)(?:^|[\\s="\\x27(])(?:file://)?(?:/|~/)(?:[^\\r\\n]*/)?(?:\\.craft-agent/workspaces/[^/\\s]+/sessions/|\\.codex/sessions/|\\.claude/projects/|sessions/[0-9]{6}-[a-z0-9-]+/)', message):
        raise PolicyViolation("Private local session path in commit message; cite a repository-relative artifact or ticket URL")
    for match in re.finditer(r"\[no-ticket:[ \t]+Reason:([^]]*?);[ \t]*Evidence:([^]]*?);[ \t]*Falsification:([^]]*)\]", message):
        if all(value.strip() for value in match.groups()):
            return True
    if re.search(r"\[no-ticket\]|\[no-ticket:[ \t]*\]", message):
        raise PolicyViolation("'[no-ticket]' override now requires evidence chain")
    if any(match.group(1).strip() for match in re.finditer(r"\[task:[ \t]+([^]]+)\]", message)):
        return True
    return bool(re.search(r"#[0-9]+|[A-Z]+-[0-9]+|https?://[^\s]+/(?:issues|browse|tickets|merge_requests|pull|stories|tasks)/[^\s]+", message))




def opaque_commit_scope(value, cwd, scoped=None, depth=0, *, navigation_unknown=False):
    """Inspection only: resolve literal Git options inside opaque argv."""
    if released_read_verdict(value) == 0:
        return False
    mentions_git = re.search(r"(?:^|[^0-9A-Za-z_.-])git(?:[-\s]|$)", value)
    if depth > 4:
        return bool(mentions_git)
    try:
        parsed = shell_tokens(value, inspection_comments=True)
    except UnknownShape:
        value = re.sub(r"[\\\"']", "", value)
        # Unparsed supplied code cannot establish any foreign target scope.
        return bool(re.search(r"(?:^|[^0-9A-Za-z_.-])git(?:[-\s]|$)", value))
    words = []
    unsupported_flow = any(operator and word != "&&" for word, operator, _ in parsed)
    for word, operator, _glob in [*parsed, (";", True, ())]:
        if not operator:
            words.append(word)
            continue
        try:
            target = directory_target(words)
            if target is not None:
                if unsupported_flow:
                    navigation_unknown = True
                elif not navigation_unknown:
                    cwd, scoped = target, None
                words = []
                continue
        except (UnknownShape, OSError, subprocess.SubprocessError):
            navigation_unknown = True
        alias_cwd = None if navigation_unknown else cwd
        for index, argument in enumerate(words):
            if index and os.path.basename(argument) == "git" and not _wrapped_git_candidate(words[index:], alias_cwd):
                continue
            if navigation_unknown and (os.path.basename(argument) == "git" or os.path.basename(argument).startswith("git-")):
                return True
            if os.path.basename(argument).startswith("git-"):
                if any(option.startswith(('-C', '-c', '--git-dir', '--work-tree')) for option in words[index + 1:]):
                    return True
                if in_scope(cwd) if scoped is None else scoped:
                    return True
            elif os.path.basename(argument) == "git":
                try:
                    item = prefix(words[index:], cwd)
                    if item and item["args"][0] == "commit":
                        target_scope = scoped if item["cwd"] == cwd and scoped is not None else in_scope(item["cwd"])
                        if target_scope:
                            return True
                except (UnknownShape, OSError, subprocess.SubprocessError):
                    return True
            elif argument != value and any(char.isspace() or char in "'\"`()" for char in argument):
                if opaque_commit_scope(argument, cwd, scoped, depth + 1, navigation_unknown=navigation_unknown):
                    return True
        words = []
    return False


def unresolved_commit_candidate(command, cwd, companions, *, scoped=None):
    """Keep opaque executable payloads as possible code, not presumed prose."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("ticket_backstop_text", Path(__file__).with_name("command-text.py"))
    text = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(text)
    if companions is None:
        candidates = [text.strip_heredocs(command)]
    else:
        candidates = []
        for words in companions:
            literal = shlex.join(words)
            shape = classify_action(literal, cwd)
            if released_read_verdict(literal) == 0 or shape.get("read_only") or shape.get("metadata_only"):
                continue
            # Plain in-place substitutions contain data, not sed execution flags.
            sed = words[3:] if words[:3] == ["sed", "-i", ""] else words[2:] if words[:2] == ["sed", "-i"] else []
            if len(sed) >= 2 and sed[0].startswith("s") and len(sed[0]) >= 2:
                expression = sed[0]
                delimiter = expression[1]
                parts = expression[1:].split(delimiter)
                if (not delimiter.isalnum() and not delimiter.isspace() and delimiter != "\\"
                        and "\\" not in expression and "\n" not in expression and len(parts) == 4
                        and not parts[0] and all(flag in "gpI0123456789" for flag in parts[3])
                        and all(not filename.startswith("-") for filename in sed[1:])):
                    continue
            if words[:3] in (["gh", "issue", "create"], ["gh", "pr", "create"],
                            ["gh", "issue", "comment"], ["gh", "pr", "comment"]):
                # Built-in content bodies are data; opaque executors stay code.
                candidates.append(text.code_only(literal))
            else:
                candidates.append(literal)
    return any(opaque_commit_scope(value, cwd, scoped) for value in candidates)


def ticket_policy(command, cwd):
    """Check effective messages after typed Git dispatch, never incidental argv."""
    import importlib.util
    from pathlib import Path
    if released_read_verdict(command) == 0:
        return
    helper = Path(__file__).with_name("commit-message-source.py")
    spec = importlib.util.spec_from_file_location("ticket_message_source", helper)
    source = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(source)
    try:
        # Preserve direct/heredoc grammar; ordinary compound commands instead
        # use structured invocations so each effective message is independent.
        try:
            direct_tokens = shell_tokens(command)
        except UnknownShape:
            direct_tokens = None  # The released bounded heredoc parser may know it.
        if source.DIRECT_COMMIT_RE.match(command) and not (direct_tokens and any(op for _, op, _ in direct_tokens)):
            if not in_scope(cwd):
                return
            message = source.resolve(command, cwd, forbid_edit=True)
            if message is not None:
                if not ticket_reference(message):
                    raise PolicyViolation("effective commit message has no ticket reference or structured task override")
                return
        companions = []
        items = invocations(command, cwd, strict=True, companions=companions, inspection_comments=True)
        commits = [item for item in items if item["args"][0] == "commit" and in_scope(item["cwd"])]
        if not commits:
            if unresolved_commit_candidate(command, cwd, companions):
                raise UnknownShape("literal Git commit remains unresolved; use a supported direct commit form")
            return
        # Earlier mutation can replace an alias/configuration or message file
        # after the hook reads it. Split such work from commit inspection.
        other_commands = companions + [["git", *item["args"]] for item in items if item["args"][0] != "commit"]
        if any(released_read_verdict(shlex.join(words)) != 0 for words in other_commands):
            raise UnknownShape("separate configuration/file mutations from commit calls so message provenance is stable")
        for item in commits:
            message = source.resolve(shlex.join(["git", *item["args"]]), item["cwd"], forbid_edit=True)
            if message is not None and not ticket_reference(message):
                raise PolicyViolation("effective commit message has no ticket reference or structured task override")
            if message is None:
                raise UnknownShape("effective commit message could not be resolved")
    except source.MessageSourceError as error:
        raise UnknownShape(str(error)) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", required=True)
    parser.add_argument("--policy", choices=("branch", "destructive", "ticket", "ticket-message"), required=True)
    options = parser.parse_args()
    command = sys.stdin.read()
    if options.policy == "ticket-message":
        try:
            accepted = ticket_reference(command)
        except UnknownShape as exc:
            print(str(exc))
            return 2
        return 0 if accepted else 2
    parsing = True  # Failures before typed dispatch are unresolved shapes.
    try:
        if command.strip() and released_read_verdict(command) == 0:
            print("handled")
            return 0
        if options.policy == "ticket":
            ticket_policy(command, os.path.realpath(options.cwd or os.getcwd()))
            print("handled")
            return 0
        try:
            items = invocations(command, os.path.realpath(options.cwd or os.getcwd()), inspect_prints=True)
        except UnknownShape:
            # Literal redirections do not hide the Git operation, but unsupported
            # executable wrappers remain unresolved. Task policy owns file effects.
            items = invocations(command, os.path.realpath(options.cwd or os.getcwd()),
                                strict=True, redirect_probe=True, inspect_prints=True)
            # Pipeline members run concurrently; a final config writer can
            # change an earlier member before Git resolves its dispatch.
            if any(item['args'][0] == 'config'
                   and released_read_verdict(shlex.join(['git', *item['args']])) != 0
                   for index, item in enumerate(items)
                   if index < len(items) - 1 or item.get('pipeline')):
                raise UnknownShape('separate Git configuration mutations from redirected operation inspection')
        parsing = False
        for item in items:
            if options.policy == "branch":
                if in_scope(item["cwd"]):
                    try:
                        check_branch_source(item, inspect_git)
                    except UnknownShape:
                        release = task_release_source(item, inspect_git, command=command)
                        if not release:
                            raise
                        check_branch_source(item, inspect_git, release_source=release)
                if item["args"][0] == "commit" and in_scope(item["cwd"]):
                    branch = inspect_git(item["cwd"], "symbolic-ref", "--quiet", "--short", "HEAD")
                    if branch in PROTECTED:
                        print("BLOCKED: Direct commit to '" + branch + "' is not allowed (resolved Git target).")
                        return 2
            else:
                reason = destructive_reason(item)
                if reason and not authorized(item["cwd"]):
                    print("BLOCKED: " + reason + " (resolved Git operation).")
                    return 2
        print("handled" if items else "none")
        return 0
    except (UnknownShape, OSError, subprocess.SubprocessError) as exc:
        # Mutation guards are task-specific (#1913). Without a selected Task, a
        # shape this parser cannot resolve is not itself a violation. Findings
        # it positively identified (no ticket reference, protected-branch
        # topology, destructive markers) keep blocking; a selected Task keeps
        # the conservative boundary below.
        unresolved = ((options.policy == "ticket" or parsing or isinstance(exc, (MetadataUnreadable, OSError, subprocess.SubprocessError)))
                      and not isinstance(exc, PolicyViolation))
        cwd = os.path.realpath(options.cwd or os.getcwd())
        try:
            relaxable = unresolved and unbound_relaxable(command, cwd, options.policy)
        except (UnknownShape, OSError, subprocess.SubprocessError):
            relaxable = False  # A finding (PolicyViolation) or unknown state stays strict.
        if relaxable and task_unbound(command):
            print("handled")
            return 0
        # Unrelated shell computation is outside this specialized policy, but
        # quote/backslash spelling must not hide a literal Git candidate.
        if options.policy == "ticket":
            try:
                scoped = in_scope(os.path.realpath(options.cwd or os.getcwd()))
            except (UnknownShape, OSError, subprocess.SubprocessError):
                scoped = True  # Unavailable scope cannot authorize a Git candidate.
            try:
                probed_companions = []
                probed = invocations(command, os.path.realpath(options.cwd or os.getcwd()), strict=True,
                                     redirect_probe=True, companions=probed_companions, inspection_comments=True)
            except (UnknownShape, OSError, subprocess.SubprocessError) as probe_error:
                if isinstance(probe_error, UnresolvedLiteralDispatch):
                    # Its argument may be code that the data heuristic cannot
                    # unwrap. Preserve the existing conservative candidate test.
                    if opaque_commit_scope(command, os.path.realpath(options.cwd or os.getcwd()), scoped, navigation_unknown=True):
                        print("BLOCKED: Cannot safely determine ticketed Git commit: " + str(exc))
                        return 2
                    print("handled")
                    return 0
                # Other ambiguous shapes retain the shared conservative boundary.
            else:
                if not any(item["args"][0] == "commit" for item in probed):
                    if unresolved_commit_candidate(command, os.path.realpath(options.cwd or os.getcwd()), probed_companions, scoped=scoped):
                        print("BLOCKED: Cannot safely determine ticketed Git commit: " + str(exc))
                        return 2
                    print("handled")  # No code-only commit candidate remains.
                    return 0
                print("BLOCKED: Cannot safely determine ticketed Git commit: " + str(exc))
                return 2
            if unresolved_commit_candidate(command, os.path.realpath(options.cwd or os.getcwd()), None, scoped=scoped):
                print("BLOCKED: Cannot safely determine ticketed Git commit: " + str(exc))
                return 2
            # Use the shared code/data boundary, including shell/eval payload
            # unwrapping. Quoted PR prose is not a Git invocation.
            import importlib.util
            from pathlib import Path
            spec = importlib.util.spec_from_file_location("ticket_command_text", Path(__file__).with_name("command-text.py"))
            command_text = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(command_text)
            try:
                parsed = shell_tokens(command)
            except UnknownShape:
                normalized = command  # Keep ambiguous code for conservative inspection.
            else:
                # Candidate inspection only: never execute this reconstruction.
                normalized = " ".join(word if operator else shlex.quote(word)
                                      for word, operator, _ in parsed)
            candidate = command_text.code_only(normalized)
            if not unresolved_commit_candidate(candidate, os.path.realpath(options.cwd or os.getcwd()), None, scoped=scoped):
                print("handled")  # Unrelated shell computation is not a ticket event.
                return 0
            print("BLOCKED: Cannot safely determine ticketed Git commit: " + str(exc))
            return 2
        try:
            probed = invocations(command, os.path.realpath(options.cwd or os.getcwd()), strict=True, redirect_probe=True, inspect_prints=True)
        except (UnknownShape, OSError, subprocess.SubprocessError):
            pass  # A Git operation or unresolved shape keeps the existing policy fallback.
        else:
            if not probed:
                print("none")
                return 0
        bare = re.sub(r"[\\\"']", "", command)
        if not re.search(r"(?:^|[^\w.-])git(?:\s|$)", bare):
            print("none")
            return 0
        print("BLOCKED: Git operation cannot be resolved safely: " + str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
