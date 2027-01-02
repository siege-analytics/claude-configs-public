#!/usr/bin/env python3
"""Run everything CI runs: coherence, catalog, build, then every test file in parallel.

CI calls this same file, so a local pass and a CI pass mean the same thing.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = [sys.executable, '-B']
TESTS = ('bin/_test/*_test.py', 'hooks/_test/*_test.py', 'hooks/_test/*.test.sh', 'scripts/ci/*-test.py', 'scripts/ci/test_*.sh',
         'scripts/discipline/test_*.sh', 'skills/detect-ai-fingerprints/test_*.sh', '.github/workflows/_test_*.sh',
         'craft-agent/*.test.cjs')
RUNNERS = {'.py': PYTHON, '.sh': ['bash'], '.cjs': ['node', '--test']}


def run(command):
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as scratch:
        # Resolved, because fixtures reject paths that go through a link.
        place = str(Path(scratch).resolve())
        done = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200,
                              env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'TMPDIR': place, 'RUNNER_TEMP': place})
    return command, done.returncode, done.stdout.decode(errors='replace'), time.monotonic() - started


def report(result):
    command, code, output, seconds = result
    print(f"{'PASS' if code == 0 else 'FAIL'} {seconds:5.0f}s {' '.join(command[-3:])}", flush=True)
    if code:
        print(output[-6000:], flush=True)
    return code == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='', help='commit this change is compared with')
    options = parser.parse_args()
    base = ['--base', options.base] if options.base else []
    ready = [report(run(command)) for command in (
        [*PYTHON, 'bin/coherence.py', *base],
        [*PYTHON, 'bin/skill-inventory.py', '--check'],
        [*PYTHON, 'bin/sync-skill-references.py', '--check'],
        [*PYTHON, 'bin/check-shelf-paths.py'],
        [*PYTHON, 'bin/build.py'],
        [*PYTHON, 'bin/validate-hooks.py', 'dist/claude-code/'],
        [*PYTHON, 'bin/validate-hooks.py', 'dist/craft-agent/'],
    )]
    if options.base:
        ready.append(report(run(['bash', 'skills/detect-ai-fingerprints/scan.sh', '--changed-tests', options.base])))
    tests = sorted(path for pattern in TESTS for path in ROOT.glob(pattern))
    missing = {path.suffix for path in tests if not shutil.which(RUNNERS[path.suffix][0])}
    if missing:
        sys.exit(f'cannot run {missing}: install node and bash')
    with ThreadPoolExecutor(max_workers=(os.cpu_count() or 2) + 1) as pool:
        passed = [report(result) for result in pool.map(
            lambda path: run([*RUNNERS[path.suffix], str(path.relative_to(ROOT))]), tests)]
    print(f'{sum(passed)} of {len(tests)} test files passed')
    return not (all(ready) and tests and all(passed))


if __name__ == '__main__':
    sys.exit(main())
