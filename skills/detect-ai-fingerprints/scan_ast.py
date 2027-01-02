#!/usr/bin/env python3
"""AST scanner for writing-code:4 (Django ORM kwargs), :7, :8, :9, :15, writing-tests:1, :5 and writing-releases:3.

Invoked by scan.sh for .py files in the diff. Reports violations as
<file>:<line>:<rule>: <excerpt>. Exit 0 if clean, 1 if violations,
2 if input/configuration/parse errors make the scan incomplete.

Usage:
  scan_ast.py [--config <path>] [--exclude-tests] [--changed-diff <path>]
              [--hollow-tests-only] <file> [<file> ...]

writing-tests:1 detection covers Python tests that cannot fail: no
assertion, an assertion that is always true, or a patch over the function
the test then calls as its subject. --changed-diff names a unified diff and
limits these three checks to tests the diff touches; the other rules still
inspect whole files. --hollow-tests-only runs these three checks alone.

writing-code:7 detection covers four base banned shapes (Pass, Return
None/False, Continue, log.X + Return/Continue) plus carve-outs for
Optional[T]+docstring, # noqa: writing-code-7, and ImportError +
flag-pattern (writing-code:8 territory).

writing-code:9 detection covers function parameters with non-None
defaults that are unreferenced, not forwarded via **kwargs, and not
named in the docstring. Decorator-allow-list and **kwargs-spread
carve-outs.

writing-code:15 detection covers the empirical-evidence-only call
surfaces (subprocess, requests, httpx, urllib, socket, sqlite3) called
without a `timeout` kwarg. Carve-out for `timeout=None` accompanied by
audit-signal comment (>=30 chars + identifier-shaped token) on the
same or preceding line. The --exclude-tests flag skips files matching
test path patterns.

writing-releases:3 detection covers DeprecationWarning and
PendingDeprecationWarning message strings missing version+keyword.
"""

import ast
import builtins
import io
import json
import os
import re
import sys
import tokenize
from functools import cached_property, lru_cache
from pathlib import Path


DEFAULT_ALLOW_DECORATORS = {
    "wraps", "functools.wraps",
    "contextmanager", "contextlib.contextmanager",
    "classmethod", "staticmethod", "property",
}

VERSION_RE = re.compile(r"v\d+\.\d+\.\d+")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
REMOVAL_KEYWORDS_RE = re.compile(
    r"\b(remove|removed|dropped|slated for|target|EOL)\b", re.IGNORECASE
)
DEPRECATION_WARNING_NAMES = {"DeprecationWarning", "PendingDeprecationWarning"}


def load_decorator_allowlist(config_path):
    if config_path is None:
        return DEFAULT_ALLOW_DECORATORS
    try:
        import tomllib
    except ImportError:  # noqa: writing-tests-5 bootstrap TOML dependency fault test in bin/_test/scanner_source_test.py
        try:
            import tomli as tomllib
        except ImportError:  # noqa: writing-tests-5 bootstrap missing-both-dependencies test in bin/_test/scanner_source_test.py
            raise ValueError('scanner config requires tomllib or tomli')
    with open(config_path, "rb") as f:
        config = tomllib.load(f)
    scanner = config.get('scanner', {})
    if not isinstance(scanner, dict):
        raise ValueError('scanner config section must be a table')
    extra = scanner.get('allow_decorators', [])
    if not isinstance(extra, list) or not all(isinstance(item, str) and item for item in extra):
        raise ValueError('allow_decorators must be an array of nonempty strings')
    return DEFAULT_ALLOW_DECORATORS | set(extra)


class ScanInputError(ValueError):
    """Required input could not be read or parsed; never a clean result."""


def decorator_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parts = []
        cur = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        return ".".join(reversed(parts))
    if isinstance(node, ast.Call):
        return decorator_name(node.func)
    return ""


def _collect_load_names_in_scope(func_node):
    """R3-F1 (#787): return names Load-referenced within func_node's own scope.

    Scope-aware: does NOT descend into nested FunctionDef, AsyncFunctionDef,
    or Lambda bodies. Comprehension free variables count, while their loop
    targets shadow the parent's parameters. Load-only: Store/Del contexts do not
    count as a use of a parameter — assigning to a name of the same identifier
    shadows the parameter, not consumes it.

    Also detects `**locals()`-style forwarders: if any Call's kwargs (double-
    star spread) has an arg that is `locals()`, return `_captures_locals=True`
    so the caller can conservatively silence emission (rare escape hatch)."""
    names = set()
    captures_locals = False

    def _walk(node, shadowed=frozenset(), own_scope=True):
        nonlocal captures_locals
        # If the node is itself a nested scope, do NOT walk into its body/args.
        # But default-value expressions and decorators evaluate in the outer
        # scope — walk THOSE.
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = node.args
            for default in list(args.defaults) + list(args.kw_defaults or []):
                if default is not None:
                    _walk(default, shadowed, own_scope)
            for decorator in getattr(node, "decorator_list", []):
                _walk(decorator, shadowed, own_scope)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            # The outer iterable executes outside the comprehension scope.
            # All loop targets are local throughout the implicit inner scope.
            if node.generators:
                _walk(node.generators[0].iter, shadowed, own_scope)
            bound = {name.id for gen in node.generators for name in ast.walk(gen.target)
                     if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)}
            inner = shadowed | bound
            for index, gen in enumerate(node.generators):
                if index:
                    _walk(gen.iter, inner, False)
                for condition in gen.ifs:
                    _walk(condition, inner, False)
            for field in ('elt', 'key', 'value'):
                expression = getattr(node, field, None)
                if expression is not None:
                    _walk(expression, inner, False)
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in shadowed:
            names.add(node.id)
        # Detect `**locals()` spread
        if own_scope and isinstance(node, ast.keyword) and node.arg is None:
            if (isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Name)
                    and node.value.func.id == "locals"):
                captures_locals = True
        for child in ast.iter_child_nodes(node):
            _walk(child, shadowed, own_scope)

    # Walk the body statements of this function directly (skip walking the
    # signature — parameter names as Store bindings don't count as uses).
    for stmt in func_node.body:
        _walk(stmt)
    return names, captures_locals


# Back-compat alias for older callers (returned the 3-tuple; new callers use
# the scoped helper directly).
def defaulted_args(func_node):
    out = []
    args = func_node.args
    if args.defaults:
        for arg, default in zip(args.args[-len(args.defaults):], args.defaults):
            if isinstance(default, ast.Constant) and default.value is None:
                continue
            out.append(arg.arg)
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        if default is None:
            continue
        if isinstance(default, ast.Constant) and default.value is None:
            continue
        out.append(arg.arg)
    return out


def check_writing_code_9(tree, allow_decorators):
    """R3-F1 (#787): scoped visitor + no keyword-name blessing + no bare
    kwargs-spread silencer.

    Prior version treated `fn(timeout=10)` inside the function as a use of
    the outer `timeout` parameter (kwarg NAME match), silenced any function
    with both `**kwargs` param and any `**` spread call (regardless of what
    was in kwargs), and walked nested-function bodies (so a shadowed `x` in
    an inner def counted as a use of the outer `x`). All three defeated
    detection. New rules:

    - Only Load-context `ast.Name` references in the CURRENT function scope
      count as uses.
    - Nested FunctionDef / AsyncFunctionDef / Lambda / comprehension bodies
      do NOT count (they have their own scopes and can shadow).
    - `**kwargs` spread does NOT silence a named defaulted parameter — named
      params are bound explicitly and NEVER absorbed into `**kwargs`.
    - Escape hatch: `**locals()` in ANY call in the body silences all
      defaulted params for this function (rare but legitimate forwarder)."""
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if any(decorator_name(d) in allow_decorators for d in node.decorator_list):
            continue
        defaulted = defaulted_args(node)
        if not defaulted:
            continue
        names, captures_locals = _collect_load_names_in_scope(node)
        if captures_locals:
            continue
        docstring = ast.get_docstring(node) or ""
        for arg_name in defaulted:
            if arg_name in names:
                continue
            # Carve-out (c): if the docstring mentions the parameter name, treat as
            # documented no-op. Heuristic; loose by design - false negatives are
            # acceptable here and false positives are not.
            if arg_name in docstring:
                continue
            excerpt = (
                f"def {node.name}(...): parameter '{arg_name}' has a default "
                f"but is never referenced in this function's own scope, not "
                f"forwarded, and not named in the docstring"
            )
            violations.append(
                (node.lineno,
                 f"writing-code-9-silently-dropped-param({arg_name})",
                 excerpt)
            )
    return violations


