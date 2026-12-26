#!/usr/bin/env python3
"""Create a new planned Task record in the verified current session."""
import importlib.util
import json
import os
import re
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
LIB = Path(__file__).resolve().parents[1] / 'hooks/lib'
sys.path.insert(0, str(LIB))
from task_gate_bootstrap import bind_native_session, destination, parse_words


def main():
    request = parse_words(['python3', str(Path(__file__).resolve()), *sys.argv[1:]])
    # Before the resolver reads the environment: the native Bash process has the
    # host SDK id but not the hook's verified directory/workspace (#1866).
    bound = bind_native_session()
    spec = importlib.util.spec_from_file_location('task_gate_resolver', LIB / 'resolve-think-gate.py')
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    # The resolver may rewrite session variables as it loads; a bound session
    # must come out of that exactly as it went in.
    if bound and (os.environ.get('CRAFT_SESSION_DIR') != bound or resolver.session_id_from_env() != os.path.basename(bound)):
        raise ValueError('host session binding changed while loading the resolver')
    workspace = os.environ.get('CRAFT_AGENT_WORKSPACE') or os.environ.get('CRAFT_WORKSPACE_DIR') or os.getcwd()
    file, sid = destination(resolver, workspace, request)
    data = {**request, 'sessionId': sid, 'status': 'planned'}
    if re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]*', request['task_id']):
        data['ticket'] = request['task_id']
    file.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if file.resolve() != file:
        raise ValueError('task directory changed during preparation')
    fd, temp = tempfile.mkstemp(dir=file.parent, prefix='.planned-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2)
            stream.write('\n')
        resolver._remember_canonical(str(file.parent.parent.parent), sid, request['task_id'], workspace)
        os.link(temp, file, follow_symlinks=False)
    finally:
        os.unlink(temp)
    print(file)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, TypeError) as exc:
        print('new-task-gate: ' + str(exc), file=sys.stderr)
        sys.exit(2)
