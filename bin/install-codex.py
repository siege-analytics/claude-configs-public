#!/usr/bin/env python3
"""Install a verified native Core package into a selected home."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

import build

ROOT = Path(__file__).resolve().parents[1]
trust = build._deploy_module(ROOT / 'bin/craft-workspace-trust.py', 'codex_install_trust')
RECEIPT = Path('skills/.siege-configs-install.json')
REVISION = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'[0-9a-f]{64}')


def package_files(source: Path, output: Path) -> dict:
    """Keep the native global kernel small and use the existing flat skills."""
    files = {'AGENTS.md': ((source / 'skills/KERNEL.md').read_bytes(), False)}
    return collect_skill_files(files, output / 'flat/skills')


def claude_package_files(_source: Path, output: Path) -> dict:
    """Mount the rendered package kernel using Claude's native import syntax."""
    skills = output / 'claude-code/skills'
    if not (skills / 'KERNEL.md').is_file():
        raise ValueError('Claude package kernel is missing')
    return collect_skill_files({'CLAUDE.md': (b'@skills/KERNEL.md\n', False)}, skills)


def collect_skill_files(files, skills):
    for path in skills.rglob('*'):
        if path.is_file():
            relative = (Path('skills') / path.relative_to(skills)).as_posix()
            files[relative] = (path.read_bytes(), bool(path.stat().st_mode & stat.S_IXUSR))
    return files


def file_record(data, executable):
    return {'sha256': hashlib.sha256(data).hexdigest(), 'executable': executable}


def records(files):
    return {name: file_record(*value) for name, value in files.items()}


def managed_name(name, kernel_name='AGENTS.md'):
    if not isinstance(name, str):
        return False
    path = Path(name)
    return (name == kernel_name or (len(path.parts) > 1 and path.parts[0] == 'skills'
            and all(not part.startswith('.') for part in path.parts) and path.as_posix() == name))


def previous_records(document, repo, current_revision, current_records, *, kernel_name='AGENTS.md', package_reader=None):
    if not document:
        return {}
    package_reader = package_reader or package_files
    revision = document.get('source_revision', '')
    if not isinstance(revision, str) or not REVISION.fullmatch(revision):
        raise ValueError('invalid previous native installation revision')
    ancestor = subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor', revision, current_revision],
                              env=build._deploy_git_environment(), timeout=15)
    if ancestor.returncode:
        raise ValueError('previous native installation revision is not in current main ancestry')
    if document.get('schema_version') == 1:
        files = document.get('files')
        if not isinstance(files, dict) or any(
            not managed_name(name, kernel_name) or not isinstance(value, dict) or
            not isinstance(value.get('sha256'), str) or not DIGEST.fullmatch(value['sha256']) or
            type(value.get('executable')) is not bool for name, value in files.items()
        ):
            raise ValueError('invalid prior native managed-file receipt')
        if revision == current_revision:
            verified = current_records
        else:
            with build.frozen_deploy_build(repo, revision, 'flat') as (source, output):
                verified = records(package_reader(source, output))
        return {name: record for name, record in files.items() if record == verified.get(name)}
    if kernel_name != 'AGENTS.md' or 'schema_version' in document or not isinstance(document.get('skills_installed'), list):
        raise ValueError('unknown native installation receipt; recover the previous installer record')
    # The old hand-installed receipt contains names rather than hashes. Rebuild
    # the recorded accepted ancestor; only matching prior bytes establish an
    # existing file's ownership. No directory or file is owned by its name alone.
    if revision == current_revision:
        old = current_records
    else:
        with build.frozen_deploy_build(repo, revision, 'flat') as (source, output):
            old = records(package_files(source, output))
    if document.get('kernel_sha256') != old['AGENTS.md']['sha256']:
        raise ValueError('legacy receipt does not match the reviewed prior kernel')
    slugs = document['skills_installed']
    if any(not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9-]+', slug) for slug in slugs):
        raise ValueError('invalid installed skill name in legacy receipt')
    # Top-level references accompany the native install. Limit directory
    # ownership to the exact installed skill names in the manual receipt.
    return {name: record for name, record in old.items() if name == 'AGENTS.md'
            or len(Path(name).parts) == 2 or Path(name).parts[1] in slugs}