def flatten_string(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = flatten_string(node.left)
        right = flatten_string(node.right)
        if left is not None and right is not None:
            return left + right
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            else:
                return None
        return "".join(parts)
    return None


def deprecation_message_node(call_node):
    """Return the AST node carrying the deprecation message, or None.

    Handles three call shapes:
      - DeprecationWarning(msg) / PendingDeprecationWarning(msg)
      - warnings.warn(msg, DeprecationWarning) / warn(msg, PendingDeprecationWarning)
      - warnings.warn(msg, category=DeprecationWarning)
    """
    func = call_node.func
    func_name = ""
    if isinstance(func, ast.Name):
        func_name = func.id
    elif isinstance(func, ast.Attribute):
        func_name = func.attr
    if func_name in DEPRECATION_WARNING_NAMES and call_node.args:
        return call_node.args[0]
    if func_name == "warn" and call_node.args:
        category = None
        if len(call_node.args) >= 2:
            category = call_node.args[1]
        for kw in call_node.keywords:
            if kw.arg == "category":
                category = kw.value
        if category is None:
            return None
        cat_name = ""
        if isinstance(category, ast.Name):
            cat_name = category.id
        elif isinstance(category, ast.Attribute):
            cat_name = category.attr
        if cat_name in DEPRECATION_WARNING_NAMES:
            return call_node.args[0]
    return None


def check_writing_releases_3(tree):
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        msg_node = deprecation_message_node(node)
        if msg_node is None:
            continue
        msg = flatten_string(msg_node)
        if msg is None:
            continue
        has_anchor = bool(VERSION_RE.search(msg) or DATE_RE.search(msg))
        has_keyword = bool(REMOVAL_KEYWORDS_RE.search(msg))
        if has_anchor and has_keyword:
            continue
        missing = []
        if not has_anchor:
            missing.append("version-or-date")
        if not has_keyword:
            missing.append("removal-keyword")
        excerpt = msg.replace("\n", " ").strip()[:120]
        violations.append(
            (node.lineno,
             f"writing-releases-3-deprecation-no-removal-target(missing={'+'.join(missing)})",
             excerpt)
        )
    return violations


DOCSTRING_NONE_PATTERNS = (
    "or None if",
    "returns None when",
    "returning None if",
    "returning None when",
    "None if not found",
)

LOGGING_CALL_NAMES = {"debug", "info", "warning", "warn", "error", "critical", "exception",
                      "log_warning", "log_error", "log_info", "log_debug"}


def is_logging_call(stmt):
    """True if stmt is an Expr wrapping a Call to a logging-style function."""
    if not isinstance(stmt, ast.Expr):
        return False
    if not isinstance(stmt.value, ast.Call):
        return False
    func = stmt.value.func
    if isinstance(func, ast.Attribute):
        return func.attr in LOGGING_CALL_NAMES
    if isinstance(func, ast.Name):
        return func.id in LOGGING_CALL_NAMES
    return False


def is_silent_terminator(stmt):
    """True if stmt is one of the silent-terminator shapes (Pass / Return None / Return False / Continue).

    M-1 (#766): the None/False check uses `is` identity, not `==` equality.
    Python's `in (None, False)` uses `==`, and `0 == False`, `0.0 == False`,
    `0j == False`. Legitimate typed sentinels like `return 0` (count = 0)
    would otherwise be mis-flagged as silent-swallow."""
    if isinstance(stmt, ast.Pass):
        return True
    if isinstance(stmt, ast.Continue):
        return True
    if isinstance(stmt, ast.Return):
        if stmt.value is None:
            return True
        if isinstance(stmt.value, ast.Constant) and (
            stmt.value.value is None or stmt.value.value is False
        ):
            return True
    return False


def import_flag_pattern(handler):
    """True if the except handler body sets an availability flag (writing-code:8 territory).

    Matches:  except ImportError: <NAME>_AVAILABLE = False  (or = True/False).
    Body must be 1-2 simple Assign statements; carve-out for the optional-import idiom.
    """
    if not handler.type:
        return False
    type_name = ""
    if isinstance(handler.type, ast.Name):
        type_name = handler.type.id
    elif isinstance(handler.type, ast.Attribute):
        type_name = handler.type.attr
    if type_name != "ImportError":
        return False
    for stmt in handler.body:
        if not isinstance(stmt, ast.Assign):
            return False
        for target in stmt.targets:
            if not isinstance(target, ast.Name):
                return False
            if not (target.id.endswith("_AVAILABLE") or target.id.endswith("_INSTALLED")
                    or target.id.startswith("HAS_") or target.id.startswith("_HAS_")):
                return False
    return True


# R3-F8 sibling (#787): writing-code:7 noqa also uses controlled vocabulary.
# Silent-swallow carve-outs typically fall in one of these categories:
# best-effort cleanup, atexit / __del__ / signal handler safety,
# library-bootstrap paths where raising would defeat the loading chain,
# or explicit re-raise-later delayed-signal patterns.
_NOQA_WC7_REASON_KEYWORDS = (
    "cleanup", "best-effort", "unsafe", "signal", "atexit", "handler",
    "shutdown", "finalizer", "destructor",
    "bootstrap", "vendored", "library",
    "reraise-later", "delayed-signal",
)
_NOQA_WC7_WITH_REASON_RE = re.compile(
    r"noqa:\s*writing-code-7\b[^\n]*?\b("
    + "|".join(re.escape(k) for k in _NOQA_WC7_REASON_KEYWORDS)
    + r")\b",
    re.IGNORECASE,
)


def has_noqa_writing_code_7(handler, source_lines):
    """True if the except handler line carries a `# noqa: writing-code-7`
    opt-out AND the comment names a reason (>=4-letter English-shape word
    with a vowel). Bare `# noqa: writing-code-7` is rejected (#771 sibling
    of M-3)."""
    if handler.lineno < 1 or handler.lineno > len(source_lines):
        return False
    line = source_lines[handler.lineno - 1]
    if _NOQA_WC7_WITH_REASON_RE.search(line):
        return True
    if handler.lineno >= 2:
        prev = source_lines[handler.lineno - 2]
        if _NOQA_WC7_WITH_REASON_RE.search(prev):
            return True
    return False


def _is_swallow_scaffold(stmt):
    """m-2 (#771): True if stmt is a swallow-scaffold statement — a logging
    call or a constant-value assignment — that decorates a silent handler
    without actually recovering. Anything else (real cleanup call, function
    call with side effects, complex assign) breaks the pattern."""
    if is_logging_call(stmt):
        return True
    # Assign to a Name with a Constant value: `y = None`, `err = ""`, etc.
    if isinstance(stmt, ast.Assign):
        if all(isinstance(t, ast.Name) for t in stmt.targets):
            if isinstance(stmt.value, ast.Constant):
                return True
    return False


def function_returns_optional_with_documented_none(func_node):
    """True if function's return type is Optional/Union-with-None AND docstring documents None as outcome."""
    if not isinstance(func_node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    rt = func_node.returns
    if rt is None:
        return False
    annotation_text = ast.unparse(rt) if hasattr(ast, "unparse") else ""
    has_optional_annotation = (
        "Optional" in annotation_text
        or "None" in annotation_text
        or annotation_text.endswith("?")
    )
    if not has_optional_annotation:
        return False
    docstring = ast.get_docstring(func_node) or ""
    return any(p in docstring for p in DOCSTRING_NONE_PATTERNS)


def enclosing_function(tree, target_node):
    """Find the FunctionDef/AsyncFunctionDef that contains target_node by lineno descent."""
    candidate = None
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = n.lineno
            end = getattr(n, "end_lineno", None) or start
            if start <= target_node.lineno <= end:
                if candidate is None or start > candidate.lineno:
                    candidate = n
    return candidate


def check_writing_code_7(tree, source_lines):
    """Yield violations for writing-code:7 (silent error swallowing).

    Detects four banned shapes per the rule body's banned-pattern list:
      - Pass
      - single Return None / Return False
      - single Continue
      - logging-call + Return/Continue (audit-log without typed-failure)

    Carve-outs:
      - # noqa: writing-code-7 inline opt-out on the except line
      - except ImportError + availability-flag-set body (writing-code:8 territory)
      - enclosing function returns Optional[T] AND docstring documents None as outcome
    """
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if has_noqa_writing_code_7(node, source_lines):
            continue
        if import_flag_pattern(node):
            continue
        body = node.body
        if not body:
            continue
        is_silent = False
        excerpt_shape = ""
        if len(body) == 1 and is_silent_terminator(body[0]):
            is_silent = True
            excerpt_shape = type(body[0]).__name__
        elif len(body) >= 2 and is_silent_terminator(body[-1]):
            # m-2 (#771): extended from body-len==2 to any length where
            # every earlier statement is a swallow-scaffold (logging call
            # or constant-value assignment). Real cleanup calls break the
            # scaffold and keep the handler silent.
            if all(_is_swallow_scaffold(s) for s in body[:-1]):
                is_silent = True
                # Excerpt shape names whether scaffold was pure-logging or mixed
                if all(is_logging_call(s) for s in body[:-1]):
                    excerpt_shape = f"log+{type(body[-1]).__name__}"
                else:
                    excerpt_shape = f"scaffold+{type(body[-1]).__name__}"
        if not is_silent:
            continue
        # Optional[T]+docstring carve-out applies only to Return None shape.
        if excerpt_shape in ("Return", "log+Return"):
            return_stmt = body[-1]
            if isinstance(return_stmt, ast.Return) and (
                return_stmt.value is None
                or (isinstance(return_stmt.value, ast.Constant) and return_stmt.value.value is None)
            ):
                func = enclosing_function(tree, node)
                if func is not None and function_returns_optional_with_documented_none(func):
                    continue
        # Build excerpt naming the exception type and the body shape.
        exc_name = "<bare>"
        if node.type is not None:
            if isinstance(node.type, ast.Name):
                exc_name = node.type.id
            elif isinstance(node.type, ast.Attribute):
                exc_name = node.type.attr
            elif isinstance(node.type, ast.Tuple):
                exc_name = "(" + ", ".join(
                    e.id if isinstance(e, ast.Name)
                    else (e.attr if isinstance(e, ast.Attribute) else "?")
                    for e in node.type.elts
                ) + ")"
        excerpt = f"except {exc_name}: <{excerpt_shape}>"
        violations.append(
            (node.lineno,
             f"writing-code-7-silent-swallow({excerpt_shape})",
             excerpt)
        )
    return violations


UNBOUNDED_IO_SURFACES = {
    # subprocess
    ("subprocess", "run"),
    ("subprocess", "call"),
    ("subprocess", "check_call"),
    ("subprocess", "check_output"),
    ("Popen", "communicate"),
    ("Popen", "wait"),
    # requests
    ("requests", "get"),
    ("requests", "post"),
    ("requests", "put"),
    ("requests", "delete"),
    ("requests", "head"),
    ("requests", "patch"),
    ("requests", "request"),
    # httpx (same set)
    ("httpx", "get"),
    ("httpx", "post"),
    ("httpx", "put"),
    ("httpx", "delete"),
    ("httpx", "head"),
    ("httpx", "patch"),
    ("httpx", "request"),
    # urllib
    ("request", "urlopen"),
    # socket
    ("socket", "create_connection"),
    # sqlite3
    ("sqlite3", "connect"),
}

# Audit-signal comment heuristic for `timeout=None` carve-out: comment must be
# >=30 chars AND contain at least one identifier-shaped token (length >=4).
AUDIT_COMMENT_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{3,}\b")
AUDIT_COMMENT_MIN_LEN = 30


def _attr_chain(node):
    """Walk an Attribute chain into a tuple of segments, leftmost first.
    `subprocess.run` -> ("subprocess", "run").
    `urllib.request.urlopen` -> ("urllib", "request", "urlopen").
    Returns None if the chain bottoms out at something other than a Name.
    """
    parts = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return tuple(reversed(parts))
    return None


def _extract_import_aliases(tree):
    """m-4 (#771): return (module_aliases, from_imports) for a module.

    - module_aliases[alias] = real_module_name for `import X` / `import X as Y`.
      Bare `import X` maps X -> X. Dotted `import X.Y.Z` binds X and maps X -> X
      (the fully-qualified use `X.Y.Z.func` remains untouched by aliasing).
    - from_imports[bound_name] = (source_module, imported_symbol) for
      `from X import Y [as Z]`. Bare-name calls to Y (or Z) are resolved
      via this dict.
    """
    module_aliases = {}
    from_imports = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                # `import subprocess` -> {'subprocess': 'subprocess'}
                # `import subprocess as sp` -> {'sp': 'subprocess'}
                # `import urllib.request` -> {'urllib': 'urllib'} (X.Y.Z chain untouched)
                bound = alias.asname or alias.name.split(".")[0]
                real = alias.asname and alias.name or alias.name.split(".")[0]
                module_aliases[bound] = real
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                bound = alias.asname or alias.name
                from_imports[bound] = (module, alias.name)
    return module_aliases, from_imports


def _matches_unbounded_io(call_func, module_aliases=None, from_imports=None):
    """True if a Call's func node matches one of UNBOUNDED_IO_SURFACES.

    M-2 (#766): handles `subprocess.Popen(...).communicate()` and
    `Popen(...).wait()` shapes via a special case on the (Popen, <attr>)
    entries.

    m-4 (#771): resolves aliased imports (`import X as Y; Y.foo(...)`)
    and bare-name calls (`from X import foo; foo(...)`) via the two
    import maps built by _extract_import_aliases.
    """
    module_aliases = module_aliases or {}
    from_imports = from_imports or {}

    # m-4: bare-name call (from X import Y case)
    if isinstance(call_func, ast.Name):
        fromspec = from_imports.get(call_func.id)
        if fromspec is not None:
            module, symbol = fromspec
            module_last = module.rsplit(".", 1)[-1] if module else ""
            if (module_last, symbol) in UNBOUNDED_IO_SURFACES:
                return True
        return False

    if not isinstance(call_func, ast.Attribute):
        return False

    chain = _attr_chain(call_func)
    if chain is not None and len(chain) >= 2:
        # m-4: rewrite the leading name through module_aliases before matching.
        # `sp.run(...)` where `import subprocess as sp` -> effective ('subprocess', 'run').
        leading = chain[0]
        real_leading = module_aliases.get(leading, leading)
        effective = tuple(real_leading.split(".")) + chain[1:]
        if len(effective) >= 2 and effective[-2:] in UNBOUNDED_IO_SURFACES:
            return True
        # Also try the original chain (in case module_aliases has stale info).
        if chain[-2:] in UNBOUNDED_IO_SURFACES:
            return True

    # Helper: resolve a name-or-attribute expression to its "real" class name,
    # applying from_imports aliasing so `from X import Foo as Bar` -> `Foo`.
    def _resolve_class_name(expr):
        raw = None
        if isinstance(expr, ast.Attribute):
            raw = expr.attr
        elif isinstance(expr, ast.Name):
            raw = expr.id
        if raw is None:
            return None
        if raw in from_imports:
            _, real_symbol = from_imports[raw]
            return real_symbol
        return raw

    # M-2: X(...).communicate() / X(...).wait() where X is Popen or ends in .Popen
    if call_func.attr in ("communicate", "wait") and isinstance(call_func.value, ast.Call):
        if _resolve_class_name(call_func.value.func) == "Popen":
            return True

    # R3-F3 (#787): Popen(...).stdout.read()/.readline()/.readlines()
    # and .stderr equivalents. call chain shape:
    #   Call(Attribute(read, Attribute(stdout, Call(Popen(...)))))
    STREAM_READ_METHODS = ("read", "readline", "readlines")
    STREAM_ATTRS = ("stdout", "stderr")
    if (call_func.attr in STREAM_READ_METHODS
            and isinstance(call_func.value, ast.Attribute)
            and call_func.value.attr in STREAM_ATTRS
            and isinstance(call_func.value.value, ast.Call)):
        if _resolve_class_name(call_func.value.value.func) == "Popen":
            return True

    # R3-F3 (#787): Session()/Client()/AsyncClient() instance HTTP methods.
    # Chain shape: Call(Attribute(get, Call(Session|Client|AsyncClient(...))))
    HTTP_INSTANCE_METHODS = ("get", "post", "put", "delete", "head", "patch", "request")
    HTTP_CLIENT_CLASSES = ("Session", "Client", "AsyncClient")
    if (call_func.attr in HTTP_INSTANCE_METHODS
            and isinstance(call_func.value, ast.Call)):
        client_name = _resolve_class_name(call_func.value.func)
        if client_name in HTTP_CLIENT_CLASSES:
            return True

    return False


def _audit_comment_present(source_lines, lineno):
    """Look at the call's line and the preceding line for an audit-signal comment.

    Heuristic: comment text >=30 chars containing >=1 identifier-shaped token
    (>=4 chars). Bare `# intentional` or `# see PR` won't match.
    """
    candidates = []
    if 1 <= lineno <= len(source_lines):
        line = source_lines[lineno - 1]
        idx = line.find("#")
        if idx != -1:
            candidates.append(line[idx + 1:].strip())
    if 2 <= lineno <= len(source_lines):
        prev = source_lines[lineno - 2].strip()
        if prev.startswith("#"):
            candidates.append(prev[1:].strip())
    for comment in candidates:
        if len(comment) >= AUDIT_COMMENT_MIN_LEN and AUDIT_COMMENT_IDENT_RE.search(comment):
            return True
    return False


def check_writing_code_15(tree, source_lines):
    """Yield violations for writing-code:15 (unbounded blocking I/O).

    For each Call to a known I/O surface, require either a numeric `timeout`
    kwarg OR `timeout=None` accompanied by an audit-signal comment.

    m-4 (#771): resolves aliased imports (`import X as Y`) and bare-name
    calls (`from X import Y`) via per-module import maps.
    """
    module_aliases, from_imports = _extract_import_aliases(tree)
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not _matches_unbounded_io(node.func, module_aliases, from_imports):
            continue
        timeout_kwarg = None
        for kw in node.keywords:
            if kw.arg == "timeout":
                timeout_kwarg = kw
                break
        # Surface name for excerpt.
        surface = "?"
        if isinstance(node.func, ast.Name):
            # m-4: bare-name call from `from X import Y`
            surface = node.func.id
        elif isinstance(node.func, ast.Attribute):
            chain = _attr_chain(node.func)
            if chain is not None:
                surface = ".".join(chain)
            elif node.func.attr in ("communicate", "wait"):
                # M-2 (#766): Popen(...).communicate/wait chain — chain
                # returns None because it bottoms out at a Call. Rebuild
                # a useful surface name manually.
                popen_expr = node.func.value.func if isinstance(node.func.value, ast.Call) else None
                popen_repr = "Popen"
                if isinstance(popen_expr, ast.Attribute):
                    inner = _attr_chain(popen_expr)
                    if inner is not None:
                        popen_repr = ".".join(inner)
                elif isinstance(popen_expr, ast.Name):
                    popen_repr = popen_expr.id
                surface = f"{popen_repr}(...).{node.func.attr}"
            elif node.func.attr in ("read", "readline", "readlines"):
                # R3-F3 (#787): Popen(...).stdout.read chain surface.
                inner_attr = node.func.value  # Attribute(stdout, Call(Popen))
                popen_call = inner_attr.value if isinstance(inner_attr, ast.Attribute) else None
                popen_expr = popen_call.func if isinstance(popen_call, ast.Call) else None
                popen_repr = "Popen"
                if isinstance(popen_expr, ast.Attribute):
                    inner = _attr_chain(popen_expr)
                    if inner is not None:
                        popen_repr = ".".join(inner)
                elif isinstance(popen_expr, ast.Name):
                    popen_repr = popen_expr.id
                surface = f"{popen_repr}(...).{inner_attr.attr}.{node.func.attr}"
            elif isinstance(node.func.value, ast.Call):
                # R3-F3 (#787): Session()/Client() instance HTTP method surface.
                inner_call = node.func.value
                client_expr = inner_call.func
                client_repr = "?"
                if isinstance(client_expr, ast.Attribute):
                    inner = _attr_chain(client_expr)
                    if inner is not None:
                        client_repr = ".".join(inner)
                elif isinstance(client_expr, ast.Name):
                    client_repr = client_expr.id
                surface = f"{client_repr}(...).{node.func.attr}"
        if timeout_kwarg is None:
            violations.append(
                (node.lineno,
                 "writing-code-15-unbounded-io(missing-timeout)",
                 f"{surface}(...): no timeout kwarg")
            )
            continue
        # timeout=None requires audit-signal comment.
        val = timeout_kwarg.value
        is_none = isinstance(val, ast.Constant) and val.value is None
        if is_none and not _audit_comment_present(source_lines, node.lineno):
            violations.append(
                (node.lineno,
                 "writing-code-15-unbounded-io(timeout-none-no-audit-comment)",
                 f"{surface}(...): timeout=None without audit-signal comment "
                 f"(>=30 chars + identifier-shaped token, naming upstream bound)")
            )
            continue
        # m-5 (#771): timeout=0 is functionally unbounded — the call raises
        # TimeoutExpired / times-out immediately and never bounds work. Reject
        # numeric zero as invalid regardless of type (int/float/complex-zero).
        # Uses `type(val.value) is not bool` to reject the False→0 identity
        # collision (writing-code:7 M-1 discipline applied here).
        is_zero = (
            isinstance(val, ast.Constant)
            and isinstance(val.value, (int, float, complex))
            and type(val.value) is not bool
            and val.value == 0
        )
        if is_zero:
            violations.append(
                (node.lineno,
                 "writing-code-15-unbounded-io(timeout-zero)",
                 f"{surface}(...): timeout=0 is not a bound — the call fails "
                 f"immediately. Pass a positive number.")
            )
            continue
        # R3-F2 (#787): reject non-numeric literal timeouts. `timeout=False`
        # (a bool that is not None), `timeout=()` (empty tuple), and other
        # obviously-invalid literals should not silently pass. requests
        # supports `timeout=(connect, read)` as a 2-tuple of positive numbers;
        # any other tuple shape is invalid.
        if isinstance(val, ast.Constant) and val.value is False:
            violations.append(
                (node.lineno,
                 "writing-code-15-unbounded-io(timeout-invalid-literal)",
                 f"{surface}(...): timeout=False is not a bound. Pass a "
                 f"positive number or `None` with an audit-signal comment.")
            )
            continue
        if isinstance(val, ast.Tuple):
            elts = val.elts
            valid_tuple = (
                len(elts) in (1, 2)
                and all(
                    isinstance(e, ast.Constant)
                    and isinstance(e.value, (int, float))
                    and type(e.value) is not bool
                    and e.value > 0
                    for e in elts
                )
            )
            if not valid_tuple:
                violations.append(
                    (node.lineno,
                     "writing-code-15-unbounded-io(timeout-invalid-tuple)",
                     f"{surface}(...): timeout={ast.unparse(val)} is not a "
                     f"valid bound. Pass a positive number or "
                     f"`timeout=(connect, read)` with positive numbers.")
                )
    return violations


# --- writing-code:4 — Django ORM kwarg validation (v1: same-file models only) ---

# ORM methods whose kwargs (or `defaults={...}` dict literal) are field-name -> value.
ORM_FIELD_KWARG_METHODS = {
    "create", "get_or_create", "update_or_create",
    "filter", "exclude", "get", "update",
}

# Methods where `defaults=` carries a dict literal of field -> value.
ORM_DEFAULTS_METHODS = {"get_or_create", "update_or_create"}

# Django field class name suffix that identifies a field declaration.
_DJANGO_FIELD_SUFFIX = "Field"

# Common Manager-method kwargs that are NOT field names. Kept conservative.
_NON_FIELD_KWARGS = {
    "using", "for_update", "select_for_update", "skip_locked",
    "negate", "defaults", "create_defaults",
}

# Lookup suffixes that decompose `field__lookup` -> field. List is the union
# of Django's built-in lookups; matched as the trailing segment of __-split.
_DJANGO_LOOKUPS = {
    "exact", "iexact", "contains", "icontains", "in", "gt", "gte", "lt", "lte",
    "startswith", "istartswith", "endswith", "iendswith", "range", "date",
    "year", "iso_year", "month", "day", "week", "week_day", "iso_week_day",
    "quarter", "time", "hour", "minute", "second", "isnull", "regex", "iregex",
    "search", "overlap", "contained_by", "len", "intersects", "within",
    "distance_lte", "distance_gte", "dwithin", "covers", "covered_by",
    "crosses", "disjoint", "equals", "touches", "relate", "left", "right",
    "strictly_above", "strictly_below", "bbcontains", "bboverlaps",
}


def _is_django_field_call(value_node):
    """True if an assignment RHS looks like a Django field call (e.g. CharField(...))."""
    if not isinstance(value_node, ast.Call):
        return False
    func = value_node.func
    if isinstance(func, ast.Name):
        return func.id.endswith(_DJANGO_FIELD_SUFFIX)
    if isinstance(func, ast.Attribute):
        return func.attr.endswith(_DJANGO_FIELD_SUFFIX)
    return False


def _collect_django_models(tree):
    """Map of <ClassName> -> set of declared field names, for Django models
    defined IN THE FILE. A class is treated as a Django model if any class-body
    assignment looks like `name = <X>Field(...)`.
    """
    models = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        fields = set()
        for stmt in node.body:
            # Plain assignment: name = Field(...)
            if isinstance(stmt, ast.Assign):
                if not _is_django_field_call(stmt.value):
                    continue
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        fields.add(tgt.id)
            # Annotated assignment: name: T = Field(...)
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                if not _is_django_field_call(stmt.value):
                    continue
                if isinstance(stmt.target, ast.Name):
                    fields.add(stmt.target.id)
        if fields:
            # Implicit pk + standard auto-fields Django adds.
            fields.update({"id", "pk"})
            models[node.name] = fields
    return models


def _orm_call_target(call_node):
    """If `call_node` is `<Model>.objects.<method>(...)`, return (ModelName, method).
    Otherwise return None.
    """
    func = call_node.func
    if not isinstance(func, ast.Attribute):
        return None
    method = func.attr
    if method not in ORM_FIELD_KWARG_METHODS:
        return None
    # func.value should be `<Model>.objects`
    objects_attr = func.value
    if not isinstance(objects_attr, ast.Attribute) or objects_attr.attr != "objects":
        return None
    model_node = objects_attr.value
    if not isinstance(model_node, ast.Name):
        return None
    return (model_node.id, method)


def _field_root(kwarg_name):
    """Decompose `field__lookup__sub` -> `field` if the trailing segments are
    known Django lookups; otherwise return the leading segment as-is.
    Returns None for things that obviously aren't field references (starts with _).
    """
    if not kwarg_name or kwarg_name.startswith("_"):
        return None
    parts = kwarg_name.split("__")
    # Strip trailing known-lookup segments; the leftmost remaining is the field.
    while len(parts) > 1 and parts[-1] in _DJANGO_LOOKUPS:
        parts.pop()
    return parts[0]


def _check_keys_against_model(model_name, declared, keys_with_lineno, file_excerpt):
    """For each (key, lineno) pair, yield a violation if the root field is not
    in `declared`. `file_excerpt` is the prefix used in the message.
    """
    out = []
    for key, lineno in keys_with_lineno:
        if key in _NON_FIELD_KWARGS:
            continue
        root = _field_root(key)
        if root is None:
            continue
        if root not in declared:
            out.append(
                (lineno,
                 "writing-code-4-django-orm-kwarg(unknown-field)",
                 f"{file_excerpt}: unknown field {root!r} on model {model_name!r} "
                 f"(declared fields: {sorted(declared)})")
            )
    return out


def check_writing_code_4_django_orm(tree):
    """Yield violations for ORM kwargs that don't map to declared model fields.

    v1 scope: same-file model resolution only. Calls referencing models defined
    in other files / apps are silently skipped (no false positives from missing
    cross-file resolution).
    """
    models = _collect_django_models(tree)
    if not models:
        return []
    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        target = _orm_call_target(node)
        if target is None:
            continue
        model_name, method = target
        if model_name not in models:
            continue
        declared = models[model_name]
        # Direct kwargs on the call.
        direct_keys = [(kw.arg, kw.lineno) for kw in node.keywords if kw.arg]
        violations.extend(
            _check_keys_against_model(
                model_name, declared, direct_keys,
                f"{model_name}.objects.{method}(...)",
            )
        )
        # `defaults={"field": value, ...}` and `create_defaults={...}` dict
        # literals. R3-F4 (#787): update_or_create also accepts
        # `create_defaults=` which was previously skipped as a non-field kwarg
        # but not descended-into for its dict keys.
        if method in ORM_DEFAULTS_METHODS:
            defaults_kwargs = ("defaults", "create_defaults") if method == "update_or_create" else ("defaults",)
            for kw in node.keywords:
                if kw.arg not in defaults_kwargs:
                    continue
                if not isinstance(kw.value, ast.Dict):
                    continue
                dict_keys = []
                for k in kw.value.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str):
                        dict_keys.append((k.value, k.lineno))
                violations.extend(
                    _check_keys_against_model(
                        model_name, declared, dict_keys,
                        f"{model_name}.objects.{method}({kw.arg}={{...}})",
                    )
                )
    return violations


# ---------------------------------------------------------------------------
# writing-code:8 -- optional-import callsite hygiene (#57)
#
# When a module declares an optional import via the try/import/except-with-flag
# pattern, every public callsite of the imported symbol must be guarded by
# `if <FLAG>: ...` (or its negation) BEFORE the call, so a missing dependency
# produces a clear error rather than a bare NameError at first use.
#
# Detection is single-file only (multi-file re-exports are out of scope; the
# ticket calls them "known scanner gap" tracked at upstream #57 v1.6.2). Fires
# only when both parts of the pattern are present in one module:
#   (a) try / import X ... except (ImportError, ModuleNotFoundError): X_FLAG = ...
#   (b) an Attribute or Call node references X somewhere outside a guarded
#       branch (an `if X_FLAG` / `if not X_FLAG:` conditional or a private
#       helper function whose docstring names the flag as the caller's contract).
#
# Carve-outs:
#   - Callsites inside a private function (leading-underscore name) whose
#     docstring contains "caller must check" or names the flag literally.
#     This matches the writing-code:8 rule body ("Public callsites must check
#     the flag inline; private helpers can defer to their callers only if
#     the docstring documents the contract.").
#   - Callsites inside the try-body that established the flag (obviously
#     guarded — the flag can't be False if we're still in the try block).
# ---------------------------------------------------------------------------

FLAG_PATTERNS = ("_AVAILABLE", "_INSTALLED")
FLAG_PREFIXES = ("HAS_", "_HAS_")


def _is_flag_name(name):
    # str.endswith and str.startswith both accept a tuple natively.
    return name.endswith(FLAG_PATTERNS) or name.startswith(FLAG_PREFIXES)


# R8-F5 (#808): stem-strip vocabulary hoisted to module scope so single-flag
# and multi-flag paths cannot drift. R8-F6 dropped dead suffix entries `_HAS`
# and `_HAS_` because _is_flag_name never accepts a name matching only those.
_FLAG_STEM_PREFIX_STRIPS = ("HAS_", "_HAS_", "_")
_FLAG_STEM_SUFFIX_STRIPS = ("_AVAILABLE", "_INSTALLED")


def _flag_stem(flag_name):
    """Strip a leading HAS_/_HAS_/_ and a trailing _AVAILABLE/_INSTALLED from
    a flag name to expose its module-stem. Idempotent single-pass, first
    prefix-then-suffix. Returns "" if nothing survives."""
    stem = flag_name
    for prefix in _FLAG_STEM_PREFIX_STRIPS:
        if stem.startswith(prefix):
            stem = stem[len(prefix):]
            break
    for suffix in _FLAG_STEM_SUFFIX_STRIPS:
        if stem.endswith(suffix):
            stem = stem[:-len(suffix)]
            break
    return stem


def _name_matches_flag(source_module, flag_name):
    """R8 (#808) + R9-F1 (#810): match a flag's stem to an import's SOURCE
    MODULE. Case-folded comparison. Handles dotted sources: `foo.bar`
    matches `FOO_BAR_AVAILABLE` because both `.` and `_` are normalized
    away when checking the underscore-collapsed alternative.

    Preserves R7-F2 misdirect protection: `re` source, `MRE` stem, no
    match, fail open.
    """
    stem = _flag_stem(flag_name)
    if not stem:
        return False
    stem_fold = stem.casefold()
    src_fold = source_module.casefold()
    if stem_fold == src_fold:
        return True
    # Prefix-source match: `matplotlib.pyplot` is governed by
    # MATPLOTLIB_AVAILABLE, and PySpark submodules are governed by
    # PYSPARK_AVAILABLE. Require a real dotted boundary so R7-F2's
    # `re` + `MRE_AVAILABLE` still does not match.
    if src_fold.startswith(stem_fold + "."):
        return True
    # Normalize both `_` and `.` as separators before collapse.
    def _collapse(s):
        return s.replace("_", "").replace(".", "")
    return _collapse(stem_fold) == _collapse(src_fold)


def _extract_optional_imports(tree):
    """Return dict of imported_name -> flag_name for optional-import patterns
    at module scope. Only matches the tight
        try: import X (or from X import Y)
        <FLAG> = True
        except (ImportError, ...): <FLAG> = False
    shape."""
    result = {}
    if not isinstance(tree, ast.Module):
        return result

    for node in tree.body:
        if not isinstance(node, ast.Try):
            continue
        # Handler must catch ImportError (or subclass)
        catches_import = False
        for h in node.handlers:
            if h.type is None:
                continue
            names = []
            if isinstance(h.type, ast.Name):
                names.append(h.type.id)
            elif isinstance(h.type, ast.Tuple):
                for elt in h.type.elts:
                    if isinstance(elt, ast.Name):
                        names.append(elt.id)
            elif isinstance(h.type, ast.Attribute):
                names.append(h.type.attr)
            if any(n in ("ImportError", "ModuleNotFoundError") for n in names):
                catches_import = True
                break
        if not catches_import:
            continue

        # Find imports + flag assigns in the try body. R8 (#808): record
        # SOURCE MODULE and BINDING NAME separately. R9-F1 (#810): store
        # FULL dotted source path (not just the first segment) so
        # `from foo.bar import baz` can pair with `FOO_BAR_AVAILABLE`.
        # For `import X.Y.Z`, the source is `X.Y.Z` (full) and the binding
        # is `X` (Python's convention — that's what the name binds to).
        #   `import X`              -> binding=X,       source=X
        #   `import X as Y`         -> binding=Y,       source=X
        #   `import X.Y.Z`          -> binding=X,       source=X.Y.Z
        #   `import X.Y.Z as W`     -> binding=W,       source=X.Y.Z
        #   `from A import B`       -> binding=B,       source=A
        #   `from A.B import C`     -> binding=C,       source=A.B
        #   `from A import B as C`  -> binding=C,       source=A
        imports_with_line = []   # list[(binding, source, lineno)]
        flags_with_line = []     # list[(flag_name, lineno)]

        def collect_flag_assigns(stmts):
            for stmt in stmts:
                if isinstance(stmt, ast.Assign):
                    for tgt in stmt.targets:
                        if isinstance(tgt, ast.Name) and _is_flag_name(tgt.id):
                            flags_with_line.append((tgt.id, stmt.lineno))

        for stmt in node.body:
            if isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    full_source = alias.name  # e.g. `matplotlib.pyplot`
                    binding = alias.asname or alias.name.split(".")[0]
                    imports_with_line.append((binding, full_source, stmt.lineno))
            elif isinstance(stmt, ast.ImportFrom):
                full_source = stmt.module or ""
                for alias in stmt.names:
                    binding = alias.asname or alias.name
                    imports_with_line.append(
                        (binding, full_source or binding, stmt.lineno)
                    )
            elif isinstance(stmt, ast.Assign):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name) and _is_flag_name(tgt.id):
                        flags_with_line.append((tgt.id, stmt.lineno))
        # R11 I-1 (#827): optional-import availability flags are often set in
        # the try/except/else success branch rather than the try body.
        collect_flag_assigns(node.orelse)

        if not imports_with_line or not flags_with_line:
            continue

        # Verify at least one handler ALSO assigns a flag from the try body's
        # set (mirror shape). Preserves the "must have paired True/False
        # assigns" gate from the prior implementation.
        handler_flag_names = set()
        for h in node.handlers:
            for stmt in h.body:
                if isinstance(stmt, ast.Assign):
                    for tgt in stmt.targets:
                        if isinstance(tgt, ast.Name) and _is_flag_name(tgt.id):
                            handler_flag_names.add(tgt.id)
        common = {f for f, _ in flags_with_line if f in handler_flag_names}
        if not common:
            continue

        # Sort flags by lineno so positional fallback is well-defined.
        sorted_flags = sorted(
            (fl for fl in flags_with_line if fl[0] in common),
            key=lambda pair: pair[1],
        )
        unique_flags = list({f for f, _ in sorted_flags})

        # Unified pairing (R8/R9): source-group name-match, then guarded
        # positional fallback, then fail-open.
        pending = list(imports_with_line)  # list[(binding, source, lineno)]
        matched = {}                       # binding -> flag
        available_flags = list(unique_flags)

        # Phase 1: source-group name-match. R9-F2 (#810) — group imports
        # by source_module first, then find the single stem-matching flag
        # per source. Bind ALL imports in the group to that flag. This
        # handles `import numpy; import numpy as np` — both share source
        # `numpy`, both bind to `NUMPY_AVAILABLE` from a single flag pool.
        by_source = {}  # source -> [binding, ...]
        for binding, source, _ln in pending:
            by_source.setdefault(source, []).append(binding)

        # R11 I-3 (#827): one availability flag can intentionally cover
        # multiple imports from the same dependency family, e.g. PySpark's
        # `pyspark.sql` and `pyspark.sql.functions` under PYSPARK_AVAILABLE.
        # Bind all imports only if EVERY source stem-matches the sole flag;
        # otherwise preserve R7-F2 fail-open behavior for unrelated sole flags
        # such as `import re` + `MRE_AVAILABLE`.
        if len(available_flags) == 1 and all(
            _name_matches_flag(source, available_flags[0]) for source in by_source
        ):
            for bindings in by_source.values():
                for binding in bindings:
                    matched[binding] = available_flags[0]
            available_flags = []

        phase1_matched_any = False
        for source, bindings in by_source.items():
            hits = [f for f in available_flags if _name_matches_flag(source, f)]
            if len(hits) == 1:
                for binding in bindings:
                    matched[binding] = hits[0]
                available_flags.remove(hits[0])
                phase1_matched_any = True

        remaining = [(b, s, ln) for b, s, ln in pending if b not in matched]

        # Phase 2: positional fallback. R9-F3 (#810) — only fall back if
        # at least one phase-1 match happened AND remaining/flag counts
        # match. If NO stems matched anywhere, positional pairing is
        # unreliable (unrelated flag names could produce wrong-flag
        # suggestions). Preserve the single-flag sole-import case where
        # source stem-matches for aliased/from-import cases (R7-F2
        # protection: `import re` + `MRE_AVAILABLE` — no phase-1 match,
        # sole-flag path checks any_match, fails open).
        if remaining and len(remaining) == len(available_flags):
            if len(available_flags) > 1 and phase1_matched_any:
                # Multi-flag positional fallback only after a phase-1 hit.
                sorted_remaining_imports = sorted(remaining, key=lambda p: p[2])
                sorted_remaining_flags = [f for f, _ in sorted_flags if f in available_flags]
                for (binding, _src, _ln), flag in zip(sorted_remaining_imports, sorted_remaining_flags):
                    matched[binding] = flag
                remaining = []
            elif len(available_flags) == 1:
                # Sole-flag rule: bind all remaining if source stem-matches
                # for any; otherwise fail open (R7-F2 preservation).
                sole_flag = available_flags[0]
                any_match = any(_name_matches_flag(src, sole_flag)
                                for _b, src, _ln in remaining)
                if any_match:
                    for binding, _src, _ln in remaining:
                        matched[binding] = sole_flag
                    remaining = []

        if remaining:
            names = ", ".join(b for b, _s, _ln in remaining)
            print(
                f"scan-ast-warning: writing-code:8 could not pair optional "
                f"imports [{names}] to availability flag(s) "
                f"[{', '.join(available_flags)}] in try block at line "
                f"{node.lineno}; failing open on those imports.",
                file=sys.stderr,
            )

        result.update(matched)
    return result


