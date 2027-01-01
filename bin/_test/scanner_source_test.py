#!/usr/bin/env python3
"""Real index/PR object truth and incomplete-result regressions for the scanner."""
import importlib.util
import ast
import io
import json
import os
from pathlib import Path
import subprocess
import shlex
import resource
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / 'skills/detect-ai-fingerprints'
spec = importlib.util.spec_from_file_location('scanner_ast', SKILL / 'scan_ast.py')
ast_scanner = importlib.util.module_from_spec(spec); spec.loader.exec_module(ast_scanner)
VIOLATION = 'import requests\nrequests.get("https://example.invalid")\n'
CLEAN = 'answer = 1\n'


class ScannerSourceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='scanner-source-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name); self.root = self.base / 'repo'; self.root.mkdir()
        commands = self.base / 'commands'; commands.mkdir()
        python = commands / 'python3'
        python.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) + ' "$@"\n'); python.chmod(0o755)
        self.env = {**os.environ, 'PATH': str(commands) + ':' + os.environ['PATH'], 'PYTHONDONTWRITEBYTECODE': '1'}
        self.git('init', '-q'); self.git('config', 'user.name', 'Fixture'); self.git('config', 'user.email', 'fixture@example.invalid')
        self.write('client.py', CLEAN); self.git('add', 'client.py'); self.git('commit', '-qm', 'seed')

    def git(self, *args):
        if args[0] == 'add': args = ('add', '--force', *args[1:])
        return subprocess.check_output(['git', *args], cwd=self.root, stderr=subprocess.PIPE, timeout=30).decode().strip()

    def write(self, name, content):
        p = self.root / name; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
        return p

    def scan(self, *args, cwd=None):
        return subprocess.run(['bash', str(SKILL / 'scan.sh'), *args], cwd=cwd or self.root, env=self.env, text=True, capture_output=True, timeout=60)

    def expect(self, result, code, diagnostic=None):
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        if code == 2: self.assertNotIn('clean. scanned:', output)
        if diagnostic: self.assertIn(diagnostic, output)
        return output

    def gh(self, metadata=None, fail=False):
        folder = self.base / 'commands'; folder.mkdir(exist_ok=True)
        script = folder / 'gh'
        script.write_text('#!' + sys.executable + '\nimport json,sys\n'
                          + 'assert sys.argv[1:] == ["pr","view","17","--json","baseRefOid,headRefOid"]\n'
                          + ('raise SystemExit(31)\n' if fail else 'print(' + repr(json.dumps(metadata)) + ')\n'))
        script.chmod(0o755)
        self.env['PATH'] = str(folder) + ':' + self.env['PATH']

    def test_hollow_test_scan_reports_unusable_helper_and_diff_as_incomplete(self):
        self.write('tests/test_total.py', 'import helpers\ndef test_total():\n    helpers.check(1)\n')
        self.git('add', 'tests/test_total.py')
        for broken in (b'def check(:\n', b'# \xff\n'):
            with self.subTest(broken=broken):
                self.write('tests/helpers.py', broken); self.git('add', 'tests/helpers.py')
                self.expect(self.scan(), 2, 'test helper unusable')
                with self.assertRaises(ast_scanner.ScanInputError) as raised:
                    ast_scanner._support_finder.__wrapped__(self.root / 'tests/helpers.py')
                self.assertIsInstance(raised.exception.__cause__, (SyntaxError, UnicodeDecodeError))
        self.write('tests/helpers.py', 'def check(value):\n    assert value\n'); self.git('add', 'tests/helpers.py')
        self.expect(self.scan(), 0, 'clean. scanned:')
        result = subprocess.run([sys.executable, str(SKILL / 'scan_ast.py'), '--changed-diff', 'missing.diff', 'client.py'],
                                cwd=self.root, text=True, capture_output=True, timeout=30)
        self.expect(result, 2, 'cannot read changed diff')

    def test_staged_violation_uses_index_despite_clean_working_file(self):
        self.write('client.py', VIOLATION); self.git('add', 'client.py'); self.write('client.py', CLEAN)
        before = self.git('write-tree')
        self.expect(self.scan(), 1, 'writing-code-15')
        self.assertEqual(self.git('write-tree'), before)
        self.assertEqual((self.root / 'client.py').read_text(), CLEAN)

    def test_staged_clean_ignores_unstaged_violation(self):
        self.write('client.py', 'answer = 2\n'); self.git('add', 'client.py'); self.write('client.py', VIOLATION)
        self.expect(self.scan(), 0, 'clean. scanned:')
        self.expect(self.scan('--working'), 1, 'writing-code-15')

    def test_exact_pr_head_differs_from_checkout_in_both_directions(self):
        base = self.git('rev-parse', 'HEAD')
        self.write('client.py', VIOLATION); self.git('add', 'client.py'); self.git('commit', '-qm', 'violating head')
        head = self.git('rev-parse', 'HEAD')
        self.write('client.py', 'answer = 2\n'); self.git('add', 'client.py'); self.git('commit', '-qm', 'clean changed head')
        clean_head = self.git('rev-parse', 'HEAD'); self.git('checkout', '-q', base)
        self.gh({'baseRefOid': base, 'headRefOid': head})
        self.expect(self.scan('--pr', '17'), 1, 'writing-code-15')
        self.git('checkout', '-q', head)
        self.gh({'baseRefOid': base, 'headRefOid': clean_head})
        self.expect(self.scan('--pr', '17'), 0, 'clean. scanned:')

    def test_pr_metadata_failure_and_missing_objects_are_incomplete(self):
        for metadata in ({}, {'baseRefOid': '0' * 40, 'headRefOid': self.git('rev-parse', 'HEAD')}):
            self.gh(metadata)
            self.expect(self.scan('--pr', '17'), 2, 'scan-source-error')
        self.gh(fail=True)
        self.expect(self.scan('--pr', '17'), 2, 'scan-source-error')

    def test_cross_file_evidence_is_selected_from_same_index(self):
        source = 'def recover():\n    try:\n        int("bad")\n    except ValueError:\n        raise\n'
        test = 'import unittest\nclass Coverage(unittest.TestCase):\n    def test_error(self):\n        with self.assertRaises(ValueError):\n            int("bad")\n'
        self.write('client.py', source); self.git('add', 'client.py')
        path = self.write('tests/test_client.py', test)
        self.expect(self.scan(), 1, 'writing-tests-5')
        self.git('add', 'tests/test_client.py'); path.unlink()
        self.expect(self.scan(), 0, 'clean. scanned:')

    def test_imported_candidates_use_the_selected_tree_and_each_named_handler(self):
        src = 'consumers/parser/gate_replay.py'
        for package in ('consumers', 'consumers/parser'):
            self.write(package + '/__init__.py', '')
        self.write(src, 'try:\n    read()\nexcept ValueError:\n    raise\nexcept TypeError:\n    raise\n')
        self.git('add', 'consumers')
        test = 'tests/unit/consumers/parser/test_replay_behavior.py'
        self.write(test, 'from consumers.parser.gate_replay import replay as run\n'
                         'raise RuntimeError("scanner must not execute imports")\n'
                         'with pytest.raises(ValueError):\n    run()\n')
        self.expect(self.scan(), 1, 'no test file found')
        self.git('add', test)
        self.write(test, 'not valid Python here')
        result = self.scan()
        self.expect(result, 1, 'except TypeError: no matching')
        self.assertNotIn('except ValueError: no matching', result.stdout)
        self.assertNotIn('no test file found', result.stdout)
        self.assertIn('test_replay_behavior.py', result.stdout)

        # A declared evidence location still controls candidate selection.
        self.write('tests/test_selected.py', 'pass\n')
        self.write('.claude/scanner-test-map.json', json.dumps({
            'schema_version': 1, 'source_to_tests': {src: ['tests/test_selected.py']}}))
        self.git('add', '.claude/scanner-test-map.json', 'tests/test_selected.py')
        self.expect(self.scan(), 1, 'except ValueError: no matching')

    def test_exact_imports_exclude_text_other_packages_and_external_paths(self):
        self.write('src/pkg/__init__.py', '')
        src = self.write('src/pkg/client.py', '')
        self.write('tests/unit/test_other.py', '# import pkg.client\n'
                   'text = "from pkg.client import work"\nimport other.client\n'
                   'from .pkg.client import work\nif TYPE_CHECKING:\n    import pkg.client\n')
        self.write('tests/test_invalid.py', 'from pkg.client import (')
        self.write('tests/test_large.py', 'import pkg.client\n#' + 'x' * (256 * 1024))
        self.write('tests/nested/.git', 'gitdir: elsewhere')
        self.write('tests/nested/test_foreign.py', 'import pkg.client\n')
        outside = self.base / 'external.py'
        outside.write_text('import pkg.client\n')
        (self.root / 'tests/test_link.py').symlink_to(outside)
        self.assertEqual(ast_scanner._test_files_for_source(src), [])
        actual = self.write('tests/unit/test_behavior.py', 'import pkg.client as subject\n')
        self.assertEqual(ast_scanner._test_files_for_source(src), [actual.resolve()])
        for competitor in ('src/pkg/client/__init__.py', 'pkg/client/__init__.py',
                           'pkg/__init__.py', 'pkg.py'):
            with self.subTest(shadow=competitor):
                shadow = self.write(competitor, '')
                self.assertEqual(ast_scanner._test_files_for_source(src), [])
                shadow.unlink()
        self.write('pkg/client.py', '')
        self.assertEqual(ast_scanner._test_files_for_source(src), [])

    def test_optional_import_parse_and_io_failures_do_not_supply_evidence(self):
        self.write('pkg/__init__.py', '')
        src = self.write('pkg/client.py', '')
        test = self.write('tests/test_behavior.py', 'import pkg.client\n')
        parse = ast_scanner._absolute_test_imports
        with self.assertRaises(SyntaxError):
            parse(b'from pkg.client import (', test)
        with self.assertRaises(ValueError):
            parse(b'\xff', test)
        test.write_text('break\nimport pkg.client\n')
        with self.assertRaises(SyntaxError):
            parse(test.read_bytes(), test)
        self.assertEqual(ast_scanner._test_files_for_source(src), [])
        with mock.patch.object(ast_scanner.ast, 'parse', side_effect=RecursionError('AST depth')):
            with self.assertRaises(RecursionError):
                parse(test.read_bytes(), test)
            self.assertEqual(ast_scanner._test_files_for_source(src), [])
        with mock.patch.object(ast_scanner.os, 'scandir', side_effect=PermissionError('unreadable tests')):
            with self.assertRaises(OSError):
                ast_scanner._collect_test_imports(self.root)
            self.assertEqual(ast_scanner._test_files_for_source(src), [])

    def test_unreadable_optional_index_is_attempted_once_for_two_sources(self):
        self.write('pkg/__init__.py', '')
        source = 'try:\n    work()\nexcept ValueError:\n    raise\n'
        files = [str(self.write('pkg/' + name, source)) for name in ('one.py', 'two.py')]
        with mock.patch.object(ast_scanner, '_collect_test_imports',
                               side_effect=PermissionError('unreadable tests')) as collect:
            with mock.patch('sys.stdout', new_callable=io.StringIO) as output:
                self.assertEqual(ast_scanner.main(files), 1)
        collect.assert_called_once_with(self.root.resolve())
        for path in files:
            self.assertIn(f'{path}:3:writing-tests-5:', output.getvalue())

    def test_mapped_tests_are_snapshot_inputs_and_not_coverage_waivers(self):
        source = 'def recover():\n    try:\n        int("bad")\n    except ValueError:\n        raise\n'
        self.write('bin/client.py', source)
        config = json.dumps({'schema_version': 1, 'source_to_tests': {'bin/client.py': ['hooks/_test/behavior.py']}})
        self.write('.claude/scanner-test-map.json', config)
        test = self.write('hooks/_test/behavior.py', 'answer = 1\n')
        self.git('add', 'bin/client.py', '.claude/scanner-test-map.json', 'hooks/_test/behavior.py')
        self.expect(self.scan(), 1, 'writing-tests-5')
        test.write_text('with raises(ValueError):\n    int("bad")\n')
        self.expect(self.scan(), 1, 'writing-tests-5')
        self.git('add', 'hooks/_test/behavior.py')
        test.unlink()
        self.expect(self.scan(), 0, 'clean. scanned:')
        self.git('rm', '--cached', 'hooks/_test/behavior.py')
        self.expect(self.scan(), 2, 'test_map input is missing')
        self.write('.claude/scanner-test-map.json', json.dumps({'schema_version': 1, 'source_to_tests': {'bin/client.py': 'bad'}}))
        self.git('add', '.claude/scanner-test-map.json')
        self.expect(self.scan(), 2, 'test_map values')

    def test_regex_exception_assertion_is_evidence_for_its_named_class(self):
        test = self.write('tests/test_client.py', 'with self.assertRaisesRegex(ValueError, "bad"):\n    int("bad")\n')
        self.assertTrue(ast_scanner._test_ast_covers_exception(test, 'ValueError'))
        self.assertFalse(ast_scanner._test_ast_covers_exception(test, 'TypeError'))

    def test_invalid_json_map_fails_even_without_changed_python_or_handlers(self):
        documents = (
            '{"schema_version":1,"schema_version":2,"source_to_tests":{}}',
            json.dumps({'schema_version': True, 'source_to_tests': {}}),
            json.dumps({'schema_version': 2, 'source_to_tests': {}}),
            json.dumps({'schema_version': 1, 'source_to_tests': {'client.py': []}}),
            json.dumps({'schema_version': 1, 'source_to_tests': {'client.py': ['../outside.py']}}),
            '{broken',
        )
        for content in documents:
            with self.subTest(content=content):
                self.write('.claude/scanner-test-map.json', content)
                self.git('add', '.claude/scanner-test-map.json')
                self.expect(self.scan(), 2, 'scan-ast-config-error')
                result = subprocess.run([sys.executable, str(SKILL / 'scan_ast.py'), 'client.py'],
                    cwd=self.root, text=True, capture_output=True, timeout=30)
                self.expect(result, 2, 'scan-ast-config-error')

    def test_json_map_does_not_require_a_toml_parser(self):
        self.write('tests/test_client.py', 'with raises(ValueError):\n    int("bad")\n')
        self.write('.claude/scanner-test-map.json', json.dumps({
            'schema_version': 1, 'source_to_tests': {'client.py': ['tests/test_client.py']}}))
        original = __import__
        def without_toml(name, *args, **kwargs):
            if name in ('tomllib', 'tomli'):
                raise ImportError('fixture host has no TOML parser')
            return original(name, *args, **kwargs)
        alias = self.base / 'repo alias'
        alias.symlink_to(self.root, target_is_directory=True)
        expected = (self.root / 'tests/test_client.py').resolve()
        with mock.patch('builtins.__import__', side_effect=without_toml):
            for source in (self.root / 'client.py', alias / 'client.py'):
                self.assertIn(expected, ast_scanner._test_files_for_source(source))

    def test_comprehension_captures_and_shadowing(self):
        cases = (
            ('return [shape(offset) for item in items]', {'shape', 'offset', 'items'}),
            ('return [offset for offset in items]', {'items'}),
            ('return [x for x in items if x > offset]', {'items', 'offset'}),
            ('return [y for x in items for y in shape(offset)]', {'items', 'shape', 'offset'}),
            ('return [offset for offset in offset]', {'offset'}),
            ('return [[offset for offset in item] for item in items]', {'items'}),
            ('return lambda offset: offset', set()),
        )
        for body, expected in cases:
            with self.subTest(body=body):
                tree = ast.parse('def f(offset, items, shape):\n    ' + body + '\n')
                self.assertEqual(ast_scanner._collect_load_names_in_scope(tree.body[0])[0], expected)

    def test_comprehension_locals_do_not_capture_parent_parameters(self):
        for body, expected in (
            ('return [g(**locals()) for x in items]', False),
            ('return [x for x in g(**locals())]', True),
            ('return g(**locals())', True),
        ):
            tree = ast.parse('def f(offset, items, g):\n    ' + body + '\n')
            self.assertEqual(ast_scanner._collect_load_names_in_scope(tree.body[0])[1], expected)

    def test_scanner_config_comes_from_index_and_errors_do_not_become_clean(self):
        self.write('client.py', '@project_marker\ndef callback(unused=1):\n    return 1\n'); self.git('add', 'client.py')
        path = self.write('.claude/scanner-config.toml', '[scanner]\nallow_decorators = ["project_marker"]\n')
        self.expect(self.scan(), 1, 'writing-code-9')
        self.git('add', '.claude/scanner-config.toml'); path.write_text('malformed [')
        self.expect(self.scan(), 0)
        self.git('add', '.claude/scanner-config.toml'); path.write_text('[scanner]\nallow_decorators = ["project_marker"]\n')
        self.expect(self.scan(), 2, 'scan-ast-config-error')

    def test_syntax_encoding_and_related_test_errors_are_incomplete(self):
        for content in ('def broken(:\n', b'\xff\xfe\n'):
            self.write('client.py', content); self.git('add', 'client.py')
            self.expect(self.scan(), 2, 'scan-ast-')
        self.write('client.py', 'def recover():\n    try:\n        int("bad")\n    except ValueError:\n        raise\n')
        self.write('tests/test_client.py', 'def broken(:\n'); self.git('add', 'client.py', 'tests/test_client.py')
        self.expect(self.scan(), 2, 'scan-ast-syntax-error')

    def test_symlink_input_and_non_repository_fail_without_reading_target(self):
        target = self.base / 'outside.py'; target.write_text(VIOLATION)
        link = self.root / 'link.py'; link.symlink_to(target); self.git('add', 'link.py')
        result = self.scan()
        self.expect(result, 2, 'unsupported symlink')
        self.assertNotIn('writing-code-15', result.stdout)
        self.expect(self.scan(cwd=self.base), 2, 'scan-source-error')

    def test_spaces_and_subdirectory_invocation_preserve_logical_paths(self):
        self.write('folder with space/client.py', VIOLATION); self.git('add', 'folder with space/client.py')
        self.expect(self.scan(cwd=self.root / 'folder with space'), 1, 'folder with space/client.py:')

    def test_unborn_index_is_supported(self):
        root = self.base / 'unborn'; root.mkdir()
        subprocess.run(['git', 'init', '-q', str(root)], check=True, timeout=30)
        (root / 'client.py').write_text(VIOLATION)
        subprocess.run(['git', 'add', 'client.py'], cwd=root, check=True, timeout=30)
        self.expect(self.scan(cwd=root), 1, 'writing-code-15')

    def test_ast_cli_missing_config_file_list_and_bad_config_types_fail(self):
        self.write('invalid.toml', '[scanner]\nallow_decorators = "not-an-array"\n')
        self.write('invalid-list', b'\xff')
        for args in (['missing.py'], ['--config', 'missing.toml', 'client.py'], ['--config', 'invalid.toml', 'client.py'], ['--files-from', 'missing-list'], ['--files-from', 'invalid-list'], ['--config'], ['--files-from']):
            result = subprocess.run([sys.executable, str(SKILL / 'scan_ast.py'), *args], cwd=self.root, capture_output=True, text=True, timeout=30)
            self.expect(result, 2, 'scan-ast-')

    def test_ast_input_error_api_preserves_failure_cause(self):
        for name, content, exception in (('bad.py', 'def broken(:\n', SyntaxError), ('binary.py', b'\xff', UnicodeDecodeError)):
            path = self.write(name, content)
            with self.assertRaises(ast_scanner.ScanInputError) as caught:
                ast_scanner.scan_file(str(path), set())
            self.assertIsInstance(caught.exception.__cause__, exception)
        with self.assertRaises(ast_scanner.ScanInputError) as caught:
            ast_scanner.scan_file(str(self.root / 'missing.py'), set())
        self.assertIsInstance(caught.exception.__cause__, OSError)
        for path in (self.root / 'missing.py', self.root / 'bad.py', self.root / 'binary.py'):
            with self.assertRaises(ast_scanner.ScanInputError):
                ast_scanner._test_ast_covers_exception(path, 'ValueError')

    def test_missing_toml_dependency_does_not_silently_use_defaults(self):
        config = self.write('scanner.toml', '[scanner]\n')
        original = __import__
        import tomllib
        def fallback(name, *args, **kwargs):
            if name == 'tomllib': raise ImportError('fixture stdlib unavailable')
            if name == 'tomli': return tomllib
            return original(name, *args, **kwargs)
        with mock.patch('builtins.__import__', side_effect=fallback):
            self.assertEqual(ast_scanner.load_decorator_allowlist(config), ast_scanner.DEFAULT_ALLOW_DECORATORS)
        def unavailable(name, *args, **kwargs):
            if name in ('tomllib', 'tomli'): raise ImportError('fixture missing dependency')
            return original(name, *args, **kwargs)
        with mock.patch('builtins.__import__', side_effect=unavailable), self.assertRaisesRegex(ValueError, 'requires tomllib or tomli'):
            ast_scanner.load_decorator_allowlist(config)

    def test_child_process_failure_cannot_report_clean(self):
        python = self.base / 'commands/python3'
        marker = self.base / 'ast-child-failed'
        python.write_text('#!/bin/sh\nfor argument in "$@"; do\ncase "$argument" in */scan_ast.py) printf ast > ' + shlex.quote(str(marker)) + '; exit 23;; esac\ndone\nexec ' + shlex.quote(sys.executable) + ' "$@"\n')
        self.write('client.py', 'answer = 2\n'); self.git('add', 'client.py')
        self.expect(self.scan(), 2, 'AST scanner failed (exit 23)')
        self.assertEqual(marker.read_text(), 'ast')

    def test_source_git_minimum_does_not_apply_to_non_git_message_modes(self):
        marker = self.base / 'unexpected-source-git'
        git = self.base / 'commands/git'
        git.write_text('#!/bin/sh\nif [ "$1" = "--version" ]; then printf "git version 2.44.0\\n"; exit 0; fi\nprintf unexpected > ' + shlex.quote(str(marker)) + '; exit 81\n')
        git.chmod(0o755)
        for mode in ('staged', 'working', 'pr'):
            with self.subTest(mode=mode):
                args = ['--mode', mode, '--output', str(self.base / ('snapshot-' + mode))]
                if mode == 'pr': args += ['--pr', '17']
                result = subprocess.run([sys.executable, str(SKILL / 'scan_snapshot.py'), *args],
                    cwd=self.root, env=self.env, text=True, capture_output=True, timeout=30)
                self.expect(result, 2, 'source scans require Git 2.45 or newer')
                self.assertFalse(marker.exists())
        outside = self.base / 'non-git'; outside.mkdir()
        message = outside / 'message.txt'; message.write_text('fix: preserve exact scanner input\n')
        self.expect(self.scan('--message-file', str(message), cwd=outside), 0)
        self.expect(self.scan('--message', 'fix: crucially preserve input', cwd=outside), 1)
        self.assertFalse(marker.exists())

    def test_snapshot_missing_git_is_an_explicit_source_error(self):
        env = {**self.env, 'PATH': str(self.base / 'empty-path')}
        result = subprocess.run([sys.executable, str(SKILL / 'scan_snapshot.py'), '--mode', 'staged', '--output', str(self.base / 'snapshot')], cwd=self.root, env=env, text=True, capture_output=True, timeout=30)
        self.expect(result, 2, 'scan-source-error')

    def test_missing_exact_pr_object_is_fetched_without_using_checkout_bytes(self):
        base = self.git('rev-parse', 'HEAD')
        self.write('client.py', VIOLATION); self.git('add', 'client.py'); self.git('commit', '-qm', 'PR object')
        head = self.git('rev-parse', 'HEAD')
        remote = self.base / 'remote.git'
        subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True, timeout=30)
        self.git('remote', 'add', 'origin', str(remote))
        self.git('push', '-q', 'origin', base + ':refs/heads/main', head + ':refs/heads/pr-head')
        clone = self.base / 'source-only'
        subprocess.run(['git', 'clone', '-q', '--single-branch', '--branch', 'main', '--no-tags', 'file://' + str(remote), str(clone)], check=True, timeout=30)
        self.root = clone
        with self.assertRaises(subprocess.CalledProcessError): self.git('cat-file', '-e', head)
        self.gh({'baseRefOid': base, 'headRefOid': head})
        self.expect(self.scan('--pr', '17'), 1, 'writing-code-15')
        self.assertEqual((clone / 'client.py').read_text(), CLEAN)

    def test_unmerged_index_is_incomplete(self):
        original = self.git('rev-parse', 'HEAD')
        self.write('client.py', 'answer = 2\n'); self.git('add', 'client.py'); self.git('commit', '-qm', 'left')
        left = self.git('rev-parse', 'HEAD'); self.git('checkout', '-qb', 'other', original)
        self.write('client.py', 'answer = 3\n'); self.git('add', 'client.py'); self.git('commit', '-qm', 'right')
        with self.assertRaises(subprocess.CalledProcessError): self.git('merge', '--no-edit', left)
        self.expect(self.scan(), 2, 'scan-source-error')

    def test_shell_import_fixture_leaves_no_packageable_bytecode_without_environment_help(self):
        fixture = self.base / 'scanner'; fixture.mkdir()
        for name in ('scan_ast.py', 'test_is_test_path.sh'):
            (fixture / name).write_bytes((SKILL / name).read_bytes())
        environment = dict(self.env); environment.pop('PYTHONDONTWRITEBYTECODE', None)
        result = subprocess.run(['bash', str(fixture / 'test_is_test_path.sh')],
                                cwd=self.root, env=environment, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(list(fixture.rglob('*.pyc')))

    def test_large_diff_under_small_descriptor_budget_completes(self):
        self.write('large.txt', ''.join('plain line %d\n' % n for n in range(120)))
        self.git('add', 'large.txt')
        def limit_descriptors():
            resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        result = subprocess.run(['/bin/bash', str(SKILL / 'scan.sh')], cwd=self.root,
                                env=self.env, text=True, capture_output=True,
                                preexec_fn=limit_descriptors, timeout=60)
        self.expect(result, 0, 'clean. scanned:')
        self.assertNotIn('Too many open files', result.stdout + result.stderr)

    def test_lexical_match_process_failure_is_incomplete(self):
        command_dir = self.base / 'commands'
        grep = command_dir / 'grep'
        grep.write_text('#!/bin/sh\nif [ "$1" = "-oiE" ]; then exit 2; fi\nexec /usr/bin/grep "$@"\n')
        grep.chmod(0o755)
        self.write('plain.txt', 'plain content\n')
        self.git('add', 'plain.txt')
        self.expect(self.scan(), 2, 'lexical matcher failed')
        self.expect(self.scan('--message', 'plain content'), 2, 'lexical matcher failed')

    def test_missing_message_input_is_incomplete(self):
        for mode in ('--message-file', '--commit-message-file'):
            self.expect(self.scan(mode, str(self.base / 'missing-message')), 2, 'scan-input-error')


if __name__ == '__main__': unittest.main(verbosity=2)