def existing_file(home, name):
    """Validate physical parents and take a no-follow file snapshot."""
    path = home / name
    for parent in reversed([path.parent, *path.parent.parents]):
        if parent.exists() or parent.is_symlink():
            trust.physical_directory(parent)
    if not path.parent.exists():
        return {'raw': None, 'fingerprint': None, 'parent_identity': None}
    return trust.snapshot(path, missing=True)


def create_parents(home, parent):
    current = home
    for part in parent.relative_to(home).parts:
        current = current / part
        current.mkdir(mode=0o700, exist_ok=True)
        trust.physical_directory(current)


def installed_record(path, saved):
    if saved['raw'] is None:
        return None
    current = path.lstat()
    if (current.st_dev, current.st_ino, current.st_ctime_ns) != (saved['fingerprint'][0], saved['fingerprint'][1], saved['fingerprint'][4]):
        raise ValueError(f'file changed during inspection: {path}')
    return file_record(saved['raw'], bool(current.st_mode & stat.S_IXUSR))


def reconcile_shared_skills(shared, expected, owned, verify_source, ownership_sources=None):
    """Reconcile existing duplicate files in the standard user discovery root."""
    report = {'root': str(shared / 'skills'), 'files': {}, 'preserved_conflicts': [],
              'previous_conflicts': {}}
    root = shared / 'skills'
    if not shared.exists() and not shared.is_symlink():
        return report
    try:
        trust.physical_directory(shared)
        if not root.exists() and not root.is_symlink():
            return report
        trust.physical_directory(root)
    except (OSError, ValueError):
        report['preserved_conflicts'].append(str(root))
        return report

    desired_records = records(expected)
    snapshots = {}
    conflicts = set()
    # Inspect only paths belonging to current or verified preceding packages.
    # A custom entry point protects its whole duplicate skill directory.
    for name in sorted(set(expected) | set(owned)):
        if not name.startswith('skills/'):
            continue
        path = shared / name
        try:
            saved = existing_file(shared, name)
            current = installed_record(path, saved)
        except (OSError, ValueError):
            conflicts.add(name)
            continue
        if current is not None:
            snapshots[name] = (saved, current)
            if (current not in (desired_records.get(name), owned.get(name)) or name not in expected
                    or path.stat().st_uid != os.geteuid()):
                conflicts.add(name)
    protected = {str(Path(name).parent) for name in conflicts if name.endswith('/SKILL.md')}
    verify_source()
    for name, (saved, current) in snapshots.items():
        if any(str(parent) in protected for parent in Path(name).parents):
            conflicts.add(name)
        if name in conflicts:
            continue
        desired = desired_records[name]
        if current != desired:
            data, executable = expected[name]
            trust.publish_bytes(shared / name, saved, data, executable=executable, atomic_create=True)
        report['files'][name] = desired
    for name, desired in report['files'].items():
        if installed_record(shared / name, existing_file(shared, name)) != desired:
            raise ValueError(f'shared skill changed during installation: {name}')
    verify_source()
    report['preserved_conflicts'] = sorted(conflicts)
    for name in conflicts:
        if name in (ownership_sources or {}):
            predecessor = ownership_sources[name]
            report['previous_conflicts'].setdefault(predecessor, {})[name] = owned[name]
    return report