def _canonical_flag_test_polarity(test, flag_name):
    """Return 'positive' if the test is exactly `FLAG`, 'negative' if exactly
    `not FLAG`, else None. Compound tests (`FLAG and other`, `FLAG or other`,
    `FLAG == True`, attribute access) are NOT canonical — they can't be used
    to prove flag polarity. See F4 in issue #760."""
    if isinstance(test, ast.Name) and test.id == flag_name:
        return "positive"
    if (isinstance(test, ast.UnaryOp)
            and isinstance(test.op, ast.Not)
            and isinstance(test.operand, ast.Name)
            and test.operand.id == flag_name):
        return "negative"
    return None


def _test_implies_flag_truthy(test, flag_name, branch):
    """Given an if-test and which branch was taken ('true' = body executed,
    'false' = else executed), return True iff the flag is guaranteed truthy
    in that branch. See F2 in issue #760: earlier version was branch-blind
    and treated the body of `if not FLAG:` as guarded even though that IS
    the unavailable branch."""
    polarity = _canonical_flag_test_polarity(test, flag_name)
    if polarity is None:
        return False
    # `if FLAG:` body → flag truthy; else → flag falsy
    # `if not FLAG:` body → flag falsy; else → flag truthy
    if polarity == "positive":
        return branch == "true"
    return branch == "false"


