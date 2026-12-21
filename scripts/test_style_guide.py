import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from style_guide import END, ROOT, START, sync


class StyleGuideTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'docs').mkdir()
        self.registry = self.root / 'docs/style-registry.json'
        self.registry.write_bytes((ROOT / 'docs/style-registry.json').read_bytes())
        self.guide = self.root / 'docs/style-guide.md'
        self.agents = self.root / 'AGENTS.md'
        self.agents.write_text(f'Before\n{START}\n{END}\nAfter\n', encoding='utf-8')

    def test_sync_only_managed_section_and_approved_rules(self):
        self.assertEqual(sync(self.root), ['AGENTS.md', 'docs/style-guide.md'])
        self.assertEqual(sync(self.root), [])
        data = json.loads(self.registry.read_text(encoding='utf-8'))
        data['components']['primary']['rule'] += ' New decision.'
        self.registry.write_text(json.dumps(data), encoding='utf-8')
        before = self.agents.read_bytes(), self.guide.read_bytes()
        with self.assertRaisesRegex(ValueError, 'Stale'):
            sync(self.root, check=True)
        self.assertEqual(before, (self.agents.read_bytes(), self.guide.read_bytes()))
        sync(self.root)
        self.assertEqual(sync(self.root, check=True), [])
        agents = self.agents.read_text(encoding='utf-8')
        self.assertTrue(agents.startswith('Before\n' + START))
        self.assertTrue(agents.endswith(END + '\nAfter\n'))
        self.assertIn('New decision.', agents)
        guide = self.guide.read_text(encoding='utf-8')
        for item in data['components'].values():
            self.assertIn(item['rule'], guide)

    def test_broken_markers_never_overwrite_other_instructions(self):
        for value in (START, END + START, START + START + END):
            self.agents.write_text(value)
            with self.assertRaisesRegex(ValueError, 'markers'):
                sync(self.root)
            self.assertEqual(self.agents.read_text(), value)
            self.assertFalse(self.guide.exists())

    def test_duplicate_registry_keys_rejected(self):
        self.registry.write_text('{"components": {}, "components": {}}')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            sync(self.root)
        self.assertFalse(self.guide.exists())
