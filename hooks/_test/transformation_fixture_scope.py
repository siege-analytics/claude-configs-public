#!/usr/bin/env python3
"""Publication distinguishes test fixture SQL from production transformation work."""
import os
import subprocess
import unittest

import lean_publication_review as reviews


class TransformationScope(unittest.TestCase):
    def fixture(self):
        fixture = reviews.PublicationReview('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        return fixture

    def source(self, fixture, name, text):
        path = fixture.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def callbacks(self, fixture):
        yield fixture.hook()
        yield subprocess.run(['bash', str(reviews.ROOT / 'hooks/git/self-review.sh')],
                             input='refs/heads/feature\n', cwd=fixture.repo, env=fixture.env,
                             capture_output=True, text=True, timeout=20)

    def test_inherited_sql_test_fixture_does_not_require_production_probe(self):
        fixture = self.fixture()
        name = 'fec/tests/test_money_attestation_provider.py'
        self.source(fixture, name, 'SQL = "CREATE TABLE fixture (value INTEGER)"\nVALUE = 1\n')
        fixture.commit()
        self.source(fixture, name, 'SQL = "CREATE TABLE fixture (value INTEGER)"\nVALUE = 2\n')
        fixture.commit()
        for result in self.callbacks(fixture):
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_test_paths_do_not_require_production_transformation_evidence(self):
        for name in ('tests/seed.sql', 'package/__tests__/seed.sql', 'hooks/_test/seed.py',
                     'package/test_seed.py', 'test_seed.py', 'package/seed.test.ts', 'package/seed.spec.js'):
            with self.subTest(path=name):
                fixture = self.fixture()
                fixture.commit()
                self.source(fixture, name, 'CREATE TABLE fixture (value INTEGER);\n')
                fixture.commit()
                for result in self.callbacks(fixture):
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_production_and_mixed_changes_still_require_real_probe_evidence(self):
        for name, text in (('pipelines/schema.sql', 'SELECT 1;\n'),
                           ('pipelines/model.sql.j2', 'SELECT 1;\n'),
                           ('pipelines/load step.py', 'SQL = "CREATE TABLE results (n INTEGER)"\n'),
                           ('testsuite/load.py', 'SQL = "CREATE TABLE results (n INTEGER)"\n'),
                           ('pipelines/runtime.test.assets/model.sql', 'SELECT 1;\n'),
                           ('pipelines/runtime.spec.assets/load.py', 'SQL = "INSERT INTO results VALUES (1)"\n'),
                           ('pipelines/test_fixture.py.assets/load.py', 'SQL = "CREATE TABLE results (n INTEGER)"\n'),
                           ('pipelines/load.py', 'SQL = "INSERT INTO results VALUES (1)"\n')):
            with self.subTest(path=name):
                fixture = self.fixture()
                fixture.commit()
                self.source(fixture, 'fec/tests/test_seed.py', 'SQL = "CREATE TABLE fixture (n INTEGER)"\n')
                self.source(fixture, name, text)
                fixture.commit()
                for result in self.callbacks(fixture):
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('missing both', result.stderr)

    def test_import_setup_and_documentation_do_not_probe_unchanged_writer(self):
        fixture = self.fixture()
        path = 'dags/load.py'
        body = 'import os\nfrom loaders import reader\n\ndef load(rows):\n    rows.write.format("p").save()\n'
        self.source(fixture, path, body)
        self.source(fixture, 'README.md', 'Prior example:\n```sql\nCREATE TABLE sample (x INT);\n```\n')
        fixture.commit()
        setup = ('import sys\n_root = os.path.dirname(os.path.abspath(__file__))\n'
                 'if _root not in sys.path:\n    sys.path.insert(0, _root)\n')
        self.source(fixture, path, body.replace('from loaders', setup + 'from loaders')
                    .replace('import reader', 'import reader  # noqa: E402'))
        with (fixture.repo / 'README.md').open('a') as stream:
            stream.write('Corrected setup instructions.\n')
        fixture.commit()
        # Uncommitted source differs from the published object in both directions.
        self.source(fixture, path, 'sql = "INSERT INTO dirty VALUES (1)"\n')
        for result in self.callbacks(fixture):
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_changed_transform_inputs_removals_and_mixed_changes_require_probe(self):
        initial = ('target = "old"\nimport os\n\ndef load(rows):\n'
                   '    rows = rows.where("region=1")\n    rows.write.format(target).save()\n')
        query = 'SQL = """CREATE TABLE dest AS\nSELECT x FROM src\nWHERE region=1\n"""\n'
        for old, new in [(initial, initial.replace('old', 'new')),
                         (initial, initial.replace('region=1', 'region=2')),
                         (query, query.replace('region=1', 'region=2')), (query, ''), (query, None)]:
            with self.subTest(new=new):
                fixture = self.fixture()
                name = 'pipelines/actual.py'
                self.source(fixture, name, old)
                fixture.commit()
                if new is None:
                    (fixture.repo / name).unlink()
                else:
                    self.source(fixture, name, new)
                self.source(fixture, 'docs/history.md', 'CREATE TABLE used to appear here.\n')
                fixture.commit()
                # A clean-looking working copy cannot hide the committed edit.
                self.source(fixture, name, 'import os\n')
                for result in self.callbacks(fixture):
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(name, result.stderr)

    def test_existing_or_public_setup_and_imports_remain_observable_to_consumers(self):
        setup = ('import os\nimport sys\nROOT = os.path.dirname(os.path.abspath(__file__))\n'
                 'if ROOT not in sys.path:\n    sys.path.insert(0, ROOT)\n')
        writer = 'def save(rows, where):\n    rows.write.format("p").save(where)\n'
        for old, new, exported in [
                (setup, setup.replace('os.path.abspath(__file__)', 'os.path.dirname(os.path.abspath(__file__))'), 'ROOT'),
                (setup.replace('ROOT', '_root'), setup.replace('ROOT', '_root').replace('abspath', 'realpath'), '_root'),
                ('import os\n', '', 'os'), ('import sys\n', '', 'sys'), ('', setup, 'ROOT')]:
            with self.subTest(exported=exported, prior=old):
                fixture = self.fixture()
                self.source(fixture, 'writer.py', old + writer)
                self.source(fixture, 'consumer.py', f'from writer import {exported}, save\n')
                fixture.commit()
                self.source(fixture, 'writer.py', new + writer)
                fixture.commit()
                for result in self.callbacks(fixture):
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn('writer.py', result.stderr)

    def test_large_unrelated_binary_and_many_prose_paths(self):
        fixture = self.fixture()
        fixture.commit()
        (fixture.repo / 'fixture.data').write_bytes(b'\0CREATE TABLE' + bytes(8 * 1024 * 1024))
        for index in range(280):
            self.source(fixture, f'notes/file-{index}.txt', f'plain text {index}\n')
        fixture.commit()
        result = fixture.hook()
        self.assertEqual(result.returncode, 0, result.stderr)



if __name__ == '__main__':
    unittest.main()