def _guarded_by_flag(node, flag_name, guard_stack):
    """True iff the current node is under a canonical if-guard that proves
    flag_name is truthy at this point in the code."""
    for test, branch in guard_stack:
        if _test_implies_flag_truthy(test, flag_name, branch):
            return True
    return False


# Phrases whose presence in a private helper's docstring counts as an
# assertion that the caller has verified the availability flag. Bare mention
# of the flag name is NOT sufficient (F5 in issue #760).
CALLER_CONTRACT_PHRASES = (
    "caller must check",
    "caller must ensure",
    "caller must verify",
    "caller must have checked",
    "caller has checked",
    "caller checks",
    "caller ensures",
    "callers must",
    "requires the caller",
    "assumes the caller",
)


def _private_helper_documents_flag(func, flag_name):
    """True iff func is a leading-underscore function whose docstring both
    names the flag AND asserts (via a caller-contract phrase) that the
    caller has checked it. F5 in issue #760: bare flag mention alone is
    not enough."""
    if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    if not func.name.startswith("_"):
        return False
    doc = ast.get_docstring(func) or ""
    if flag_name not in doc:
        return False
    lower = doc.lower()
    return any(phrase in lower for phrase in CALLER_CONTRACT_PHRASES)


def _terminates_flow(stmts):
    """True if the block ends in a Return/Raise/Continue/Break — establishes an
    early-return invariant for subsequent statements in the enclosing block."""
    if not stmts:
        return False
    last = stmts[-1]
    return isinstance(last, (ast.Return, ast.Raise, ast.Continue, ast.Break))


def _if_establishes_flag(if_node, known_flags):
    """Return the flag-name (str) whose truthiness is established on the
    fall-through path after this if-statement, or None. F3 and F4 in issue
    #760: only canonical shapes count.

    Recognized (establish flag-truthy on fallthrough):
        if not FLAG: <terminator>
        if FLAG: <non-terminator>; else: <terminator>

    Explicitly NOT recognized:
        if FLAG: <terminator>              — fallthrough means FLAG was falsy
        if not FLAG: <non-terminator>; else: <terminator>  — mirrored inverse
        if FLAG and other: <terminator>    — compound doesn't prove polarity
        if FLAG or other: <terminator>     — compound doesn't prove polarity
    """
    if not isinstance(if_node, ast.If):
        return None
    for flag in known_flags:
        polarity = _canonical_flag_test_polarity(if_node.test, flag)
        if polarity is None:
            continue
        body_terminates = _terminates_flow(if_node.body)
        else_terminates = _terminates_flow(if_node.orelse) if if_node.orelse else False
        if polarity == "negative" and body_terminates:
            return flag
        if polarity == "positive" and else_terminates:
            return flag
    return None


def _establish_test(if_node, known_flags):
    """Return a synthetic `FLAG` Name node representing the invariant that
    is guaranteed on the fall-through path after if_node. Requires that
    _if_establishes_flag returned a non-None flag for the same if_node."""
    flag = _if_establishes_flag(if_node, known_flags)
    if flag is None:
        return None
    return ast.Name(id=flag, ctx=ast.Load())