def install_files(home, expected, owned, revision, verify_source, before, ownership_sources=None, shared=None, shared_owned=None, shared_sources=None, *, kernel_name='AGENTS.md'):
    """Plan exact-file updates before writes, preserving conflicting operator files."""
    expected_records = records(expected)
    conflicts = []
    changes = []
    accepted = {}
    # A colliding SKILL.md owns its whole skill directory. Never add package
    # support files to a different operator-defined skill of the same name.
    conflicting_skills = set()
    for name in set(expected) | set(owned):
        if not name.endswith("/SKILL.md"):
            continue
        try:
            current = installed_record(home / name, existing_file(home, name))
        except (OSError, ValueError):
            conflicting_skills.add(str(Path(name).parent))
            continue
        if current is not None and current not in (owned.get(name), expected_records.get(name)):
            conflicting_skills.add(str(Path(name).parent))
    for name in sorted(set(expected) | set(owned)):
        if any(str(parent) in conflicting_skills for parent in Path(name).parents):
            conflicts.append(name)
            continue
        path = home / name
        try:
            saved = existing_file(home, name)
            current = installed_record(path, saved)
        except (OSError, ValueError):
            conflicts.append(name)
            continue
        desired = expected_records.get(name)
        if desired is not None and current == desired:
            accepted[name] = desired
        elif current is None or current == owned.get(name):
            if desired is not None:
                changes.append((name, saved, expected[name], desired))
                accepted[name] = desired
            elif current is not None:
                # Preserve obsolete bytes as an explicit recovery copy outside
                # SKILL discovery; do not delete an unknown or modified file.
                changes.append((name, saved, None, None))
        else:
            conflicts.append(name)
    required_kernel = {kernel_name}
    if kernel_name == 'CLAUDE.md':
        required_kernel.add('skills/KERNEL.md')
    for name in sorted(required_kernel.intersection(conflicts)):
        raise ValueError(f'operator {name} differs from Core; reconcile that global instruction before installing')
    verify_source()
    receipt = home / RECEIPT
    # Write a recovery journal before the first file mutation. An interruption
    # may leave mixed generations; on retry the exact previous/new hash pairs
    # can be adopted without treating user changes as installation-owned files.
    journal = home / 'skills/.siege-configs-pending.json'
    journal_before = existing_file(home, 'skills/.siege-configs-pending.json')
    # Keep adopted predecessor ownership until the new receipt commits. A
    # second interrupted upgrade must still recognize mixed older generations.
    previous_pending = {}
    for name, previous_revision in (ownership_sources or {}).items():
        if name in owned and owned[name] != accepted.get(name):
            previous_pending.setdefault(previous_revision, {})[name] = owned[name]
    pending = {'schema_version': 1, 'source_revision': revision, 'files': accepted,
               'previous_conflicts': previous_pending}
    pending_raw = json.dumps(pending, sort_keys=True).encode() + b'\n'
    if journal_before['raw'] != pending_raw:
        trust.publish_bytes(journal, journal_before, pending_raw, atomic_create=True)
    if kernel_name == 'CLAUDE.md':
        # Publish the import entry after its managed kernel exists.
        changes.sort(key=lambda change: change[0] == kernel_name)
    for name, saved, desired, _ in changes:
        path = home / name
        if desired is None:
            # Retirement moves the exact old bytes into the recovery directory
            # only after rechecking the version, with no overwrite of an
            # existing recovery file.
            retire_file(home, name, saved)
        else:
            create_parents(home, path.parent)
            trust.publish_bytes(path, saved, desired[0], executable=desired[1], atomic_create=True)
    for name, expected_record in accepted.items():
        if installed_record(home / name, existing_file(home, name)) != expected_record:
            raise ValueError(f'installed bytes changed before receipt: {name}')
    verify_source()
    previous_conflicts = {}
    for name in conflicts:
        if name in (ownership_sources or {}):
            previous_revision = ownership_sources[name]
            previous_conflicts.setdefault(previous_revision, {})[name] = owned[name]
    result = {'schema_version': 1, 'source_revision': revision,
              'previous_conflicts': previous_conflicts,
              'installed_at': datetime.now(timezone.utc).isoformat(), 'files': accepted,
              'state': 'partial' if conflicts else 'verified',
              'skills_installed': sorted(name.split('/')[1] for name in accepted
                  if name.startswith('skills/') and name.count('/') == 2 and name.endswith('/SKILL.md')),
              'preserved_conflicts': conflicts,
              'kernel_sha256': accepted[kernel_name]['sha256']}
    if shared is not None:
        result['shared_discovery'] = reconcile_shared_skills(
            shared, expected, shared_owned if shared_owned is not None else owned, verify_source,
            shared_sources if shared_sources is not None else ownership_sources)
        if result['shared_discovery']['preserved_conflicts']:
            result['state'] = 'partial'
    # A stable, complete repeated install needs no receipt rewrite.
    existing_receipt = trust.document(before)
    if {k:v for k,v in result.items() if k != 'installed_at'} == {k:v for k,v in existing_receipt.items() if k != 'installed_at'}:
        result = existing_receipt
    else:
        trust.publish_bytes(receipt, before, json.dumps(result, indent=2, sort_keys=True).encode() + b'\n', atomic_create=True)
    if trust.document(trust.snapshot(receipt)) != result:
        raise ValueError('native installation receipt changed after publication')
    return result


