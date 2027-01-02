#!/usr/bin/env python3
"""Translate local Git events to the existing bounded effective-policy evaluator.

Local policy decisions are bypassable feedback. Configured receipts never assert
live backend invocation or protected provider authority.
"""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

sys.dont_write_bytecode = True

import selected_registration as registration

ep = registration.ep
require = registration.require


def runtime_environment():
    """Keep shell descendants from writing bytecode into the pinned package."""
    return dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def denies(bound, target):
    """Whether the consumer's own branch policy forbids a direct push to this protected branch."""
    loaded = ep.load_registered_inputs(Path(bound['policy_root']), registration_source=Path(bound['policy_inputs']),
                                       registration_sha256=bound['policy_inputs_sha256'])
    result = ep.explain(loaded['contract'], loaded['policy'], loaded['selection'], ep.default_context(bound['identity'], []),
                        {'type': 'feature-merge', 'target_branch': target}, selection_source=loaded['registration']['selection_source'])
    require(result['state'] == 'resolved', 'native policy identity is unresolved')
    return result['decision']['policy'] != 'allow'


def parse_arguments(argv):
    """Keep native payloads outside the control parser, including help handling."""
    if argv and argv[0] in ('commit-msg', 'pre-push'):
        event = argv[0]
        require(argv[1:2] == ['--'], 'native events require -- before Git arguments')
        arguments = argv[2:]
        expected = 1 if event == 'commit-msg' else 2
        require(len(arguments) == expected, event + ' requires exactly ' + str(expected) + ' Git arguments')
        return argparse.Namespace(event=event, arguments=arguments, binding=None, command=None)
    parser = argparse.ArgumentParser(description=__doc__, add_help=False, allow_abbrev=False,
        epilog='Native usage: commit-msg -- MESSAGE_FILE | pre-push -- REMOTE LOCATION')
    parser.add_argument('event', choices=('prompt', 'settings'))
    parser.add_argument('--binding', required=True, action='append')
    parser.add_argument('--command', action='append')
    if argv in (['--help'], ['-h']):
        parser.print_help()
        return None
    args = parser.parse_args(argv)
    require(len(args.binding) == 1, 'exactly one settings binding is required')
    args.binding = args.binding[0]
    if args.event == 'settings':
        require(args.command is not None and len(args.command) == 1, 'exactly one settings command is required')
        args.command = args.command[0]
    else:
        require(args.command is None, 'prompt does not accept a command')
    return args


def main(argv=None):
    stack, native = ExitStack(), False  # A fault never blocks Git itself.
    try:
        args = parse_arguments(list(sys.argv[1:] if argv is None else argv))
        if args is None:
            return 0
        native = args.event in ('commit-msg', 'pre-push')
        repo = Path.cwd()
        raw = args.binding if args.binding is not None else registration.git(repo, 'config', '--local', '--get', registration.BINDING_KEY)
        bound = ep.parse_json(raw, 'independently registered native inputs')
        registered_repo = Path(bound['git_repo'])
        if args.event in ('commit-msg', 'pre-push'):
            require(Path(registration.git(repo, 'rev-parse', '--show-toplevel')).resolve() == registered_repo,
                    'native registration belongs to another repository')
        pending = Path(registration.git(registered_repo, 'rev-parse', '--git-path', 'selected-registration-pending.json'))
        if not pending.is_absolute():
            pending = registered_repo / pending
        require(not pending.exists(), 'interrupted registration is unusable; recover before retry')
        generation_command = False
        if 'generation_store' in bound:
            bound, definition, activation_token = stack.enter_context(registration.generation_binding(bound))
            selected_entry = Path(bound['hooks_root']) / 'bin/native_git.py'
            if selected_entry.resolve() != Path(__file__).resolve():
                # Hold the shared lock while the selected scaffold executes. Git
                # payloads retain the accepted native -- boundary unchanged.
                return subprocess.run([sys.executable, '-B', str(selected_entry),
                    *(sys.argv[1:] if argv is None else argv)], timeout=120, env=runtime_environment()).returncode
            generation_command = True
        else:
            definition = registration.verify_runtime(bound)
        if args.event == 'settings':
            template = ep.read_json(Path(bound['hooks_root']) / 'hooks/settings-snippet.json')
            allowed = [[part.replace('${package}', bound['hooks_root']) for part in shlex.split(hook['command'])]
                       for _, groups in sorted(template['hooks'].items()) for group in groups for hook in group['hooks']]
            vector = json.loads(args.command)
            if generation_command:
                require(type(vector) is int and 0 <= vector < len(allowed), 'invalid selected settings command index')
                vector = allowed[vector]
                if definition['adapter'] == 'policy':
                    require(vector == ['python3', '-B', str(Path(bound['hooks_root']) / 'bin/native_git.py'), 'prompt'],
                            'unsupported generation prompt vector')
                    args.event = 'prompt'
                else:
                    return subprocess.run(vector, timeout=90, env=runtime_environment()).returncode
            else:
                require(vector in allowed and definition['adapter'] == 'siege-compatibility', 'unregistered settings command vector')
                return subprocess.run(vector, timeout=90, env=runtime_environment()).returncode
        if args.event == 'prompt':
            event = ep.parse_json(sys.stdin.buffer.read(), 'prompt event')
            result = subprocess.run([sys.executable, '-B', str(Path(bound['hooks_root']) / 'bin/resolve-load-set.py'),
                '--repo', bound['identity'], '--prompt', event.get('prompt', ''), '--render-hook', '--mode', 'on'],
                capture_output=True, text=True, timeout=30, env=runtime_environment())
            require(result.returncode == 0, result.stderr)
            print(result.stdout, end='')
            return 0
        if definition['adapter'] == 'siege-compatibility':
            command = Path(bound['hooks_root']) / 'compatibility/.githooks' / args.event
            result = subprocess.run([str(command), *args.arguments], timeout=90, env=runtime_environment())
            return result.returncode
        if args.event == 'pre-push':
            for line in sys.stdin.read().splitlines():
                fields = line.split()
                target = fields[2].removeprefix('refs/heads/') if len(fields) == 4 else ''
                if target in definition['protected_targets'] and denies(bound, target):
                    print('Refused (protected-branch): policy denied a direct push to ' + target + '. Open a pull request.', file=sys.stderr)
                    return 1
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print('note: native Git hook did not run: ' + str(exc), file=sys.stderr)
        return 0 if native else 1
    finally:
        stack.close()


if __name__ == '__main__':
    raise SystemExit(main())