def check_writing_code_8(tree):
    optional = _extract_optional_imports(tree)
    if not optional:
        return []

    violations = []

    class Visitor(ast.NodeVisitor):
        def __init__(self):
            self.guard_stack = []
            self.func_stack = []
            # Skip the try/except body where the flag was established
            self.skip_ranges = []

        def visit_Try(self, node):
            # If this try/except sets a flag we're tracking, its try body is safe
            # (the flag can't be False inside the try where imports succeeded).
            # R11 I1 (#837): the success flag may be assigned in `else`, so use
            # both the try body and else body when deciding whether this Try is
            # an optional-import block, but skip only the try body range.
            try_sets_tracked_flag = False
            for stmt in list(node.body) + list(node.orelse):
                if isinstance(stmt, ast.Assign):
                    for tgt in stmt.targets:
                        if isinstance(tgt, ast.Name) and tgt.id in optional.values():
                            try_sets_tracked_flag = True
            if try_sets_tracked_flag:
                self.skip_ranges.append((node.body[0].lineno if node.body else node.lineno,
                                        node.body[-1].end_lineno if node.body and hasattr(node.body[-1], 'end_lineno') else node.lineno))
            self.generic_visit(node)

        def visit_If(self, node):
            self.guard_stack.append((node.test, 'true'))
            for stmt in node.body:
                self.visit(stmt)
            self.guard_stack.pop()
            self.guard_stack.append((node.test, 'false'))
            for stmt in node.orelse:
                self.visit(stmt)
            self.guard_stack.pop()

        def _visit_block(self, stmts):
            """Walk a statement block with early-return-establishes-invariant semantics.

            When encountering `if not FLAG: raise/return`, treat FLAG as
            established for the REMAINDER of this block, but NOT while
            visiting the if-body itself (the body is the unavailable branch;
            F2 in issue #760). Same for `if FLAG: ok; else: raise/return`.

            F3/F4 (#760): polarity + shape are enforced via
            _if_establishes_flag; positive-early-return and compound tests
            no longer establish the flag."""
            established_count = 0
            known_flags = list(optional.values())
            for stmt in stmts:
                # Visit the statement FIRST — inside its own body, the flag
                # is not yet known truthy.
                self.visit(stmt)
                # THEN push the invariant for subsequent statements in this
                # block (fall-through semantic).
                if isinstance(stmt, ast.If):
                    virtual_test = _establish_test(stmt, known_flags)
                    if virtual_test is not None:
                        self.guard_stack.append((virtual_test, "true"))
                        established_count += 1
            for _ in range(established_count):
                self.guard_stack.pop()

        def visit_FunctionDef(self, node):
            self.func_stack.append(node)
            # Visit the function body with early-return semantics
            for arg_node in [*node.args.defaults, *node.args.kw_defaults]:
                if arg_node is not None:
                    self.visit(arg_node)
            self._visit_block(node.body)
            self.func_stack.pop()

        def visit_AsyncFunctionDef(self, node):
            self.visit_FunctionDef(node)

        def _check_name_usage(self, name_node, used_name):
            if used_name not in optional:
                return
            flag = optional[used_name]

            # Skip if inside the try-body that set the flag
            for lo, hi in self.skip_ranges:
                if lo <= name_node.lineno <= hi:
                    return

            # Skip if guarded
            if _guarded_by_flag(name_node, flag, self.guard_stack):
                return

            # Skip if inside a private helper whose docstring names the flag
            if self.func_stack and _private_helper_documents_flag(self.func_stack[-1], flag):
                return

            violations.append((
                name_node.lineno,
                "writing-code-8",
                f"unguarded use of optional import '{used_name}'; expected 'if {flag}:' guard before this callsite",
            ))

        def visit_Attribute(self, node):
            # X.foo -> value is Name(X); flag lookup key = X
            if isinstance(node.value, ast.Name):
                self._check_name_usage(node.value, node.value.id)
            self.generic_visit(node)

        def visit_Call(self, node):
            # X(...) -> func is Name(X)
            if isinstance(node.func, ast.Name):
                self._check_name_usage(node.func, node.func.id)
            self.generic_visit(node)

    Visitor().visit(tree)
    return violations


# ---------------------------------------------------------------------------
# writing-tests:5 -- untested exception handlers (#56)
#
# For each `except` block in production code, verify at least one test file
# names the same exception class in a `pytest.raises(X)` / `assertRaises(X)` /
# `with raises(X):` form. Cross-file: needs to open the test-file counterpart
# to the source file being scanned.
#
# Source-to-test mapping (mirrors the affected-tests gate heuristic):
#   For source `<pkg>/X.py`:
#     tests/test_X.py
#     tests/test_X_*.py            (glob)
#     tests/<pkg>/test_X.py
#     <pkg>/tests/test_X.py
#
# Carve-outs (out of scope; not flagged):
#   - except inside a `finally` cleanup block
#   - except in `__del__` or signal handlers
# Both are detected by simple ancestry check + name check.
#
# Exception-class name matching:
#   Allow short-name match. `requests.exceptions.RequestException` matches
#   `RequestException` in a test that imports the short form. Match on the
#   last dotted component only (which is the typical import shape).
# ---------------------------------------------------------------------------