def retire_file(home, name, saved):
    """Move one verified obsolete file with no blind deletion or overwrite."""
    path = home / name
    parent_fd = trust.open_physical_directory(path.parent)
    try:
        # Existing private recovery convention keeps retained evidence outside
        # the installed profile's discoverable skill tree.
        retired = home / '.siege-retired'
        retired.mkdir(mode=0o700, exist_ok=True)
        if retired.stat().st_mode & 0o077:
            raise ValueError('retired artifact recovery directory must be private')
        trust.physical_directory(retired)
        # A fresh private directory supplies an unused destination name. If an
        # external writer races the rename, the moved bytes remain recoverable.
        folder = Path(tempfile.mkdtemp(prefix='retired-', dir=retired))
        retired_fd = trust.open_physical_directory(folder)
        try:
            current = trust.snapshot_at(parent_fd, path.name)
            if (current['parent_identity'], current['fingerprint']) != (
                    saved['parent_identity'], saved['fingerprint']):
                raise ValueError(f'obsolete file changed: {name}')
            trust.rename_noreplace_at(parent_fd, path.name, retired_fd, 'artifact')
            try:
                retained = trust.snapshot_at(retired_fd, 'artifact')
                verified = trust.same_version(retained, saved)
            except (OSError, ValueError):
                # A raced symlink, hardlink, or other unverifiable path
                # must also be restored without following it.
                verified = False
            if not verified:
                # The version moved was never authorized for retirement. Restore
                # to the unused active path atomically, or retain it if another
                # writer has already created a replacement there.
                try:
                    trust.rename_noreplace_at(retired_fd, 'artifact', parent_fd, path.name)
                except FileExistsError as error:  # noqa: writing-tests-5 handler cause and retained recovery bytes tested
                    raise ValueError(f'obsolete file changed during retirement; active replacement kept, displaced bytes retained in {folder}') from error
                raise ValueError(f'obsolete file changed during retirement; current version restored: {name}')
            (folder / 'receipt.json').write_text(json.dumps({'path': name, 'sha256': retained['fingerprint'][-1]}) + '\n')
        finally:
            os.close(retired_fd)
    finally:
        os.close(parent_fd)


