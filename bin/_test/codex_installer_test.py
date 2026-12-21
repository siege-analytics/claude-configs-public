#!/usr/bin/env python3
"""Native user profile installation, migration and interruption recovery."""
from contextlib import contextmanager, redirect_stderr
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'bin'))
spec = importlib.util.spec_from_file_location('native_codex_installer', ROOT/'bin/install-codex.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)
REVISION = 'a' * 40


class CodexInstall(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name).resolve() / 'native codex'
        (self.home / 'skills').mkdir(parents=True)
        self.expected = {'AGENTS.md': (b'new kernel', False),
                         'skills/demo/SKILL.md': (b'new skill', False),
                         'skills/demo/script.py': (b'new script', True),
                         'skills/_rule.md': (b'new rule', False)}
        self.prior = {'AGENTS.md': (b'old kernel', False),
                      'skills/demo/SKILL.md': (b'old skill', False),
                      'skills/demo/obsolete.md': (b'old support', False)}
        self.receipt = self.home / installer.RECEIPT

    def file(self, name, data):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def apply(self, owned=None, verify=lambda: None):
        return installer.install_files(self.home, self.expected, owned or {}, REVISION,
                                       verify, installer.trust.snapshot(self.receipt, missing=True))

    def test_fresh_install_and_idempotence_preserve_nonmanaged(self):
        config = self.file('config.toml', b'operator preference')
        plugin = self.file('skills/.system/tool/SKILL.md', b'system managed')
        result = self.apply()
        self.assertEqual(result['files'], installer.records(self.expected))
        self.assertEqual(result['state'], 'verified')
        for name, (data, executable) in self.expected.items():
            path = self.home/name
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(bool(path.stat().st_mode & 0o100), executable)
        inode = (self.home/'skills/demo/SKILL.md').stat().st_ino
        self.apply(result['files'])
        self.assertEqual((self.home/'skills/demo/SKILL.md').stat().st_ino, inode)
        self.assertEqual(config.read_bytes(), b'operator preference')
        self.assertEqual(plugin.read_bytes(), b'system managed')

    def test_upgrade_owned_bytes_retains_obsolete_and_operator_file(self):
        for name, (data, _) in self.prior.items():
            self.file(name, data)
        notes = self.file('skills/demo/operator.txt', b'own note')
        result = self.apply(installer.records(self.prior))
        self.assertEqual(result['files'], installer.records(self.expected))
        self.assertEqual(notes.read_bytes(), b'own note')
        self.assertFalse((self.home/'skills/demo/obsolete.md').exists())
        retired = list((self.home/'.siege-retired').glob('*/artifact'))
        self.assertEqual(len(retired), 1)
        self.assertEqual(retired[0].read_bytes(), b'old support')

    def test_operator_owned_skill_collision_is_preserved_whole(self):
        operator = self.file('skills/demo/SKILL.md', b'private skill')
        result = self.apply()
        self.assertEqual(operator.read_bytes(), b'private skill')
        self.assertFalse((self.home/'skills/demo/script.py').exists())
        self.assertIn('skills/demo/SKILL.md', result['preserved_conflicts'])
        self.assertEqual(result['state'], 'partial')

    def test_operator_global_kernel_conflict_fails_before_mutation(self):
        operator = self.file('AGENTS.md', b'private instructions')
        with self.assertRaisesRegex(ValueError, 'operator AGENTS.md'):
            self.apply()
        self.assertEqual(operator.read_bytes(), b'private instructions')
        self.assertFalse(self.receipt.exists())
        self.assertFalse((self.home/'skills/demo').exists())

    def test_legacy_receipt_uses_prior_source_bytes_not_claimed_names(self):
        prior = installer.records(self.prior)
        package = dict(prior, **{'skills/other/SKILL.md': installer.file_record(b'other', False)})
        document = {'source_revision': REVISION, 'skills_installed': ['demo', 'forged'],
                    'kernel_sha256': prior['AGENTS.md']['sha256']}
        with patch.object(installer.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)):
            recovered = installer.previous_records(document, ROOT, REVISION, package)
        self.assertEqual(recovered, prior)
        self.file('AGENTS.md', b'old kernel')
        self.file('skills/demo/SKILL.md', b'old skill')
        changed = self.file('skills/demo/obsolete.md', b'operator changed')
        result = self.apply(recovered)
        self.assertEqual(changed.read_bytes(), b'operator changed')
        self.assertIn('skills/demo/obsolete.md', result['preserved_conflicts'])

    def test_partial_install_retains_prior_conflict_ownership(self):
        for name, (data, _) in self.prior.items():
            self.file(name, data)
        changed = self.file('skills/demo/obsolete.md', b'operator changed')
        owned = installer.records(self.prior)
        sources = {name: 'b' * 40 for name in owned}
        result = installer.install_files(self.home, self.expected, owned, REVISION,
            lambda: None, installer.trust.snapshot(self.receipt, missing=True), sources)
        self.assertEqual(result['previous_conflicts'], {'b' * 40: {
            'skills/demo/obsolete.md': owned['skills/demo/obsolete.md']}})
        self.assertEqual(changed.read_bytes(), b'operator changed')
        changed.write_bytes(b'old support')
        restored = self.apply({**result['files'], **result['previous_conflicts']['b' * 40]})
        self.assertEqual(restored['state'], 'verified')
        self.assertFalse(changed.exists())

    def test_main_move_does_not_publish_success_receipt_and_retry_converges(self):
        calls = []
        def verify():
            calls.append(True)
            if len(calls) == 2:
                raise ValueError('main moved')
        with self.assertRaisesRegex(ValueError, 'main moved'):
            self.apply(verify=verify)
        self.assertFalse(self.receipt.exists())
        result = self.apply()
        self.assertEqual(result['files'], installer.records(self.expected))

    def test_retired_custom_skill_retains_its_support(self):
        for name, (data, _) in self.prior.items():
            self.file(name, data)
        entry = self.file('skills/demo/SKILL.md', b'customized entry')
        support = self.home / 'skills/demo/obsolete.md'
        self.expected = {'AGENTS.md': self.expected['AGENTS.md']}
        result = self.apply(installer.records(self.prior))
        self.assertEqual(entry.read_bytes(), b'customized entry')
        self.assertEqual(support.read_bytes(), b'old support')
        self.assertIn('skills/demo/SKILL.md', result['preserved_conflicts'])
        self.assertIn('skills/demo/obsolete.md', result['preserved_conflicts'])

    def test_multiple_interrupted_generations_keep_adopted_ownership(self):
        a, b, c = 'a' * 40, 'b' * 40, 'c' * 40
        packages = {
            a: {'AGENTS.md': (b'A', False)},
            b: {'AGENTS.md': (b'B', False)},
            c: {'AGENTS.md': (b'C', False)},
        }
        @contextmanager
        def frozen(repo, revision, layout):
            yield revision, None
        revision = a
        original_publish = installer.trust.publish_bytes

        def stop_before_receipt(path, before, raw, **kwargs):
            if path == self.receipt:
                raise OSError('interruption after kernel B')
            return original_publish(path, before, raw, **kwargs)

        def stop_before_kernel(path, before, raw, **kwargs):
            if path == self.home / 'AGENTS.md':
                raise OSError('interruption after journal C')
            return original_publish(path, before, raw, **kwargs)

        with patch.object(installer.build, 'frozen_deploy_build', frozen), \
             patch.object(installer.build, 'validate_deploy_source', side_effect=lambda _: revision), \
             patch.object(installer, 'package_files', side_effect=lambda source, _: packages[source]), \
             patch.object(installer.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)):
            installer.install(self.home)
            revision = b
            with patch.object(installer.trust, 'publish_bytes', stop_before_receipt):
                with self.assertRaisesRegex(OSError, 'interruption after kernel B'):
                    installer.install(self.home)
            self.assertEqual((self.home/'AGENTS.md').read_bytes(), b'B')
            revision = c
            with patch.object(installer.trust, 'publish_bytes', stop_before_kernel):
                with self.assertRaisesRegex(OSError, 'interruption after journal C'):
                    installer.install(self.home)
            self.assertEqual((self.home/'AGENTS.md').read_bytes(), b'B')
            result = installer.install(self.home)
        self.assertEqual(result['state'], 'verified')
        self.assertEqual((self.home/'AGENTS.md').read_bytes(), b'C')

    def test_first_publication_does_not_use_hard_links(self):
        with patch.object(installer.trust, 'rename_noreplace_at', wraps=installer.trust.rename_noreplace_at) as move:
            result = self.apply()
        self.assertEqual(move.call_count, len(self.expected) + 2)
        self.assertEqual(result['state'], 'verified')
        for path in (self.receipt, self.home/'skills/.siege-configs-pending.json', self.home/'AGENTS.md'):
            self.assertEqual(path.stat().st_nlink, 1)

    def test_first_publication_never_overwrites_racing_file(self):
        original = installer.trust.rename_noreplace_at
        target = self.home/'AGENTS.md'

        def race(src_fd, src_name, dst_fd, dst_name):
            if dst_name == 'AGENTS.md':
                target.write_bytes(b'operator created')
            return original(src_fd, src_name, dst_fd, dst_name)

        with patch.object(installer.trust, 'rename_noreplace_at', race):
            with self.assertRaisesRegex(ValueError, 'concurrent file creation'):
                self.apply()
        self.assertEqual(target.read_bytes(), b'operator created')
        self.assertFalse(self.receipt.exists())

    def test_concurrent_retirement_restores_unauthorized_edit(self):
        name = 'skills/demo/obsolete.md'
        path = self.file(name, b'old support')
        saved = installer.existing_file(self.home, name)
        original = installer.trust.rename_noreplace_at

        def race(src_fd, src_name, dst_fd, dst_name):
            if src_name == path.name:
                path.write_bytes(b'operator edited')
            return original(src_fd, src_name, dst_fd, dst_name)

        with patch.object(installer.trust, 'rename_noreplace_at', race):
            with self.assertRaisesRegex(ValueError, 'current version restored'):
                installer.retire_file(self.home, name, saved)
        self.assertEqual(path.read_bytes(), b'operator edited')

    def test_concurrent_retirement_keeps_new_replacement(self):
        name = 'skills/demo/obsolete.md'
        path = self.file(name, b'old support')
        saved = installer.existing_file(self.home, name)
        original = installer.trust.rename_noreplace_at

        def race(src_fd, src_name, dst_fd, dst_name):
            if src_name == path.name:
                path.write_bytes(b'operator edited')
                original(src_fd, src_name, dst_fd, dst_name)
                path.write_bytes(b'new operator entry')
            else:
                original(src_fd, src_name, dst_fd, dst_name)

        with patch.object(installer.trust, 'rename_noreplace_at', race):
            with self.assertRaisesRegex(ValueError, 'active replacement kept') as outcome:
                installer.retire_file(self.home, name, saved)
        self.assertIsInstance(outcome.exception.__cause__, FileExistsError)
        self.assertEqual(path.read_bytes(), b'new operator entry')
        retained = list((self.home/'.siege-retired').glob('*/artifact'))
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0].read_bytes(), b'operator edited')

    def test_concurrent_retirement_restores_unverifiable_symlink(self):
        name = 'skills/demo/obsolete.md'
        path = self.file(name, b'old support')
        outside = self.file('outside', b'operator file')
        saved = installer.existing_file(self.home, name)
        original = installer.trust.rename_noreplace_at

        def race(src_fd, src_name, dst_fd, dst_name):
            if src_name == path.name:
                path.unlink()
                path.symlink_to(outside)
            return original(src_fd, src_name, dst_fd, dst_name)

        with patch.object(installer.trust, 'rename_noreplace_at', race):
            with self.assertRaisesRegex(ValueError, 'current version restored'):
                installer.retire_file(self.home, name, saved)
        self.assertTrue(path.is_symlink())
        self.assertEqual(path.readlink(), outside)
        self.assertEqual(outside.read_bytes(), b'operator file')

    def test_pending_hash_cannot_claim_a_nonpackage_path(self):
        record = installer.file_record(b'private', False)
        document = {'schema_version': 1, 'source_revision': REVISION,
                    'files': {'skills/private/SKILL.md': record}}
        with patch.object(installer.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)):
            self.assertEqual(installer.previous_records(document, ROOT, REVISION, {}), {})
            document['files']['config.toml'] = record
            with self.assertRaisesRegex(ValueError, 'managed-file receipt'):
                installer.previous_records(document, ROOT, REVISION, {})

    def test_shared_duplicate_upgrades_only_existing_owned_files(self):
        shared = self.home.parent / '.agents'
        entry = shared / 'skills/demo/SKILL.md'
        entry.parent.mkdir(parents=True)
        entry.write_bytes(b'old skill')
        other = shared / 'skills/independent/SKILL.md'
        other.parent.mkdir()
        other.write_bytes(b'other skill')
        old = installer.records(self.prior)
        result = installer.install_files(self.home, self.expected, old, REVISION,
            lambda: None, installer.trust.snapshot(self.receipt, missing=True), shared=shared)
        self.assertEqual(entry.read_bytes(), b'new skill')
        self.assertEqual(other.read_bytes(), b'other skill')
        self.assertFalse((shared/'skills/demo/script.py').exists())
        self.assertEqual(result['shared_discovery']['files'], {
            'skills/demo/SKILL.md': installer.file_record(b'new skill', False)})
        inode = entry.stat().st_ino
        repeated = installer.install_files(self.home, self.expected, result['files'], REVISION,
            lambda: None, installer.trust.snapshot(self.receipt), shared=shared)
        self.assertEqual(repeated, result)
        self.assertEqual(entry.stat().st_ino, inode)

    def test_shared_custom_entry_preserves_entire_skill_and_reports_partial(self):
        shared = self.home.parent / '.agents'
        entry = shared / 'skills/demo/SKILL.md'
        entry.parent.mkdir(parents=True)
        entry.write_bytes(b'custom skill')
        support = entry.parent / 'script.py'
        support.write_bytes(b'old script')
        self.prior['skills/demo/script.py'] = (b'old script', False)
        result = installer.install_files(self.home, self.expected, installer.records(self.prior), REVISION,
            lambda: None, installer.trust.snapshot(self.receipt, missing=True), shared=shared)
        self.assertEqual(result['state'], 'partial')
        self.assertEqual(result['shared_discovery']['preserved_conflicts'],
            ['skills/demo/SKILL.md', 'skills/demo/script.py'])
        self.assertEqual(entry.read_bytes(), b'custom skill')
        self.assertEqual(support.read_bytes(), b'old script')

    def test_shared_symlink_and_obsolete_file_are_preserved(self):
        shared = self.home.parent / '.agents'
        entry = shared / 'skills/demo/SKILL.md'
        entry.parent.mkdir(parents=True)
        entry.write_bytes(b'old skill')
        obsolete = entry.parent / 'obsolete.md'
        obsolete.write_bytes(b'old support')
        outside = self.file('outside', b'private')
        (shared/'skills/_rule.md').symlink_to(outside)
        result = installer.reconcile_shared_skills(shared, self.expected, installer.records(self.prior), lambda: None)
        self.assertEqual(result['preserved_conflicts'], ['skills/_rule.md', 'skills/demo/obsolete.md'])
        self.assertEqual(obsolete.read_bytes(), b'old support')
        self.assertEqual(outside.read_bytes(), b'private')
        self.assertEqual(entry.read_bytes(), b'new skill')

    def test_shared_conflict_retains_exact_prior_ownership_for_later_retry(self):
        shared = self.home.parent / '.agents'
        entry = shared / 'skills/demo/SKILL.md'
        entry.parent.mkdir(parents=True)
        entry.write_bytes(b'operator temporarily changed')
        old = installer.records(self.prior)
        sources = {name: 'b' * 40 for name in old}
        result = installer.reconcile_shared_skills(shared, self.expected, old, lambda: None, sources)
        self.assertEqual(result['previous_conflicts'], {'b' * 40: {
            'skills/demo/SKILL.md': old['skills/demo/SKILL.md']}})
        entry.write_bytes(b'old skill')
        recovered = installer.reconcile_shared_skills(shared, self.expected,
            result['previous_conflicts']['b' * 40], lambda: None)
        self.assertEqual(recovered['preserved_conflicts'], [])
        self.assertEqual(entry.read_bytes(), b'new skill')

    def test_cli_reports_missing_receipt_key(self):
        with patch.object(installer, 'install', side_effect=KeyError('source_revision')), \
             patch.object(sys, 'argv', ['install-codex.py', '--codex-home', str(self.home)]), \
             redirect_stderr(io.StringIO()) as output:
            self.assertEqual(installer.main(), 1)
        self.assertIn('source_revision', output.getvalue())

    def test_cli_reports_failed_git_and_build_operations(self):
        for error in (subprocess.SubprocessError('Git failure'), installer.build.BuildError('build failure')):
            with self.subTest(error=error), patch.object(installer, 'install', side_effect=error), \
                 patch.object(sys, 'argv', ['install-codex.py', '--codex-home', str(self.home)]), \
                 redirect_stderr(io.StringIO()) as output:
                self.assertEqual(installer.main(), 1)
            self.assertIn(str(error), output.getvalue())

    def test_dangling_shared_parent_is_a_conflict(self):
        shared = self.home.parent / '.agents'
        shared.symlink_to(self.home.parent / 'missing', target_is_directory=True)
        report = installer.reconcile_shared_skills(shared, self.expected, {}, lambda: None)
        self.assertEqual(report['preserved_conflicts'], [str(shared/'skills')])
        self.assertTrue(shared.is_symlink())

    def test_missing_shared_root_is_not_created(self):
        shared = self.home.parent / '.agents'
        report = installer.reconcile_shared_skills(shared, self.expected, {}, lambda: None)
        self.assertEqual(report['files'], {})
        self.assertFalse(shared.exists())

    def test_symlink_target_does_not_escape_home(self):
        outside = self.file('outside/private', b'outside')
        (self.home/'skills/demo').symlink_to(outside.parent, target_is_directory=True)
        result = self.apply()
        self.assertIn('skills/demo/SKILL.md', result['preserved_conflicts'])
        self.assertEqual(outside.read_bytes(), b'outside')
        self.assertEqual(list(outside.parent.iterdir()), [outside])


    def test_claude_home_uses_consumer_package_and_recovers_interruption(self):
        operator = self.home.parent / 'operator'
        home = operator / '.claude'
        (home / 'skills/synced').mkdir(parents=True)
        settings = home / 'settings.json'
        settings.write_bytes(b'user settings')
        synced = home / 'skills/synced/SKILL.md'
        synced.write_bytes(b'personal synced material')
        output = self.home.parent / 'built'
        skills = output / 'claude-code/skills'
        (skills / 'demo').mkdir(parents=True)
        (skills / 'KERNEL.md').write_bytes(b'rendered Claude kernel')
        (skills / 'demo/SKILL.md').write_bytes(b'Claude skill')
        (output / 'flat/skills/demo').mkdir(parents=True)
        (output / 'flat/skills/demo/SKILL.md').write_bytes(b'Codex skill')

        @contextmanager
        def frozen(*args):
            yield ROOT, output

        publish = installer.trust.publish_bytes
        def interrupt_entry(path, before, data, **kwargs):
            if path == home / 'CLAUDE.md':
                raise OSError('interrupted before Claude entry')
            return publish(path, before, data, **kwargs)

        with patch.object(Path, 'home', return_value=operator), \
             patch.object(installer.build, 'frozen_deploy_build', frozen), \
             patch.object(installer.build, 'validate_deploy_source', return_value=REVISION), \
             patch.object(installer.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)):
            with patch.object(installer.trust, 'publish_bytes', side_effect=interrupt_entry):
                with self.assertRaisesRegex(OSError, 'interrupted before Claude entry'):
                    installer.install(home, consumer='claude')
            self.assertFalse((home / 'CLAUDE.md').exists())
            self.assertEqual((home / 'skills/KERNEL.md').read_bytes(), b'rendered Claude kernel')
            result = installer.install(home, consumer='claude')
            repeated = installer.install(home, consumer='claude')

        self.assertEqual(result, repeated)
        self.assertEqual(result['state'], 'verified')
        self.assertEqual((home / 'CLAUDE.md').read_bytes(), b'@skills/KERNEL.md\n')
        self.assertEqual((home / 'skills/demo/SKILL.md').read_bytes(), b'Claude skill')
        self.assertEqual(settings.read_bytes(), b'user settings')
        self.assertEqual(synced.read_bytes(), b'personal synced material')
        self.assertFalse((home / 'AGENTS.md').exists())
        self.assertNotIn('shared_discovery', result)
        self.assertEqual(result['files'], installer.records(installer.claude_package_files(ROOT, output)))

    def test_claude_conflicting_kernel_refuses_before_writes(self):
        expected = {'CLAUDE.md': (b'@skills/KERNEL.md\n', False),
                    'skills/KERNEL.md': (b'package kernel', False),
                    'skills/demo/SKILL.md': (b'demo', False)}
        for name in ('CLAUDE.md', 'skills/KERNEL.md'):
            with self.subTest(name=name):
                operator = self.file(name, b'operator instruction')
                with self.assertRaisesRegex(ValueError, 'operator ' + name):
                    installer.install_files(self.home, expected, {}, REVISION, lambda: None,
                                            installer.trust.snapshot(self.receipt, missing=True),
                                            kernel_name='CLAUDE.md')
                self.assertEqual(operator.read_bytes(), b'operator instruction')
                self.assertFalse(self.receipt.exists())
                self.assertFalse((self.home / 'skills/demo').exists())
                operator.unlink()

    def test_claude_refuses_other_host_profiles_and_missing_package_kernel(self):
        operator = self.home.parent / 'operator'
        with patch.object(Path, 'home', return_value=operator):
            for target in (operator / '.codex', operator / '.agents', operator / '.claude/skills/synced'):
                with self.subTest(target=target), self.assertRaisesRegex(ValueError, 'independent Claude home'):
                    installer.install(target, consumer='claude')
        with self.assertRaisesRegex(ValueError, 'Claude package kernel is missing'):
            installer.claude_package_files(ROOT, self.home.parent / 'absent')

    def test_native_target_cannot_alias_another_host_profile(self):
        operator = self.home.parent / 'operator'
        operator.mkdir()
        for profile, consumer in (('.codex', 'claude'), ('.claude', 'codex')):
            physical = self.home.parent / ('physical-' + profile[1:])
            physical.mkdir()
            (operator / profile).symlink_to(physical, target_is_directory=True)
            with patch.object(Path, 'home', return_value=operator), \
                 patch.object(installer.build, 'validate_deploy_source', side_effect=AssertionError('build authority consulted')):
                with self.assertRaisesRegex(ValueError, 'outside source and other host profiles'):
                    installer.install(physical, consumer=consumer)
            self.assertEqual(list(physical.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