def _extract_except_class_names(tree):
    """Yield (lineno, class_name) for each except-handler that names a class.
    Bare `except:` and `except Exception:` are still yielded; the caller
    decides what to skip. Nested inside FunctionDef / ClassDef bodies is
    fine; we walk the whole tree."""
    results = []
    # R3-F5 (#787): walk both `ast.Try` and `ast.TryStar` (PEP 654 exception
    # groups, `try/except*`). Both carry the same `.handlers` list shape.
    try_types = (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
    for node in ast.walk(tree):
        if not isinstance(node, try_types):
            continue
        # Skip the try if it's inside a finally-body of an ancestor Try (rare
        # but the carve-out for finally-best-effort applies). We approximate
        # by scanning the tree for parents; too expensive to be exact.
        for handler in node.handlers:
            if handler.type is None:
                results.append((handler.lineno, ""))
                continue
            names = []
            if isinstance(handler.type, ast.Name):
                names.append(handler.type.id)
            elif isinstance(handler.type, ast.Attribute):
                # requests.exceptions.RequestException -> last segment
                names.append(handler.type.attr)
            elif isinstance(handler.type, ast.Tuple):
                for elt in handler.type.elts:
                    if isinstance(elt, ast.Name):
                        names.append(elt.id)
                    elif isinstance(elt, ast.Attribute):
                        names.append(elt.attr)
            for name in names:
                results.append((handler.lineno, name))
    return results


def _repository_root(directory):
    root = Path(directory).resolve()
    while root.parent != root and not (root / '.git').exists():
        root = root.parent
    return root if (root / '.git').exists() else None


def _unique_map_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate test map key: ' + key)
        result[key] = value
    return result


def _mapped_test_files(root, src=None):
    """Validate versioned, stdlib-only evidence locations in the selected repo."""
    mapped = []
    config_path = root / '.claude/scanner-test-map.json'
    if config_path.exists():
        try:
            document = json.loads(config_path.read_text(encoding='utf-8'), object_pairs_hook=_unique_map_pairs)
            if (not isinstance(document, dict) or set(document) != {'schema_version', 'source_to_tests'}
                    or type(document['schema_version']) is not int or document['schema_version'] != 1
                    or not isinstance(document['source_to_tests'], dict)):
                raise ValueError('test_map requires schema_version 1 and a source_to_tests object')
            for source, tests in document['source_to_tests'].items():
                if not isinstance(tests, list) or not tests or not all(isinstance(t, str) for t in tests):
                    raise ValueError('test_map values must be nonempty path arrays')
                for relative in [source, *tests]:
                    path = Path(relative)
                    if (path.is_absolute() or '..' in path.parts or relative != path.as_posix()
                            or path.suffix != '.py'):
                        raise ValueError('test_map paths must be canonical repository-relative Python paths')
                    target = root / path
                    if not target.is_file() or not target.resolve().is_relative_to(root):
                        raise ValueError('test_map input is missing or outside the selected snapshot: ' + relative)
                if src is not None and source == src.relative_to(root).as_posix():
                    mapped.extend(root / test for test in tests)
        except (OSError, ValueError) as error:  # noqa: writing-tests-5 bootstrap mapping input/cause fixtures in bin/_test/scanner_source_test.py
            raise ScanInputError(f'{config_path}:0:scan-ast-config-error: {error}') from error
    return mapped



def _absolute_test_imports(data, path):
    """Return unconditional top-level imports. Invalid Python cannot establish a candidate."""
    modules = set()
    tree = ast.parse(data.decode('utf-8'), filename=str(path))
    compile(tree, str(path), 'exec', dont_inherit=True)
    for node in tree.body:
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules.add(node.module)
    return modules


def _collect_test_imports(root):
    """Index top-level absolute imports in conventional tests without executing repository code.

    Optional discovery has a bounded budget. Larger suites can use the authored
    map or existing filenames; an incomplete traversal never supplies evidence.
    """
    tests = root / 'tests'
    if tests.is_symlink() or not tests.is_dir():
        return {}
    index = {}
    pending = [tests]
    invalid = 0
    entries_left, bytes_left = 8192, 8 * 1024 * 1024
    while pending:
        directory = pending.pop()
        if (directory / '.git').exists():
            continue
        with os.scandir(directory) as entries:
            for entry in entries:
                entries_left -= 1
                if entries_left < 0:
                    return {}
                if entry.is_dir(follow_symlinks=False):
                    if not entry.name.startswith('.') and entry.name != '__pycache__':
                        pending.append(Path(entry.path))
                elif (entry.name.startswith('test_') and entry.name.endswith('.py')
                      and entry.is_file(follow_symlinks=False)):
                    path = Path(entry.path)
                    with path.open('rb') as stream:
                        data = stream.read(min(256 * 1024, bytes_left) + 1)
                    bytes_left -= len(data)
                    if bytes_left < 0:
                        return {}
                    if len(data) > 256 * 1024:
                        continue
                    try:
                        modules = _absolute_test_imports(data, path)
                    except (SyntaxError, ValueError, RecursionError):
                        invalid += 1
                        continue
                    for module in modules:
                        index.setdefault(module, []).append(path)
    if invalid:
        print(f'Test discovery skipped {invalid} invalid optional Python test(s).', file=sys.stderr)
    return index


def _test_import_index(root):
    # Cache the empty result too: a late read failure must not rescan a large
    # test tree for every changed source in the same invocation.
    try:
        return _collect_test_imports(root)
    except OSError as error:
        print(f'Optional test discovery unavailable: {error}', file=sys.stderr)
        return {}


def _test_files_for_source(source_path, import_index=_test_import_index):
    """Return candidate test files for a source file, per the affected-tests
    heuristic. Returns a list of pathlib.Path objects that exist on disk.

    F6 (#760): namespaced layouts are now mirrored. For source
    `<root>/pkg/sub/thing.py`, we look under `<root>/tests/pkg/sub/test_thing.py`
    as well as the shallower locations."""
    src = Path(source_path).resolve()
    stem = src.stem
    root = _repository_root(src.parent)
    if root is None:
        return []

    mapped = _mapped_test_files(root, src)

    candidates = mapped + [
        root / "tests" / f"test_{stem}.py",
        root / "tests" / src.parent.name / f"test_{stem}.py",
        src.parent / "tests" / f"test_{stem}.py",
        src.parent.parent / "tests" / f"test_{stem}.py",
    ]
    # F6: mirror the source's relative path under `tests/`. For
    # `<root>/pkg/sub/thing.py`, add `<root>/tests/pkg/sub/test_thing.py` plus
    # every prefix (`<root>/tests/pkg/test_thing.py`, `<root>/tests/sub/...`).
    # root was found by walking this resolved path's ancestors.
    rel_parent = src.parent.relative_to(root)
    parts = rel_parent.parts
    for i in range(len(parts) + 1):
        candidates.append(root / "tests" / Path(*parts[:i]) / f"test_{stem}.py")
    # Glob for test_X_*.py in tests/ (both the flat root and the mirrored dir)
    if (root / "tests").is_dir():
        candidates.extend(sorted((root / "tests").glob(f"test_{stem}_*.py")))
        mirror_dir = root / "tests" / rel_parent
        if mirror_dir.is_dir():
            candidates.extend(sorted(mirror_dir.glob(f"test_{stem}_*.py")))

    # Repository tooling often keeps tests beside its source under _test.
    for directory in (src.parent / '_test', root / 'bin/_test', root / 'hooks/_test'):
        candidates.extend([directory / f'{stem}_test.py', directory / f'test_{stem}.py'])

    # Deduplicate while preserving order
    seen = set()
    unique = []
    for p in candidates:
        rp = p.resolve() if p.exists() else p
        if rp in seen:
            continue
        seen.add(rp)
        unique.append(p)
    existing = [p for p in unique if p.is_file()]
    if existing or src.stem == '__init__':
        return existing

    # Infer only unambiguous regular packages in root and src layouts.
    parts = [src.stem]
    directory = src.parent
    while directory != root and (directory / '__init__.py').is_file():
        parts.insert(0, directory.name)
        directory = directory.parent
    if (len(parts) < 2 or not all(name.isidentifier() for name in parts)
            or directory not in (root, root / 'src')):
        return []
    if (src.with_suffix('') / '__init__.py').is_file():
        return []
    alternate = root / 'src' if directory == root else root
    for name in parts:
        alternate /= name
        if alternate.with_suffix('.py').is_file() or (alternate / '__init__.py').is_file():
            return []
    return sorted(import_index(root).get('.'.join(parts), []))


def _yield_class_names_from(node):
    """Extract class-name-shaped identifiers from an AST expression node.

    Handles the shapes commonly seen in `pytest.raises(...)` first-arg:
    - Name(ConnectionError) -> "ConnectionError"
    - Attribute(requests.exceptions.RequestException) -> "RequestException"
    - Tuple((ExcA, ExcB)) -> "ExcA", "ExcB"
    - Subscript(Optional[Foo]) -> yields whatever inside the slice resolves to
      (m-3 #771)
    - Starred(*exc_tuple) -> conservative: yields nothing (the tuple's
      contents are not statically visible from this call site)
    Nested combinations are recursed into so `Optional[Tuple[A, B]]` yields
    both A and B."""
    if isinstance(node, ast.Name):
        yield node.id
    elif isinstance(node, ast.Attribute):
        yield node.attr
    elif isinstance(node, ast.Tuple):
        for elt in node.elts:
            yield from _yield_class_names_from(elt)
    elif isinstance(node, ast.Subscript):
        # m-3: Optional[Foo], List[Foo], Tuple[A, B], Union[A, B] — descend
        # into the slice (a Name/Tuple/etc in modern Python; Index-wrapper
        # in Python <3.9 but ast normalizes it away for our targets).
        sub = node.slice
        # Python 3.9+: slice is the value directly; older versions used ast.Index.
        if isinstance(sub, ast.Index):  # pragma: no cover — legacy path
            sub = sub.value
        yield from _yield_class_names_from(sub)
    elif isinstance(node, ast.Starred):
        # *exc_tuple — the tuple's contents are not statically resolvable
        # from this call site. Yield nothing rather than fabricate a match.
        return


def _iter_call_arg_class_names(call_node):
    """Yield class-name-shaped identifiers from a Call's positional args.
    m-3 (#771): now recurses into Subscript (Optional[X], Union[A, B]) and
    tolerates Starred (yields nothing rather than crash). Kept as the
    public entry point; the recursion is in _yield_class_names_from."""
    for arg in call_node.args:
        yield from _yield_class_names_from(arg)


def _test_ast_covers_exception(test_path, exc_class):
    """F7 (#760): parse the test file as AST and look for actual call nodes
    to pytest.raises / raises / assertRaises / self.assertRaises whose first
    positional arg names `exc_class`. Comments and TODOs cannot satisfy
    coverage because they are not in the AST.

    Returns True if such a call is found. Unreadable/unparseable required test
    inputs raise ScanInputError so the caller cannot report a complete scan."""
    if not exc_class:
        return False
    try:
        source = test_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:  # noqa: writing-tests-5 bootstrap related-file input/cause fixtures in bin/_test/scanner_source_test.py
        raise ScanInputError(f"{test_path}:0:scan-ast-error: test file unreadable: {e}") from e
    try:
        tree = ast.parse(source, filename=str(test_path))
    except SyntaxError as e:  # noqa: writing-tests-5 bootstrap related-test syntax fixture in bin/_test/scanner_source_test.py
        raise ScanInputError(f"{test_path}:{e.lineno or 0}:scan-ast-syntax-error: test file unparseable: {e.msg}") from e

    RAISES_NAMES = ("raises", "assertRaises", "assertRaisesRegex")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        # Match: raises(X), assertRaises(X)
        if isinstance(func, ast.Name) and func.id in RAISES_NAMES:
            if exc_class in _iter_call_arg_class_names(node):
                return True
        # Match: pytest.raises(X), self.assertRaises(X), any.assertRaises(X)
        elif isinstance(func, ast.Attribute) and func.attr in RAISES_NAMES:
            if exc_class in _iter_call_arg_class_names(node):
                return True
    return False


# Back-compat alias: earlier revisions used a grep-based helper; the AST
# version is strictly stricter (rejects comments/TODOs) and is the correct
# implementation of writing-tests:5's coverage predicate.
_test_file_covers_exception = _test_ast_covers_exception


# R3-F8 (#787): noqa reason must contain a keyword from a controlled
# vocabulary aligned with the rule text's two carve-out categories
# (finally-cleanup and destructor/signal-handler safety). The vowel-only
# heuristic (M-3) accepted sneaky placeholder text like `pass throughthrough`
# where "through" is a real 7-letter word with vowels but conveys no
# category signal. Controlled vocabulary rejects placeholder abuses.
_NOQA_WT5_REASON_KEYWORDS = (
    "cleanup", "finally", "finalizer", "destructor", "shutdown",
    "signal", "handler", "atexit",
    "bootstrap", "vendored", "library",
    "best-effort", "unsafe", "cannot-induce", "not-induceable",
)
_NOQA_WT5_REASON_KEYWORDS_RE = re.compile(
    r"noqa:\s*writing-tests-5\b[^\n]*?\b("
    + "|".join(re.escape(k) for k in _NOQA_WT5_REASON_KEYWORDS)
    + r")\b",
    re.IGNORECASE,
)


def _is_carveout_handler(handler_lineno, source_lines):
    """True if the except handler carries a carve-out comment on the same or
    preceding line naming why no test exists.

    F8 (#760): `noqa: writing-tests-5` requires at least 3 chars of non-
    whitespace reason text following it on the same comment. Bare
    `# noqa: writing-tests-5` is rejected; rule text requires a one-line
    comment naming why no test exists."""
    if handler_lineno < 1 or handler_lineno > len(source_lines):
        return False
    line = source_lines[handler_lineno - 1]
    if _NOQA_WT5_REASON_KEYWORDS_RE.search(line):
        return True
    if handler_lineno >= 2:
        prev = source_lines[handler_lineno - 2]
        if _NOQA_WT5_REASON_KEYWORDS_RE.search(prev):
            return True
    return False


def check_writing_tests_5(tree, source_lines, source_path, import_index=_test_import_index):
    """Cross-file check: every except handler needs a test that names its class."""
    # Skip if source path IS a test file (rule is for production code)
    if _is_test_path(source_path):
        return []

    # Skip if source has no except blocks at all
    handlers = _extract_except_class_names(tree)
    handlers = [(ln, cls) for ln, cls in handlers if cls]  # drop bare except:
    if not handlers:
        return []

    # Drop handlers that carry an explicit noqa carve-out before deciding
    # whether to emit the no-test-file fire; a file whose every except is
    # carved out should stay silent.
    handlers = [(ln, cls) for ln, cls in handlers
                if not _is_carveout_handler(ln, source_lines)]
    if not handlers:
        return []

    test_files = _test_files_for_source(source_path, import_index)
    if not test_files:
        # No test file exists for this source. Fire once per file rather
        # than once per except (avoid noise) — the fix is to add a test
        # file, not to comment N except lines.
        return [(handlers[0][0], "writing-tests-5",
                 f"source has {len(handlers)} except block(s) but no test file found "
                 f"(looked in tests/, {Path(source_path).parent}/tests/, ...)")]

    violations = []
    for lineno, exc_class in handlers:
        # Any test file covers it?
        covered = any(_test_file_covers_exception(tp, exc_class) for tp in test_files)
        if not covered:
            violations.append((
                lineno, "writing-tests-5",
                f"except {exc_class}: no matching pytest.raises({exc_class}) in "
                f"{', '.join(str(p.name) for p in test_files)}",
            ))
    return violations


# Test-path detection. m-6 (#771): earlier version used substring match on
# "test_", which false-positive'd on `tester_lib.py`, `tests_helper.py`,
# `test_bench.py`. The `test_` marker must anchor at a path-segment boundary
# (start of the basename or after a slash), not appear anywhere in the path.
TEST_PATH_DIR_SEGMENTS = ("/tests/", "/test/")
TEST_PATH_SUFFIXES = ("_test.py",)


def _is_test_path(path):
    """True iff path is under a test directory or its basename starts with
    `test_` or ends with `_test.py`. Substring occurrences of `test_` mid-
    basename (e.g., `tester_lib.py`) do NOT count."""
    p = str(path)
    if any(seg in p for seg in TEST_PATH_DIR_SEGMENTS):
        return True
    # Handle paths that START with a test directory (no leading slash).
    if p.startswith("tests/") or p.startswith("test/"):
        return True
    basename = Path(p).name
    if basename.startswith("test_"):
        return True
    if any(basename.endswith(suf) for suf in TEST_PATH_SUFFIXES):
        return True
    return False


# ---------------------------------------------------------------------------
# writing-tests:1 -- tests that cannot fail (#1939)
#
#   no-assertion     a collected test with nothing in it that can fail it
#   always-true      an assertion whose truth does not depend on any code
#   patched-subject  the only code the test calls is the function it patched
#
# Source is parsed, never executed. Whether an assertion is reached, or is
# strong enough to notice a wrong result, needs execution and is not covered.
# ---------------------------------------------------------------------------

_FUNCTION_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)
_TEST_NAME_RE = re.compile(r"^test(?:_|[A-Z0-9]|$)")
_TEST_CLASS_RE = re.compile(r"^Test|(?:Test|Tests|TestCase|TestMixin|TestBase)$")
# `assert` anywhere in a name covers self.assertX, mock.assert_*, numpy and
# pandas testing helpers, and project helpers such as _assert_round_trip.
# validate_*/verify_* callables report failure by raising; one whose returned
# verdict is ignored is a known miss.
_ASSERTING_NAME_RE = re.compile(r"assert(?!ionerror)|(?:^|_)(?:validate|verify)(?:_|$)", re.IGNORECASE)
_ASSERTING_NAMES = {"raises", "warns", "deprecated_call", "fail", "expect", "check_estimator", "check_returncode",
                    "fnmatch_lines", "no_fnmatch_line", "raise_for_status", "re_match_lines", "should_receive",
                    # pytest-regressions fixtures
                    "data_regression", "dataframe_regression", "file_regression", "image_regression",
                    "ndarrays_regression", "num_regression"}
# The decorator supplies the check: properties, scenarios and image comparisons.
_CHECKING_DECORATORS = {"given", "scenario", "mpl_image_compare", "image_comparison", "check_figures_equal"}
_TEARDOWN_NAMES = {"tearDown", "asyncTearDown", "tearDownClass", "teardown_method", "teardown_class"}
_SETUP_NAMES = {"setUp", "asyncSetUp", "setUpClass", "setup_method", "setup_class"}
_NOQA_WT1_RE = re.compile(r"#\s*noqa:\s*(?:[\w:-]+\s*,\s*)*writing-tests[-:]1(?![0-9])(?:-[a-z][a-z-]*)?(.*)", re.IGNORECASE)


def _is_test_code_path(path):
    """Test paths, plus the `_test/` directories repository tooling uses."""
    return _is_test_path(path) or "_test" in Path(path).parts


def _last_name(node):
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _decorator_names(node):
    return {decorator_name(item).rsplit(".", 1)[-1] for item in node.decorator_list}


def _collected_tests(tree, path):
    """Yield (test function, enclosing class or None) for tests a runner collects.

    pytest collects functions and Test classes from test_*.py and *_test.py.
    Other files, such as script-style suites, count only through TestCase."""
    name = Path(path).name
    collected_file = name.startswith("test_") or name.endswith("_test.py")
    pending = [(node, None) for node in tree.body]
    while pending:
        node, owner = pending.pop(0)
        if isinstance(node, _FUNCTION_TYPES):
            if (_TEST_NAME_RE.search(node.name) and "fixture" not in _decorator_names(node)
                    and (owner is not None or collected_file)):
                yield node, owner
        elif isinstance(node, ast.ClassDef):
            bases = [_last_name(base) for base in node.bases]
            names = [node.name, *bases] if collected_file else [base for base in bases if base.endswith("TestCase")]
            if any(_TEST_CLASS_RE.search(name) for name in names):
                pending.extend((child, node) for child in node.body)
        elif isinstance(node, (ast.If, ast.Try)):
            pending.extend((child, owner) for child in ast.iter_child_nodes(node)
                           if isinstance(child, ast.stmt))


def _marks(node):
    """Return decorator and pytestmark expressions on a test, class or module."""
    found = list(getattr(node, "decorator_list", ()))
    if not isinstance(node, _FUNCTION_TYPES):
        for item in node.body:
            if isinstance(item, ast.Assign) and any(_last_name(target) == "pytestmark" for target in item.targets):
                found.extend(item.value.elts if isinstance(item.value, (ast.List, ast.Tuple)) else [item.value])
    return found


def _mark_names(marks):
    return {decorator_name(mark).rsplit(".", 1)[-1] for mark in marks}


def _string_arguments(call):
    return {item.value for item in call.args if isinstance(item, ast.Constant) and isinstance(item.value, str)}


def _support_modules(tree, path):
    """Return existing test-side files this test file loads helpers from.

    Production modules are left out: a test that only calls production code
    still has to say what it expects."""
    path = Path(path).resolve()
    root = _repository_root(path.parent)
    if root is None:
        return []
    folders = [folder for folder in path.parents if folder == root or root in folder.parents]
    found = [folder / "conftest.py" for folder in folders]

    def add(parts, search=folders):
        for folder in search:
            found.extend([folder / ("/".join(parts) + ".py"), folder.joinpath(*parts, "__init__.py")])

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name.split("."))
        elif isinstance(node, ast.ImportFrom):
            parts = node.module.split(".") if node.module else []
            search = folders[node.level - 1:node.level] if node.level else folders
            for extra in [[], *([alias.name] for alias in node.names if alias.name != "*")]:
                if parts + extra:
                    add(parts + extra, search)
        elif isinstance(node, ast.Call) and _last_name(node.func) == "spec_from_file_location":
            for part in ast.walk(node):
                if isinstance(part, ast.Constant) and str(part.value).endswith(".py"):
                    add([str(part.value)[:-3].lstrip("/")])
    return [item for item in dict.fromkeys(found) if item != path and item.is_file()
            and (item.name == "conftest.py" or _is_test_code_path(item.relative_to(root)))]


@lru_cache(maxsize=None)
def _support_finder(path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeDecodeError, SyntaxError) as e:  # noqa: writing-tests-5 bootstrap broken helper CLI fixture in bin/_test/scanner_source_test.py
        raise ScanInputError(f"{path}:0:scan-ast-error: test helper unusable: {e}") from e
    return _AssertionFinder(tree, path)


