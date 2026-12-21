#!/usr/bin/env python3
"""Native user profile installation, migration and interruption recovery."""
import importlib.util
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

    def test_pending_hash_cannot_claim_a_nonpackage_path(self):
        record = installer.file_record(b'private', False)
        document = {'schema_version': 1, 'source_revision': REVISION,
                    'files': {'skills/private/SKILL.md': record}}
        with patch.object(installer.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)):
            self.assertEqual(installer.previous_records(document, ROOT, REVISION, {}), {})
            document['files']['config.toml'] = record
            with self.assertRaisesRegex(ValueError, 'managed-file receipt'):
                installer.previous_records(document, ROOT, REVISION, {})

    def test_symlink_target_does_not_escape_home(self):
        outside = self.file('outside/private', b'outside')
        (self.home/'skills/demo').symlink_to(outside.parent, target_is_directory=True)
        result = self.apply()
        self.assertIn('skills/demo/SKILL.md', result['preserved_conflicts'])
        self.assertEqual(outside.read_bytes(), b'outside')
        self.assertEqual(list(outside.parent.iterdir()), [outside])


if __name__ == '__main__':
    unittest.main()
