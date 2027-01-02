#!/usr/bin/env python3
"""Fail when the rules contradict the guard, ask for paperwork, point at nothing, or grow.

Changing this test, its phrases or its ceilings is the owner's own decision.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMITS = 'catalog/coherence.json'
REFUSALS = 'hooks/permitted-refusals.json'
DOCS = ('PROJECT.md', 'docs', 'templates', 'craft-agent')
FOLDERS = 'hooks|bin|scripts|skills|catalog|docs|plans|projects|templates|examples|bundles|solutions|wiki|craft-agent'
PATH = re.compile(rf'(?<![\w/.<>-])((?:{FOLDERS})/[\w./-]*\w\.(?:sh|py|md|jsonl?|toml|ya?ml|cjs|tmpl))(?![\w*<])')
LINK = re.compile(r'\]\(([^)\s#]+)(?:#[^)]*)?\)')
TOKEN = re.compile(r'\[(skill|rule|refusal):([a-z0-9-]+)\]')
# Two ways to say that work is held, whatever the gate is called: something blocks an act, or an act waits for
# something. Either one must name a refusal the guard really has.
ACT = r'(?:commit(?:ting|ted|s)?|push(?:ing|ed|es)?|merg(?:e|es|ed|ing)|edit(?:s|ing|ed)?|deploy(?:s|ing|ed|ments?)?|publish(?:ing|ed)?|implement(?:ing|ation)?|proceed(?:ing)?|start(?:ing)? work|delivery)'
HOLDS = re.compile(rf'\b(?:blocks?|holds?|stops?|gates?|prevents?|forbids?)\b (?:the |an? |any |every )?{ACT}\b'
                   rf"|\b(?:do not|don't|must not|may not|cannot|can't|never|no|nobody|nothing)\b (?:\w+ )?{ACT}\b[^.|;]{{0,60}}\b(?:until|unless|without|before)\b"
                   rf'|\b(?:required|mandatory|needed|approved|signed off) (?:before|prior to) (?:the |an? |any |every )?{ACT}\b'
                   rf'|\bbefore (?:you (?:may|can) )?{ACT}\b[^.|;]{{0,40}}\b(?:must|requires?|is required|are required)\b'
                   rf'|\b(?:must|needs?|has to|have to)\b[^.|;]{{0,60}}\bbefore (?:you |it |they |anyone )?(?:{ACT}|ships?)\b'
                   r'|\b(?:may|can|must|should) (?:hold|block|stop|veto)\b[^.|;]{0,40}\buntil\b', re.I)
BLOCKS = re.compile(r'\b(?:hooks?|guards?|gates?)\b[^.|]{0,60}\b(?:blocks?|refuses?|rejects?|denies|stops?)\b'
                    r'|\b(?:blocked|refused|rejected|denied|stopped|enforced) by (?:the |an? |this )?(?:\S+ )?(?:hook|guard|gate)\b', re.I)


def files(root, *names):
    for name in names:
        path = root / name
        yield from sorted(path.rglob('*.md')) if path.is_dir() else [path] if path.is_file() else []


def measure(root):
    skills = root / 'skills'
    own = [p for p in sorted(skills.rglob('SKILL.md')) if 'shelves' not in p.parts]
    rules = sorted(skills.glob('_*-rules.md'))
    described = [re.search(r'^description:(.*?)(?=^\S|\Z)', p.read_text(), re.S | re.M) for p in own]
    return {
        'kernel_characters': len((skills / 'KERNEL.md').read_text()),
        'skill_description_characters': sum(len(m[1]) for m in described if m),
        'rule_files': len(rules),
        'rule_characters': sum(len(p.read_text()) for p in rules),
        'skills': len(own),
        'skill_characters': sum(len(p.read_text()) for p in own),
    }


def guard_problems(root, refusals, texts):
    """Both directions: every refusal is explained in the kernel, and nothing else is said to be refused."""
    if not refusals.is_file():
        return [f'{REFUSALS} is missing: what the guard refuses cannot be compared with the rules']
    allowed = set(json.loads(refusals.read_text())['refusals'])
    explained = {name for kind, name in TOKEN.findall((root / 'skills/KERNEL.md').read_text()) if kind == 'refusal'}
    source = root / 'hooks/guard.py'
    raised = set(re.findall(r"Refused\('([a-z-]+)'", source.read_text())) if source.is_file() else allowed
    found = [f'hooks/guard.py and {REFUSALS} disagree about {name}' for name in sorted(raised ^ allowed)]
    found += [f'skills/KERNEL.md: the guard refuses {name}, which the kernel does not explain' for name in sorted(allowed - explained)]
    for path, text in texts.items():
        for number, line in enumerate(text.splitlines(), 1):
            named = [name for kind, name in TOKEN.findall(line) if kind == 'refusal']
            found += [f'{path}:{number}: the guard has no refusal called {name}' for name in named if name not in allowed]
            if not named and (held := BLOCKS.search(line) or HOLDS.search(line)):
                found.append(f'{path}:{number}: holds work without naming a refusal: {held[0]!r}')
    return found


def ceremony_problems(phrases, texts):
    banned = re.compile('|'.join(f'(?:{p})' for p in phrases), re.I)
    return [f'{path}:{number}: asks for ceremony: {match[0]!r}' for path, text in texts.items()
            for number, line in enumerate(text.splitlines(), 1) if (match := banned.search(line))]


def reference_problems(root, texts):
    slugs = {('shelves--' if 'shelves' in p.parts[:-2] else '') + p.parent.name for p in (root / 'skills').rglob('SKILL.md')}
    slugs |= {f'{p.parents[2].name}--{p.parent.name}' for p in (root / 'projects').glob('*/skills/*/SKILL.md')}
    rules = {p.name[1:-9] for p in (root / 'skills').glob('_*-rules.md')}
    rules |= {f'{p.parent.name}-' for p in (root / 'projects').glob('*/_rules.md')}
    found = []
    for path, text in texts.items():
        here = (root / path).parent
        for number, line in enumerate(text.splitlines(), 1):
            for kind, name in TOKEN.findall(line):
                if kind != 'refusal' and name not in (slugs if kind == 'skill' else rules):
                    found.append(f'{path}:{number}: no {kind} called {name}')
            links = [t for t in LINK.findall(line) if not re.match(r'[a-z]+:|/|<|\$', t) and re.search(r'[/.]', t)]
            for target in PATH.findall(line) + links:
                if not (root / target).exists() and not (here / target).exists():
                    found.append(f'{path}:{number}: no file {target}')
    return found


def size_problems(limits, sizes, before):
    found = [f'{name} is {sizes[name]}, over its ceiling of {ceiling}: remove something'
             for name, ceiling in limits['ceilings'].items() if sizes[name] > ceiling]
    found += [f'{name} is measured but has no ceiling' for name in sizes if name not in limits['ceilings']]
    decided = before is not None and len(limits['owner_decisions']) > len(before['owner_decisions'])
    if before is not None and not decided:
        found += [f'{name}: ceiling raised from {old} to {limits["ceilings"].get(name)} without an owner decision'
                  for name, old in before['ceilings'].items() if limits['ceilings'].get(name, old + 1) > old]
        found += [f'banned phrase removed without an owner decision: {phrase}'
                  for phrase in before['banned'] if phrase not in limits['banned']]
    return found


def previous(root, base):
    """The limits on the branch this change targets, or None when that branch has none yet."""
    if not base:
        return None
    subprocess.run(['git', '-C', str(root), 'rev-parse', '--verify', '--quiet', base + '^{commit}'],
                   check=True, capture_output=True, timeout=20)
    shown = subprocess.run(['git', '-C', str(root), 'show', f'{base}:{LIMITS}'], capture_output=True, text=True, timeout=20)
    return json.loads(shown.stdout) if shown.returncode == 0 else None


def check(root, base='', refusals=None):
    limits = json.loads((root / LIMITS).read_text())
    instructions = {str(p.relative_to(root)): p.read_text() for p in files(root, 'skills', 'projects', 'README.md', 'CONTRIBUTING.md')
                    if 'shelves' not in p.parts}
    everything = {**instructions, **{str(p.relative_to(root)): p.read_text() for p in files(root, *DOCS)}}
    return (guard_problems(root, refusals or root / REFUSALS, instructions)
            + ceremony_problems(limits['banned'], instructions)
            + reference_problems(root, everything)
            + size_problems(limits, measure(root), previous(root, base)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='', help='commit whose ceilings may not be exceeded')
    parser.add_argument('--refusals', type=Path, help='read the guard\'s list from another checkout')
    options = parser.parse_args()
    problems = check(ROOT, options.base, options.refusals)
    print('\n'.join(problems) or 'The rules are coherent.')
    print(json.dumps(measure(ROOT)))
    return bool(problems)


if __name__ == '__main__':
    sys.exit(main())