class _AssertionFinder:
    """Decide whether a test, or test-side code it refers to, can fail it."""

    def __init__(self, tree, path):
        self.tree, self.path = tree, path
        self.definitions = {}
        for node in ast.walk(tree):
            if isinstance(node, (*_FUNCTION_TYPES, ast.ClassDef)):
                self.definitions.setdefault(node.name, []).append(node)
                for item in node.decorator_list:
                    if isinstance(item, ast.Call) and _last_name(item.func) == "fixture":
                        for alias in (word.value for word in item.keywords if word.arg == "name"):
                            self.definitions.setdefault(getattr(alias, "value", None), []).append(node)
        self.facts = {}
        self.cannot_fail = set()

    @cached_property
    def reachable(self):
        """This file first, then every test-side file it loads helpers from."""
        finders = [self]
        for finder in finders:
            for path in _support_modules(finder.tree, finder.path):
                if all(path != Path(item.path).resolve() for item in finders):
                    finders.append(_support_finder(path))
        return finders

    def _autouse_checks(self, scope):
        """True when an autouse fixture of this class or file asserts after the test.

        One in conftest.py does not count: it would excuse every test below it."""
        for node in scope.body:
            if not (isinstance(node, _FUNCTION_TYPES) and any(
                    isinstance(item, ast.Call) and _last_name(item.func) == "fixture"
                    and any(word.arg == "autouse" and getattr(word.value, "value", False) for word in item.keywords)
                    for item in node.decorator_list)):
                continue
            resumed = [item.lineno for item in ast.walk(node) if isinstance(item, ast.Yield)]
            after = [item for item in ast.walk(node) if resumed and getattr(item, "lineno", 0) > resumed[0]]
            if any(isinstance(item, ast.Assert) or _ASSERTING_NAME_RE.search(_last_name(item))
                   or any(self.can_fail(target) for target in self.definitions.get(_last_name(item), ()))
                   for item in after):
                return True
        return False

    def test_can_fail(self, function, owner, module):
        """Include checks a test receives from its class, marks and fixtures."""
        if self.can_fail(function) or self._autouse_checks(module):
            return True
        names, classes, seen = set(), [owner] if owner else [], set()
        marks = [*_marks(function), *_marks(module)]
        while classes:
            current = classes.pop()
            if id(current) in seen:
                continue
            seen.add(id(current))
            marks.extend(_marks(current))
            if self._autouse_checks(current):
                return True
            for item in current.body:
                if isinstance(item, _FUNCTION_TYPES) and item.name in _TEARDOWN_NAMES and self.can_fail(item):
                    return True
                if isinstance(item, _FUNCTION_TYPES) and item.name in _SETUP_NAMES:
                    names.update(_last_name(part) for call in ast.walk(item) if isinstance(call, ast.Call)
                                 and _last_name(call.func) in {"addCleanup", "addClassCleanup"} for part in call.args)
            for base in current.bases:
                classes.extend(node for finder in self.reachable for node in
                               finder.definitions.get(_last_name(base), ()) if isinstance(node, ast.ClassDef))
        for mark in marks:
            if isinstance(mark, ast.Call) and _last_name(mark.func) == "usefixtures":
                names |= _string_arguments(mark)
        return any(_ASSERTING_NAME_RE.search(name) for name in names) or any(
            self.can_fail(node) for finder in self.reachable for name in names
            for node in finder.definitions.get(name, ()))

    def can_fail(self, node):
        """Search everything the node refers to, in this file and its helpers."""
        visited, queue = {id(node)}, [(self, node)]
        while queue:
            finder, current = queue.pop()
            if id(current) in self.cannot_fail:
                continue
            if id(current) not in finder.facts:
                finder.facts[id(current)] = finder._inspect(current)
            direct, names = finder.facts[id(current)]
            if direct:
                return True
            for source in finder.reachable:
                for name in names & source.definitions.keys():
                    for target in source.definitions[name]:
                        if id(target) not in visited:
                            visited.add(id(target))
                            queue.append((source, target))
        self.cannot_fail |= visited
        return False

    def _inspect(self, root):
        """Return (can itself fail the test, every name it refers to)."""
        names = set()
        if isinstance(root, _FUNCTION_TYPES):
            # Arguments name fixtures, which may assert in setup or teardown.
            names.update(item.arg for item in [*root.args.posonlyargs, *root.args.args, *root.args.kwonlyargs])
        pending = [(child, False) for child in ast.iter_child_nodes(root)]
        while pending:
            node, nested = pending.pop()
            if isinstance(node, ast.Assert) or (isinstance(node, ast.Call) and self._escalates(node)):
                return True, names
            if isinstance(node, ast.Raise) and node.exc is not None:
                raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
                if not nested or _last_name(raised) == "AssertionError":
                    return True, names
            if isinstance(node, ast.Expr) and isinstance(node.value, (ast.Name, ast.Attribute)):
                continue  # `mock.assert_called_once` without () checks nothing
            if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load):
                names.add(_last_name(node))
            if isinstance(node, ast.Call) and _last_name(node.func) == "getfixturevalue":
                names |= _string_arguments(node)
            nested = nested or isinstance(node, (*_FUNCTION_TYPES, ast.Lambda))
            pending.extend((child, nested) for child in ast.iter_child_nodes(node))
        return any(name in _ASSERTING_NAMES or _ASSERTING_NAME_RE.search(name) for name in names), names

    @staticmethod
    def _escalates(call):
        """A child's failure status, or a warning, is turned into an exception."""
        name = _last_name(call.func)
        if name in {"check_call", "check_output"} or decorator_name(call.func) == "sys.exit":
            return True
        if name in {"simplefilter", "filterwarnings"} and call.args:
            return isinstance(call.args[0], ast.Constant) and str(call.args[0].value).startswith("error")
        return any(item.arg == "check" and isinstance(item.value, ast.Constant) and item.value.value is True
                   for item in call.keywords)


def _always_skipped(function, owner, module):
    """A skipped test makes no pass claim; writing-tests:3 governs its message."""
    marks = [mark for node in (function, owner, module) if node for mark in _marks(node)]
    if _mark_names(marks) & {"skip", "xfail", "expectedFailure"}:
        return True
    return any(isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
               and _last_name(node.value.func) in {"skip", "skipTest", "xfail"}
               for node in function.body)


def _same_pure_value(left, right, identity):
    """Two spellings of one value that reading twice cannot change."""
    if ast.dump(left) != ast.dump(right):
        return False

    def pure(node):
        if isinstance(node, (ast.Name, ast.Constant)):
            return True
        if identity:
            return False  # `obj.cached is obj.cached` is a real caching test
        if isinstance(node, ast.Attribute):
            return pure(node.value)
        if isinstance(node, ast.Subscript):
            return pure(node.value) and pure(node.slice)
        if isinstance(node, (ast.Tuple, ast.List)):
            return all(pure(item) for item in node.elts)
        if isinstance(node, ast.UnaryOp):
            return pure(node.operand)
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in {"len", "type"} and len(node.args) == 1
                and not node.keywords and pure(node.args[0]))
    return pure(left)


_SELF_TRUE_OPERATORS = (ast.Eq, ast.Is, ast.LtE, ast.GtE)
_EQUALITY_TEST_RE = re.compile(
    r"(?:^|_)(?:eq|equals?|equality|compar[a-z]*|reflexiv[a-z]*|ordering|hash[a-z]*|nan)(?:_|$)", re.IGNORECASE)


class _EqualityContext:
    """Know when `x == x` exercises a class's own comparison methods.

    `x is x` never runs code. `x == x` runs `__eq__`, which is the subject when
    the test is named for it or also compares x with something else."""

    def __init__(self, scope):
        self.named = bool(_EQUALITY_TEST_RE.search(getattr(scope, "name", "")))
        self.compared = set()
        for node in ast.walk(scope):
            if isinstance(node, ast.Compare):
                operands = [node.left, *node.comparators]
            elif isinstance(node, ast.Call) and _last_name(node.func) in _UNITTEST_PAIRS:
                operands = node.args[:2]
            else:
                continue
            dumps = {ast.dump(item) for item in operands}
            if len(dumps) > 1:
                self.compared |= dumps

    def is_subject(self, operand):
        return (any(isinstance(node, ast.Name) for node in ast.walk(operand))
                and (self.named or ast.dump(operand) in self.compared))


