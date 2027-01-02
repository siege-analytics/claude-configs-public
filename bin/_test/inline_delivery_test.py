#!/usr/bin/env python3
"""Actual prompt-hook delivery remains complete inside its declared byte budget."""
from __future__ import annotations

import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class InlineDelivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = tempfile.TemporaryDirectory(prefix='inline-delivery-')
        cls.addClassCleanup(cls.fixture.cleanup)
        # Keep a long but valid install path so actual resolver output can
        # exercise the inline overflow case even as the kernel gets smaller.
        cls.root = Path(cls.fixture.name) / Path(*(
            'installed-' + 'x' * 160 for _ in range(4)
        ))
        cls.root.mkdir(parents=True)
        for part in ('bin', 'catalog', 'hooks', 'skills'):
            subprocess.run(['cp', '-R', str(ROOT / part), str(cls.root / part)],
                           check=True, capture_output=True, timeout=30)
        cls.kernel = cls.root / 'skills/KERNEL.md'
        cls.selector = cls.root / 'bin/resolve-load-set.py'
        cls.kernel_bytes = cls.kernel.read_bytes()
        cls.selector_bytes = cls.selector.read_bytes()
        cls.hook = cls.root / 'hooks/resolver/inject-resolver.sh'

    def setUp(self):
        self.kernel.write_bytes(self.kernel_bytes)
        self.selector.write_bytes(self.selector_bytes)
        case = tempfile.TemporaryDirectory(prefix='case-', dir=self.fixture.name)
        self.addCleanup(case.cleanup)
        self.case = Path(case.name)
        self.storage = self.case / 'tmp'
        self.storage.mkdir()
        self.payload = {'prompt': 'write a friendly greeting', 'cwd': '/tmp'}

    def environment(self, extra=None):
        env = dict(os.environ)
        env.pop('CLAUDE_KERNEL_PATH', None)
        env.update(CLAUDE_PROGRESSIVE_LOADING='on', CRAFT_AGENT_PLANS_PATH='/nonexistent',
                   TMPDIR=str(self.storage))
        env.update(extra or {})
        return env

    def deliver(self, payload=None, extra=None):
        before = set(self.storage.glob('craft-hook-output.*'))
        result = subprocess.run(['bash', str(self.hook)], cwd=self.case,
                                input=json.dumps(payload or self.payload).encode(),
                                env=self.environment(extra), capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(set(self.storage.glob('craft-hook-output.*')), before)
        return result.stdout

    def original_envelope(self, selected):
        return (b'<skill-kernel mode="on">\n' + self.kernel.read_bytes().rstrip(b'\n')
                + b'\n</skill-kernel>\n' + selected.rstrip(b'\n') + b'\n')

    def stub_selector(self, output):
        self.selector.write_text('import sys\nsys.stdout.buffer.write(' + repr(output) + ')\n')

    def assert_fallback(self, output):
        self.assertLess(len(output), 10000)
        self.assertTrue(output.startswith(b'<skill-kernel mode="kernel-only">\n'))
        self.assertEqual(output.count(b'<skill-kernel'), 1)
        self.assertIn(self.kernel.read_bytes(), output)
        self.assertIn(b'state: over-budget', output)
        self.assertIn(b'kernel only', output)
        self.assertNotIn(b'\nload:', output)
        self.assertNotIn(b'<project-resident>', output)
        output.decode('utf-8')

    def test_underbudget_delivery_preserves_exact_envelope(self):
        selected = subprocess.run([sys.executable, str(self.selector), '--payload-stdin',
                                   '--render-hook', '--mode', 'on'],
                                  input=json.dumps(self.payload).encode(), cwd=self.case,
                                  env=self.environment(), capture_output=True, timeout=15)
        self.assertEqual(selected.returncode, 0, selected.stderr)
        expected = self.original_envelope(selected.stdout)
        self.assertLess(len(expected), 10000)
        self.assertEqual(self.deliver(), expected)

    def test_actual_long_root_selection_falls_back_without_partial_loads(self):
        payload = {'prompt': 'review Python Spark SQL Databricks Unity Catalog spatial PostGIS code',
                   'cwd': '/tmp'}
        selected = subprocess.run([sys.executable, str(self.selector), '--payload-stdin',
                                   '--render-hook', '--mode', 'on'],
                                  input=json.dumps(payload).encode(), cwd=self.case,
                                  env=self.environment(), capture_output=True, timeout=15)
        self.assertEqual(selected.returncode, 0, selected.stderr)
        self.assertIn(b'\nload:', selected.stdout)
        self.assertGreaterEqual(len(self.original_envelope(selected.stdout)), 10000)
        self.assert_fallback(self.deliver(payload))

    def test_exact_byte_boundary(self):
        overhead = len(self.original_envelope(b'x')) - 1
        for size in (9999, 10000):
            with self.subTest(size=size):
                selected = b'x' * (size - overhead)
                expected = self.original_envelope(selected)
                self.assertEqual(len(expected), size)
                self.stub_selector(selected)
                output = self.deliver()
                if size == 9999:
                    self.assertEqual(output, expected)
                else:
                    self.assert_fallback(output)

    def test_multibyte_output_counts_utf8_bytes(self):
        overhead = len(self.original_envelope(b'x')) - 1
        selected = chr(0x754c).encode() * ((10000 - overhead + 2) // 3)
        expected = self.original_envelope(selected)
        self.assertGreaterEqual(len(expected), 10000)
        self.assertLess(len(expected.decode()), 10000)
        self.stub_selector(selected)
        self.assert_fallback(self.deliver())

    def test_optional_unicode_plan_names_add_no_preparation_warning(self):
        plans = self.case / 'plans'
        plans.mkdir()
        for index in range(10):
            (plans / ('think-' + chr(0x754c) * 75 + '-' + str(index) + '.md')).write_text('')
        output = self.deliver()
        self.assertLess(len(output), 10000)
        self.assertIn(self.kernel.read_bytes(), output)
        self.assertNotIn(b'PIPELINE STATUS', output)

    def test_oversized_mandatory_kernel_is_noted_without_partial_policy(self):
        self.kernel.write_bytes(chr(0xe9).encode() * 5000)
        output = self.deliver(extra={'CLAUDE_PROGRESSIVE_LOADING': 'kernel-only'})
        self.assertLess(len(output), 10000)
        self.assertEqual(list(json.loads(output)), ['systemMessage'])
        self.assertNotIn(b'<skill-kernel', output)

    def test_missing_preferred_temporary_storage_uses_fallback(self):
        output = self.deliver(extra={'TMPDIR': str(self.case / 'absent' / 'storage')})
        self.assertIn(self.kernel.read_bytes(), output)
        self.assertIn(b'<skill-kernel', output)

    def test_all_temporary_storage_unavailable_is_noted_with_sole_json(self):
        tools = self.case / 'tools'
        tools.mkdir()
        unavailable = tools / 'mktemp'
        unavailable.write_text('#!/bin/sh\nexit 1\n')
        unavailable.chmod(0o700)
        output = self.deliver(extra={'PATH': str(tools) + os.pathsep + os.environ['PATH']})
        self.assertEqual(list(json.loads(output)), ['systemMessage'])
        self.assertNotIn(b'<skill-kernel', output)

    def test_optional_plan_paths_with_spaces_preserve_normal_delivery(self):
        plans = self.case / 'operator plans'
        plans.mkdir()
        (plans / 'think-example.md').write_text('unfinished task')
        self.stub_selector(b'')
        output = self.deliver(extra={'CRAFT_AGENT_PLANS_PATH': str(plans)})
        self.assertIn(self.kernel.read_bytes(), output)
        self.assertNotIn(b'PIPELINE STATUS', output)
        self.assertNotIn(b'"continue":false', output)

    def test_optional_plan_scan_failure_does_not_block_prompt(self):
        plans = self.case / 'plans'
        plans.mkdir()
        tools = self.case / 'tools'
        tools.mkdir()
        unavailable = tools / 'find'
        unavailable.write_text('#!/bin/sh\nexit 1\n')
        unavailable.chmod(0o700)
        output = self.deliver(extra={'PATH': str(tools) + os.pathsep + os.environ['PATH'],
                                     'CRAFT_AGENT_PLANS_PATH': str(plans)})
        self.assertIn(self.kernel.read_bytes(), output)
        self.assertNotIn(b'"continue":false', output)

    def test_failed_underbudget_selector_never_publishes_partial_context(self):
        selected = b'<project-resident>\nUNVALIDATED\n</project-resident>'
        self.selector.write_text('import sys\nsys.stdout.buffer.write(' + repr(selected) + ')\nsys.exit(1)\n')
        output = self.deliver()
        self.assertIn(self.kernel.read_bytes(), output)
        self.assertNotIn(b'UNVALIDATED', output)
        self.assertNotIn(b'<project-resident>', output)
        self.assertIn(b'selector unavailable; kernel only', output)

    def test_generic_marker_environment_and_failed_selector_cannot_promote_budget(self):
        prefix = b'<project-resident>\n' + b'R' * 11000 + b'\n</project-resident>'
        self.stub_selector(b'<progressive-load-set>\n' + prefix)
        self.assert_fallback(self.deliver(extra={'COMPOSED_ENVELOPE': '1', 'DELIVERY_LIMIT': '90000'}))
        self.selector.write_text('import sys\nsys.stdout.buffer.write(' + repr(prefix) + ')\nsys.exit(1)\n')
        output = self.deliver()
        self.assertIn(self.kernel.read_bytes(), output)
        self.assertNotIn(b'<project-resident>', output)
        self.assertNotIn(prefix, output)
        self.assertIn(b'selector unavailable; kernel only', output)

    def test_bundle_provenance_is_independent_of_git_abbreviation(self):
        spec = importlib.util.spec_from_file_location('bundle_build_fixture', ROOT / 'bin/build.py')
        build = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = build
        spec.loader.exec_module(build)
        repo = self.case / 'bundle-source'
        repo.mkdir()
        skills = repo / 'skills'
        skills.mkdir()
        (skills / 'RULES.md').write_text('# Fixture policy\nKeep the complete policy.\n')
        (repo / 'hooks').mkdir()
        (repo / 'hooks/permitted-refusals.json').write_text('{"refusals": {}}')
        githooks = repo / '.githooks'
        githooks.mkdir()
        for hook_name in ('commit-msg', 'pre-push'):
            subprocess.run(['cp', '-p', str(ROOT / '.githooks' / hook_name),
                            str(githooks / hook_name)], check=True, capture_output=True,
                           timeout=10)
        env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                   GIT_CONFIG_NOSYSTEM='1')

        def git(*args):
            return subprocess.check_output(['git', '-C', str(repo), *args],
                                           env=env, stderr=subprocess.PIPE, timeout=10).decode().strip()

        git('init', '--template=')
        git('add', 'skills/RULES.md')
        git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
            '-c', 'commit.gpgsign=false', 'commit', '-m', 'fixture')
        head = git('rev-parse', 'HEAD')
        outputs, abbreviations, metadata = [], [], []
        for length in (7, 16):
            git('config', 'core.abbrev', str(length))
            abbreviations.append(git('rev-parse', '--short', 'HEAD'))
            output = self.case / ('bundle-' + str(length))
            with mock.patch.multiple(build, REPO_ROOT=repo, SOURCE_SKILLS=skills,
                                     DIST=output, BUILD_EPOCH=1700000000), \
                    mock.patch.dict(os.environ, env, clear=True), redirect_stdout(io.StringIO()):
                build.build_rules_bundle({})
            outputs.append((output / 'RULES_BUNDLE.md').read_bytes())
            metadata.append(json.loads((output / 'RULES_BUNDLE.json').read_text()))
        self.assertEqual([len(value) for value in abbreviations], [7, 16])
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual([item['source_commit'] for item in metadata], [head, head])
        self.assertIn(head.encode(), outputs[0])
        self.assertGreater(len(outputs[0]), 0)

        enforcement_commits = []
        for length in (7, 16):
            git('config', 'core.abbrev', str(length))
            output = self.case / ('enforcement-' + str(length))
            with mock.patch.multiple(
                    build, REPO_ROOT=repo, DIST=output,
                    _get_version=mock.Mock(return_value='fixture'),
                    BUILD_EPOCH=1700000000), \
                    mock.patch.dict(os.environ, env, clear=True), \
                    redirect_stdout(io.StringIO()):
                build.build_ca_enforcement()
            manifest = json.loads((output / 'craft-agent/enforcement-manifest.json').read_text())
            enforcement_commits.append(manifest['source_commit'])
        self.assertEqual(enforcement_commits, [head, head])


if __name__ == '__main__':
    unittest.main(verbosity=2)