def install(home, repo=ROOT, *, consumer='codex'):
    if consumer not in ('codex', 'claude'):
        raise ValueError('unsupported native installation target')
    is_claude = consumer == 'claude'
    label = 'Claude' if is_claude else 'Codex'
    kernel_name = 'CLAUDE.md' if is_claude else 'AGENTS.md'
    package_reader = claude_package_files if is_claude else package_files
    if not home.is_absolute() or home.resolve() != home:
        raise ValueError(f'{label} home must be an absolute physical path; use its resolved directory')
    profile = Path.home() / '.claude'
    prohibited_paths = [repo, Path.home(), Path.home()/'.craft-agent', Path.home()/'.agents']
    if is_claude:
        prohibited_paths.append(Path.home()/'.codex')
    if not is_claude or home not in (profile, profile.resolve()):
        prohibited_paths.append(profile)
    for prohibited in prohibited_paths:
        for protected in {prohibited, prohibited.resolve()}:
            if home == protected or prohibited != Path.home() and (home in protected.parents or protected in home.parents):
                raise ValueError(f'select an independent {label} home, outside source and other host profiles')
    revision = build.validate_deploy_source(repo)
    if not revision:
        raise ValueError(f'{label} installation requires exact current remote main')

    def verify_source():
        if build.validate_deploy_source(repo) != revision:
            raise ValueError(f'remote main changed during {label} installation; retry from its current exact revision')

    with build.frozen_deploy_build(repo, revision, 'flat') as (source, output):
        expected = package_reader(source, output)
    for ancestor in reversed(home.parents):
        if ancestor.exists() or ancestor.is_symlink():
            trust.physical_directory(ancestor)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    trust.physical_directory(home)
    (home / 'skills').mkdir(mode=0o700, exist_ok=True)
    trust.physical_directory(home / 'skills')
    with trust.activation_lock(home / RECEIPT):
        before = trust.snapshot(home / RECEIPT, missing=True)
        prior = trust.document(before)
        owned = previous_records(prior, repo, revision, records(expected), kernel_name=kernel_name, package_reader=package_reader)
        # Partial runs retain verified previous source ownership only for the
        # conflicted files. A later operator reconciliation can recover them.
        ownership_sources = {name: prior['source_revision'] for name in owned}
        historical = prior.get('previous_conflicts', {})
        if not isinstance(historical, dict):
            raise ValueError('invalid retained conflict ownership')
        for previous_revision, files in historical.items():
            previous = {'schema_version': 1, 'source_revision': previous_revision, 'files': files}
            validated = previous_records(previous, repo, revision, records(expected), kernel_name=kernel_name, package_reader=package_reader)
            owned.update(validated)
            ownership_sources.update({name: previous_revision for name in validated})
        pending = trust.document(trust.snapshot(home / 'skills/.siege-configs-pending.json', missing=True))
        if pending and (pending.get('source_revision'), pending.get('files')) != (
                prior.get('source_revision'), prior.get('files')):
            # A pending journal never assigns ownership to arbitrary paths.
            # Reconstruct its source, then admit only its exact recorded bytes.
            historical = pending.get('previous_conflicts', {})
            if not isinstance(historical, dict):
                raise ValueError('invalid pending predecessor ownership')
            candidates = [{'schema_version': 1, 'source_revision': previous_revision, 'files': files}
                          for previous_revision, files in historical.items()]
            candidates.append(pending)
            for candidate in candidates:
                pending_records = previous_records(candidate, repo, revision, records(expected), kernel_name=kernel_name, package_reader=package_reader)
                for name, record in pending_records.items():
                    try:
                        current = installed_record(home / name, existing_file(home, name))
                    except (OSError, ValueError) as error:
                        print(f"Pending ownership not adopted for {name}: {error}", file=sys.stderr)
                        continue  # Leave a conflicting operator path for the ordinary install plan.
                    if current == record:
                        owned[name] = record
                        ownership_sources[name] = candidate['source_revision']
        shared = Path.home() / '.agents' if not is_claude and home == Path.home() / '.codex' else None
        shared_owned = dict(owned)
        shared_sources = dict(ownership_sources)
        if shared is not None:
            previous_shared = prior.get('shared_discovery', {}).get('previous_conflicts', {})
            if not isinstance(previous_shared, dict):
                raise ValueError('invalid retained shared discovery ownership')
            for previous_revision, files in previous_shared.items():
                previous = {'schema_version': 1, 'source_revision': previous_revision, 'files': files}
                validated = previous_records(previous, repo, revision, records(expected), kernel_name=kernel_name, package_reader=package_reader)
                shared_owned.update(validated)
                shared_sources.update({name: previous_revision for name in validated})
        return install_files(home, expected, owned, revision, verify_source, before,
                             ownership_sources, shared, shared_owned, shared_sources, kernel_name=kernel_name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--codex-home', type=Path)
    target.add_argument('--claude-home', type=Path)
    args = parser.parse_args()
    home = args.claude_home if args.claude_home is not None else args.codex_home
    consumer = 'claude' if args.claude_home is not None else 'codex'
    label = 'Claude' if consumer == 'claude' else 'Codex'
    try:
        result = install(home, consumer=consumer)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, build.BuildError) as error:  # noqa: writing-tests-5 handler diagnostics tested through CLI return codes
        print(f'{label} installation failed: {error}', file=sys.stderr)
        return 1
    print(f"Core {result['source_revision']} at {home}: {len(result['files'])} verified managed files ({result['state']})")
    shared = result.get('shared_discovery')
    if shared is not None:
        print(f"Shared discovery {shared['root']}: {len(shared['files'])} verified existing files, "
              f"{len(shared['preserved_conflicts'])} preserved conflicts")
    elif consumer == 'codex':
        print('Shared user discovery is outside this custom Codex-home install.')
    else:
        print('Claude skills and instruction entry installed. User settings and global hooks remain outside this installation target.')
    if result['state'] == 'partial':
        print(f"Preserved conflicting operator paths; see {home / RECEIPT}")
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