def _always_true(node, context):
    if isinstance(node, ast.Constant):
        return bool(node.value)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return any(not isinstance(item, ast.Starred) for item in node.elts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return isinstance(node.operand, ast.Constant) and not node.operand.value
    if isinstance(node, ast.BoolOp):
        return (any if isinstance(node.op, ast.Or) else all)(_always_true(item, context) for item in node.values)
    if isinstance(node, ast.Compare):
        operands = [node.left, *node.comparators]
        return all(_self_true(type(op), left, right, context)
                   for left, op, right in zip(operands, node.ops, operands[1:]))
    return False


def _self_true(operator, left, right, context):
    return (operator in _SELF_TRUE_OPERATORS and _same_pure_value(left, right, operator is ast.Is)
            and (operator is ast.Is or not context.is_subject(left)))


_UNITTEST_TRUE = {"assertEqual": ast.Eq, "assertEquals": ast.Eq, "assertIs": ast.Is,
                  "assertLessEqual": ast.LtE, "assertGreaterEqual": ast.GtE}
_UNITTEST_PAIRS = {*_UNITTEST_TRUE, "assertNotEqual", "assertLess", "assertGreater"}


def _always_true_assertion(node, context):
    if isinstance(node, ast.Assert):
        return _always_true(node.test, context)
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
        return False
    name, args = node.func.attr, node.args
    if name == "assertTrue" and args:
        return _always_true(args[0], context)
    if name == "assertFalse" and args:
        return isinstance(args[0], ast.Constant) and not args[0].value
    return name in _UNITTEST_TRUE and len(args) >= 2 and _self_true(_UNITTEST_TRUE[name], *args[:2], context)


def _always_true_assertions(tree):
    """Yield assertions anywhere in a test file, each judged within its function."""
    pending = [(tree, None)]
    while pending:
        node, context = pending.pop()
        if isinstance(node, _FUNCTION_TYPES) and context is None:
            context = _EqualityContext(node)
        if isinstance(node, (ast.Assert, ast.Call)) and _always_true_assertion(node, context or _EqualityContext(node)):
            yield node
        if isinstance(node, (ast.With, ast.AsyncWith)) and any(
                isinstance(item.context_expr, ast.Call) and _last_name(item.context_expr.func)
                in {"raises", "assertRaises", "assertRaisesRegex"} for item in node.items):
            continue  # the comparison is expected to raise
        pending.extend((child, context) for child in ast.iter_child_nodes(node))


def _dotted(node, names):
    """Resolve an attribute chain through the file's imports, or return None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    return ".".join([names.get(node.id, node.id), *reversed(parts)])


def _imported_names(tree):
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    names[alias.asname] = alias.name
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names[alias.asname or alias.name] = "." * node.level + (node.module or "") + "." + alias.name
    return names


def _patch_target(call, names):
    """Return the dotted name a mock.patch / monkeypatch.setattr call replaces."""
    callee, args = call.func, call.args
    last = _last_name(callee)
    by_object = last == "setattr" and isinstance(callee, ast.Attribute)
    if last == "object" and isinstance(callee, ast.Attribute):
        by_object = _last_name(callee.value) == "patch"
    if not args or not (by_object or last == "patch"):
        return None
    if isinstance(args[0], ast.Constant):
        return args[0].value if isinstance(args[0].value, str) else None
    if by_object and len(args) >= 2 and isinstance(args[1], ast.Constant):
        owner = _dotted(args[0], names)
        return owner and f"{owner}.{args[1].value}"
    return None


def _patched_regions(function, names):
    """Yield (target, patch call, nodes that run while the patch is active)."""
    for item in function.decorator_list:
        if isinstance(item, ast.Call):
            yield _patch_target(item, names), item, function.body
    for node in ast.walk(function):
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if isinstance(item.context_expr, ast.Call):
                    yield _patch_target(item.context_expr, names), item.context_expr, node.body
    for position, node in enumerate(function.body):
        call = node.value if isinstance(node, (ast.Expr, ast.Assign)) else None
        if isinstance(call, ast.Call):
            yield _patch_target(call, names), call, function.body[position + 1:]


def _keeps_original(call, function):
    """True when the replacement may still run the real function."""
    for word in call.keywords:
        if word.arg == "wraps":
            return True
        if word.arg in {"side_effect", "new", "new_callable"} and not _inert(word.value, function):
            return True
    position = 1 if isinstance(call.args[0], ast.Constant) else 2
    return len(call.args) > position and not _inert(call.args[position], function)


def _inert(node, function):
    if isinstance(node, ast.Name):
        fakes = [item for item in ast.walk(function) if isinstance(item, _FUNCTION_TYPES) and item.name == node.id]
        node = fakes[0] if len(fakes) == 1 else node
    if isinstance(node, (ast.Lambda, *_FUNCTION_TYPES)):
        return not any(isinstance(item, ast.Call) for item in ast.walk(node))
    if isinstance(node, ast.Call):
        node = node.func
    return isinstance(node, (ast.Constant, ast.List, ast.Tuple)) or bool(
        re.search(r"(?:Mock|Error|Exception)$", _last_name(node)))


def _literal(node):
    return all(isinstance(item, (ast.Constant, ast.Dict, ast.List, ast.Tuple, ast.Set, ast.expr_context))
               for item in ast.walk(node))


def _patched_subject(function, module_names):
    """Return the patched function when it is also the only thing under test.

    Anything else the test does with real code means the patch is, or may be,
    an ordinary collaborator. Those tests are never reported."""
    names = dict(module_names)
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            created = _dotted(node.value.func, names)
            if created and created.rsplit(".", 1)[-1][:1].isupper():
                names.update((target.id, created) for target in node.targets if isinstance(target, ast.Name))
    body = [node for statement in function.body for node in ast.walk(statement)]
    calls = [node for node in body if isinstance(node, ast.Call)]
    tools = {name for name, origin in names.items()
             if origin.split(".", 1)[0] in {"unittest", "mock", "pytest", "asyncio"}}

    arguments = [item.arg for item in function.args.args if item.arg not in {"self", "cls"}]
    injected = [item for item in function.decorator_list if isinstance(item, ast.Call) and _patch_target(item, names)
                and len(item.args) == (1 if isinstance(item.args[0], ast.Constant) else 2)
                and not any(word.arg == "new" for word in item.keywords)]
    fixed = {*arguments[:len(injected)], *(name for name in arguments if name.startswith("mock"))}
    parameters = {name.strip() for item in function.decorator_list if isinstance(item, ast.Call)
                  and _last_name(item.func) == "parametrize" for text in list(_string_arguments(item))[:1]
                  for name in text.split(",")}

    for target, patch_call, region in _patched_regions(function, names):
        if not target or "." not in target or _keeps_original(patch_call, function):
            continue
        owner = target.rsplit(".", 1)[0]
        inside = [node for statement in region for node in ast.walk(statement)]
        # A name imported before the patch is bound to the real function.
        rebound = {alias.asname or alias.name for node in inside
                   if isinstance(node, ast.ImportFrom) for alias in node.names}

        def callee(func):
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Call):
                created = _dotted(func.value.func, names)
                return created and f"{created}.{func.attr}"
            return func.id if isinstance(func, ast.Name) and func.id not in rebound else _dotted(func, names)

        subject = [node for node in inside if isinstance(node, ast.Call) and callee(node.func) == target]
        if not subject:
            continue
        results = {id(node) for node in subject}
        machinery = tools | {"monkeypatch", "mocker", "mock", "patch", "pytest", "asyncio"}
        machinery.update(fixed)
        for node in body:
            if isinstance(node, ast.withitem) and isinstance(node.optional_vars, ast.Name):
                if node.context_expr is patch_call:
                    machinery.add(node.optional_vars.id)
            elif isinstance(node, ast.Assign) and any(id(part) in results or part is patch_call or "Mock" in _last_name(part)
                                                      for part in ast.walk(node.value)):
                machinery.update(item.id for item in node.targets if isinstance(item, ast.Name))

        def incidental(call):
            name = decorator_name(call.func) or _last_name(call.func)
            root, last = name.split(".", 1)[0], name.rsplit(".", 1)[-1]
            return (id(call) in results or call is patch_call or root in machinery or "Mock" in last
                    or hasattr(builtins, name) or bool(_ASSERTING_NAME_RE.search(last))
                    or _dotted(call.func, names) == owner)
        # Real objects may also run code without a visible call: `with conn`,
        # `store["a"]`, `list(store)` or a property. Allow only the uses above.
        explained = {id(part) for node in subject for part in ast.walk(node.func)}
        explained |= {id(part) for part in ast.walk(patch_call)}
        explained |= {id(part) for call in calls if _dotted(call.func, names) == owner for part in ast.walk(call.func)}
        real = (set(names) | {owner.split(".", 1)[0]}) - machinery
        # An input may be any name, but `order.total` can run a real property.
        inputs = {id(part) for call in subject for part in ast.walk(call)}
        inputs -= {id(node.value) for node in body if isinstance(node, (ast.Attribute, ast.Subscript))}
        plain = machinery | parameters | {item.id for node in body if isinstance(node, ast.Assign)
                             and (_literal(node.value) or _dotted(getattr(node.value, "func", None), names)
                                  == owner) for item in node.targets if isinstance(item, ast.Name)}
        plain |= {node.name for node in body if isinstance(node, _FUNCTION_TYPES)} | {"self"} | set(dir(builtins))
        if all(incidental(call) for call in calls) and not any(
                isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                and id(node) not in explained
                and (node.id in real or (id(node) not in inputs and node.id not in plain)) for node in body):
            return target
    return None


def _comments_by_line(source):
    if "writing-tests" not in source:
        return {}
    return {token.start[0]: token.string for token in tokenize.generate_tokens(io.StringIO(source).readline)
            if token.type == tokenize.COMMENT}


def _accepted_reason(first, last, comments, source_lines):
    """Return 'accepted', 'missing-reason' or '' for a noqa on or just above lines."""
    while first > 1 and source_lines[first - 2].lstrip().startswith("#"):
        first -= 1
    found = ""
    for line in range(first, last + 1):
        match = _NOQA_WT1_RE.search(comments.get(line, ""))
        if match:
            if len(re.findall(r"[^\W\d_]+", match.group(1))) >= 3:
                return "accepted"
            found = "missing-reason"
    return found


class ChangedLines:
    """New-side lines one file's diff adds, and what it removes between them."""

    def __init__(self):
        self.added = set()
        self.removed = []  # (preceding new-side line, removed nonblank lines)

    def touches(self, first, last, indent=None):
        if any(first <= line <= last for line in self.added):
            return True
        return indent is not None and any(self._removed_from(first, last, indent, *item) for item in self.removed)

    @staticmethod
    def _removed_from(first, last, indent, line, lines):
        """A removal leaves no new line behind, so place it by its neighbours."""
        if first <= line < last:
            return True
        if line == last:  # part of this block until code at its own level starts
            for text in lines:
                if len(text) - len(text.lstrip()) > indent:
                    return True
                if not text.startswith("#"):
                    return False
        # A decorator removed from just above the test may have been its check.
        rest = [text.lstrip() for text in lines]
        while line + 1 == first and rest and not rest[0].startswith("@"):
            rest.pop(0)
        return line + 1 == first and bool(rest) and not any(
            text.startswith(("def ", "async def ", "class ")) for text in rest)


def parse_changed_lines(text):
    """Map new-side paths in a unified diff (a/ and b/ prefixes) to ChangedLines."""
    changes, current = {}, None
    old_left = new_left = line = 0
    removed, matched = [], 0

    def flush():
        # Equal lines differ only in their ending, as when a final newline is added.
        rest = [item for item in removed[matched:] if item.strip()]
        if current is not None and rest:
            current.removed.append((line - 1, rest))

    for raw in text.split("\n"):
        if old_left > 0 or new_left > 0:
            kind, content = raw[:1], raw[1:].rstrip("\r")
            if kind == "-":
                old_left -= 1
                removed.append(content)
            elif kind == "+":
                if matched < len(removed) and removed[matched] == content:
                    matched += 1
                elif current is not None:
                    if removed[matched:]:
                        flush()
                        removed, matched = [], 0
                    current.added.add(line)
                new_left -= 1
                line += 1
            elif kind != "\\":
                flush()
                removed, matched = [], 0
                old_left -= 1
                new_left -= 1
                line += 1
            if old_left <= 0 and new_left <= 0:
                flush()
                removed, matched = [], 0
            continue
        header = re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", raw)
        if header:
            old_left, new_left = (int(header.group(n)) if header.group(n) else 1 for n in (1, 3))
            # A hunk with no new lines names the line before the removal.
            line = int(header.group(2)) + (1 if new_left == 0 else 0)
        elif raw.startswith("+++ "):
            name = raw[4:].rstrip("\t")
            if name.startswith('"'):
                name = ast.literal_eval(name)
            current = changes.setdefault(name[2:], ChangedLines()) if name.startswith("b/") else None
    return changes


def check_writing_tests_1(tree, source, source_path, changed=None):
    """Report tests that cannot fail; `changed` limits them to touched tests."""
    if not _is_test_code_path(source_path):
        return []
    source_lines = source.split("\n")  # splitlines() also splits at form feeds
    comments = _comments_by_line(source)
    violations = []

    def report(node, first, last, rule, message):
        accepted = _accepted_reason(first, last, comments, source_lines)
        if accepted != "accepted":
            hint = "; its noqa comment gives no reason" if accepted else ""
            violations.append((node.lineno, f"writing-tests-1-{rule}", message + hint))

    finder = _AssertionFinder(tree, source_path)
    names = _imported_names(tree)
    for function, owner in _collected_tests(tree, source_path):
        first = min([function.lineno, *(item.lineno for item in function.decorator_list)])
        last = function.end_lineno
        if changed is not None and not changed.touches(first, last, function.col_offset):
            continue
        marks = _mark_names([*_marks(function), *(_marks(owner) if owner else ())])
        if not (_always_skipped(function, owner, tree) or marks & _CHECKING_DECORATORS
                or finder.test_can_fail(function, owner, tree)):
            report(function, first, last, "no-assertion",
                   f"{function.name} has no assertion, so it can fail only by raising; assert the result, "
                   "or give the reason after '# noqa: writing-tests-1'")
        target = _patched_subject(function, names)
        if target:
            report(function, first, last, "patched-subject",
                   f"{function.name} patches {target} and then calls only that, so the real code never runs")
    for node in _always_true_assertions(tree):
        if changed is None or changed.touches(node.lineno, node.end_lineno):
            report(node, node.lineno, node.end_lineno, "always-true",
                   f"{ast.unparse(node)[:120]} is true whatever the code does")
    return sorted(violations)


def scan_file(path, allow_decorators, exclude_tests=False, import_index=_test_import_index,
              changed=None, hollow_tests_only=False):
    try:
        source = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:  # noqa: writing-tests-5 bootstrap missing/binary source fixtures in bin/_test/scanner_source_test.py
        raise ScanInputError(f"{path}:0:scan-ast-error: {e}") from e
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as e:  # noqa: writing-tests-5 bootstrap selected-source syntax fixture in bin/_test/scanner_source_test.py
        raise ScanInputError(f"{path}:{e.lineno or 0}:scan-ast-syntax-error: {e.msg}") from e
    hollow = check_writing_tests_1(tree, source, path, changed)
    if hollow_tests_only:
        return hollow
    # A declared map is required input even for sources without handlers.
    root = _repository_root(Path(path).resolve().parent)
    if root is not None:
        _mapped_test_files(root)
    source_lines = source.splitlines()
    results = (check_writing_code_7(tree, source_lines)
               + check_writing_code_9(tree, allow_decorators)
               + check_writing_code_4_django_orm(tree)
               + check_writing_releases_3(tree)
               + check_writing_code_8(tree)
               + check_writing_tests_5(tree, source_lines, path, import_index)
               + hollow)
    # writing-code:15 honors --exclude-tests for project-specific test fixtures.
    if not (exclude_tests and _is_test_path(path)):
        results = results + check_writing_code_15(tree, source_lines)
    return results


def main(argv):
    config_path = None
    exclude_tests = False
    hollow_tests_only = False
    changes = None
    files = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ('--config', '--files-from', '--changed-diff') and i + 1 >= len(argv):
            print(f'scan-ast-usage-error: {a} requires a path', file=sys.stderr)
            return 2
        if a == "--config":
            config_path = argv[i + 1]
            i += 2
        elif a == "--exclude-tests":
            exclude_tests = True
            i += 1
        elif a == '--files-from':
            try:
                files.extend(path for path in Path(argv[i + 1]).read_bytes().decode().split('\0') if path)
            except (OSError, UnicodeError) as e:  # noqa: writing-tests-5 bootstrap missing/binary file-list CLI fixtures in bin/_test/scanner_source_test.py
                print(f'scan-ast-error: cannot read file list: {e}', file=sys.stderr)
                return 2
            i += 2
        elif a == '--hollow-tests-only':
            hollow_tests_only = True
            i += 1
        elif a == '--changed-diff':
            try:
                changes = parse_changed_lines(Path(argv[i + 1]).read_bytes().decode(errors='replace'))
            except OSError as e:  # noqa: writing-tests-5 bootstrap missing diff CLI fixture in bin/_test/scanner_source_test.py
                print(f'scan-ast-error: cannot read changed diff: {e}', file=sys.stderr)
                return 2
            i += 2
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            files.append(a)
            i += 1
    try:
        allow_decorators = load_decorator_allowlist(config_path)
        root = _repository_root(Path.cwd())
        if root is not None and not hollow_tests_only:
            _mapped_test_files(root)
    except (OSError, ValueError) as e:  # noqa: writing-tests-5 bootstrap missing/malformed/config-type fixtures in bin/_test/scanner_source_test.py
        print(f'scan-ast-config-error: {e}', file=sys.stderr)
        return 2
    total = 0
    incomplete = False
    import_index = lru_cache(maxsize=1)(_test_import_index)
    for path in files:
        if not path.endswith(".py") or (hollow_tests_only and not _is_test_code_path(path)):
            continue
        changed = None if changes is None else changes.get(path, ChangedLines())
        try:
            findings = scan_file(path, allow_decorators, exclude_tests, import_index,
                                 changed, hollow_tests_only)
        except ScanInputError as e:  # noqa: writing-tests-5 bootstrap incomplete-result CLI fixtures in bin/_test/scanner_source_test.py
            print(str(e), file=sys.stderr)
            incomplete = True
            continue
        for line, rule, excerpt in findings:
            print(f"{path}:{line}:{rule}: {excerpt}")
            total += 1
    return 2 if incomplete else 1 if total > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
