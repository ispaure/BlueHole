"""Blender-facing identifiers must survive module moves and refactors.

See ``identifier_inventory.py`` for what is collected and how to regenerate the
snapshot after an intentional change that ships with a migration.
"""

from support.stages import TestStage

TEST_STAGE = TestStage.SMOKE

import ast
import json
import unittest

from support.identifier_inventory import ROOT, SNAPSHOT, collect


class FrozenIdentifierTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.expected = json.loads(SNAPSHOT.read_text(encoding='utf-8'))
        cls.actual = collect()

    def assertSameSet(self, key):
        expected, actual = set(self.expected[key]), set(self.actual[key])
        self.assertEqual(
            (sorted(expected - actual), sorted(actual - expected)), ([], []),
            f'{key} changed (missing, added). Saved keymaps, profiles or files reference these; '
            'migrate users before regenerating tests/structure/fixtures/frozen_identifiers.json.')

    def test_operator_menu_and_panel_idnames(self):
        self.assertSameSet('bl_idnames')

    def test_registered_property_names(self):
        expected = {f'{owner}.{name}' for owner, names in self.expected['class_properties'].items()
                    for name in names}
        actual = {f'{owner}.{name}' for owner, names in self.actual['class_properties'].items()
                  for name in names}
        self.assertEqual((sorted(expected - actual), sorted(actual - expected)), ([], []))

    def test_type_extension_properties(self):
        self.assertSameSet('type_extensions')

    def test_environment_ini_mapping(self):
        self.assertSameSet('ini_settings')


class FrozenLayoutTests(unittest.TestCase):
    """Paths and root-module names that already-installed releases rely on during self-update."""

    def test_snapshot_markers_exist(self):
        # Every earlier release validates a downloaded update by these paths.
        tree = ast.parse((ROOT / 'updates/update_service.py').read_text(encoding='utf-8'))
        markers = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                       and any(getattr(target, 'id', None) == 'SNAPSHOT_MARKERS' for target in node.targets))
        self.assertIn('operators/operators_register.py', markers)
        self.assertIn('preferences/addon_prefs.py', markers)
        for marker in markers:
            self.assertTrue((ROOT / marker).exists(), marker)

    def test_root_module_keeps_updater_contract(self):
        # Earlier updaters read these from the reloaded root module to detect readiness and unload.
        tree = ast.parse((ROOT / '__init__.py').read_text(encoding='utf-8'))
        names = {target.id for node in ast.walk(tree) if isinstance(node, (ast.Assign, ast.AnnAssign))
                 for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
                 if isinstance(target, ast.Name)}
        names |= {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                  for alias in node.names}
        names |= {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        for name in ('_keymaps_registered', '_addon_registered', '_post_register_error', 'keymaps_register',
                     'register', 'unregister', 'bl_info'):
            self.assertIn(name, names)


if __name__ == '__main__':
    unittest.main()
