"""Cross-file references: Blender idnames, help links and the package allowlist.

These are source-only checks. Each guards a reference that the add-on only resolves
when a user clicks something, so a broken one would otherwise surface as a silent
no-op or an error in Blender.
"""

from support.stages import TestStage

TEST_STAGE = TestStage.REGRESSION

import ast
import configparser
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlparse

from support import identifier_inventory as inventory

ROOT = Path(__file__).resolve().parents[2]
# Every Blue Hole-owned operator and menu family; stock and third-party idnames are excluded.
OWNED = re.compile(r'^(wm\.bh_\w+|bh\.\w+|(object|node|uv)\.bh_\w+|BLUEHOLE_MT_\w+|BLUE_HOLE_MT_\w+)$')
GITHUB_BLOB = re.compile(r'^/ispaure/BlueHole/blob/blender-[\d.]+/[a-z]+/(?P<path>.+)$')
HELP_CALL = re.compile(r"get_url_cfg_path\(\),\s*'(\w+)',\s*'(\w+)'")


def _string_constants(path):
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'), str(path))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.declared = set(inventory.collect()['bl_idnames'])
        cls.urls = configparser.ConfigParser(interpolation=None)
        cls.urls.read(ROOT / 'url_database.ini', encoding='utf-8')

    def test_every_owned_idname_reference_has_a_declaring_class(self):
        missing = {}
        for path in inventory.addon_sources():
            for value in _string_constants(path):
                if OWNED.match(value) and value not in self.declared:
                    missing.setdefault(value, set()).add(path.relative_to(ROOT).as_posix())
        for path in sorted((ROOT / 'keymaps').rglob('*.json')):
            for value in re.findall(r'"([\w.]+)"', path.read_text(encoding='utf-8')):
                if OWNED.match(value) and value not in self.declared:
                    missing.setdefault(value, set()).add(path.relative_to(ROOT).as_posix())
        self.assertEqual(missing, {}, 'Referenced Blue Hole operators or menus that no class declares')

    def test_every_help_lookup_names_an_existing_url_entry(self):
        lookups = set()
        for path in inventory.addon_sources():
            lookups.update(HELP_CALL.findall(path.read_text(encoding='utf-8')))
        self.assertTrue(lookups, 'No help URL lookups found; update HELP_CALL if the call changed')
        absent = sorted(f'{section}.{key}' for section, key in lookups if not self.urls.has_option(section, key))
        self.assertEqual(absent, [])

    def test_repository_documentation_links_point_at_tracked_files(self):
        checked = []
        for section in self.urls.sections():
            for key, value in self.urls.items(section):
                url = urlparse(value)
                if url.netloc != 'github.com':
                    continue
                match = GITHUB_BLOB.match(url.path)
                self.assertIsNotNone(match, f'{section}.{key} is not a Blue Hole blob link: {value}')
                relative = unquote(match['path'])
                self.assertTrue((ROOT / relative).is_file(), f'{section}.{key} points at missing {relative}')
                checked.append(relative)
        self.assertTrue(checked)

    def test_package_allowlist_matches_the_checkout(self):
        from Scripts import release_adapter
        try:
            release_adapter.members()
        except ValueError as error:
            self.fail(f'{error}\nReview the change, then regenerate Scripts/package-files.json.')


if __name__ == '__main__':
    unittest.main()
