#!/usr/bin/env python3
"""Each coherence check passes on coherent text and fails when that text is broken."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('coherence', ROOT / 'bin/coherence.py')
coherence = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(coherence)
PHRASES = json.loads((ROOT / coherence.LIMITS).read_text())['banned']


class Coherence(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.write('skills/KERNEL.md', 'The guard refuses this: [refusal:secret-staged].\n')
        self.write('skills/_code-rules.md', 'Use [skill:merge]. It explains how a branch is merged and what to look at after.\n')
        self.write('skills/merge/SKILL.md', '---\nname: merge\ndescription: Merge.\n---\nSee [the rule](../_code-rules.md).\n')
        self.write(coherence.REFUSALS, json.dumps({'refusals': {'secret-staged': {}}}))
        self.write('hooks/guard.py', "raise Refused('secret-staged', 'a key')\n")
        self.limit(coherence.measure(self.root))

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def limit(self, ceilings):
        self.write(coherence.LIMITS, json.dumps({'ceilings': ceilings, 'banned': PHRASES, 'owner_decisions': []}))

    def problems(self, line=None):
        if line:
            self.write('skills/_code-rules.md', line + '\n')
        return '\n'.join(coherence.check(self.root))

    def test_coherent_text_passes(self):
        self.assertEqual(self.problems(), '')
        self.assertEqual(self.problems('Merge when the required checks are green. Reviews never hold work.'), '')

    def test_this_repository_is_within_its_ceilings(self):
        limits = json.loads((ROOT / coherence.LIMITS).read_text())
        self.assertEqual(coherence.size_problems(limits, coherence.measure(ROOT), None), [])

    def test_guard_and_rules_must_agree_both_ways(self):
        self.assertIn('no refusal called made-up', self.problems('The guard refuses it: [refusal:made-up].'))
        self.write(coherence.REFUSALS, json.dumps({'refusals': {'secret-staged': {}, 'new-one': {}}}))
        self.assertIn('the kernel does not explain', self.problems('Nothing.'))

    def test_guard_source_must_match_its_list(self):
        self.write('hooks/guard.py', "raise Refused('secret-staged', 'a key')\nraise Refused('extra', 'x')\n")
        self.assertIn('extra', self.problems())

    def test_a_gate_with_any_name_is_found(self):
        for line in ('The flurb check blocks the merge.', 'Do not commit until the zeta form is complete.',
                     'You may not push without a completed readiness card.', 'A wombat is required before merging.',
                     'Nobody deploys before the council has met.', 'Pushing is denied by the wombat hook.',
                     'No merge without a second pair of eyes.', 'Before merging, a signed card is required.',
                     'The readiness check must pass before you merge.',
                     'Work needs a green light from the steward before it ships.',
                     'A reviewer may hold a change until findings are resolved.'):
            with self.subTest(line):
                self.assertIn('holds work without naming a refusal', self.problems(line))

    def test_known_ceremony_is_found(self):
        for line in ('Write a pre-mortem.', 'Add a Verified-by line.', 'This is a Tier B change.', 'Attach the design note.',
                     'Keep the review record.', 'Wait for approval.',
                     'Every pull request includes a completed readiness card.',
                     'Fill in docs/intake.txt with risk, owner and rollback for each change.'):
            with self.subTest(line):
                self.assertIn('asks for ceremony', self.problems(line))

    def test_dead_references_are_found(self):
        for line, missing in (('[skill:gone]', 'no skill called gone'), ('[rule:gone]', 'no rule called gone'),
                              ('[x](gone.md)', 'no file gone.md'), ('Run `bin/gone.py`.', 'no file bin/gone.py')):
            with self.subTest(line):
                self.assertIn(missing, self.problems(line))

    def test_growth_and_quiet_raises_are_found(self):
        self.assertIn('over its ceiling', self.problems('One long line. ' * 1000))
        before = json.loads((self.root / coherence.LIMITS).read_text())
        sizes = before['ceilings']
        higher = {**before, 'ceilings': {**sizes, 'skills': 9}}
        self.assertIn('raised from 1 to 9', '\n'.join(coherence.size_problems(higher, sizes, before)))
        self.assertIn('phrase removed', '\n'.join(coherence.size_problems({**before, 'banned': []}, sizes, before)))
        self.assertEqual(coherence.size_problems({**higher, 'owner_decisions': ['yes']}, sizes, before), [])


if __name__ == '__main__':
    unittest.main()
