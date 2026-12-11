"""Package dependency boundaries for the add-on source.

Every relative import between top-level add-on packages, including imports made
inside functions, must appear in ``ALLOWED``.  Imports under ``if TYPE_CHECKING:``
are annotations only and are ignored.  An allowed edge that no longer
exists also fails, so the list shrinks as dependencies are removed and cannot
quietly grow back.  The root ``__init__.py`` is the composition root and may
import anything.
"""

from support.stages import TestStage

TEST_STAGE = TestStage.SMOKE

import ast
from collections import defaultdict
import unittest

from support.identifier_inventory import ROOT, addon_sources

# source package -> packages it may import.
ALLOWED = {
    'core': {'Lib.commonUtils'},
    'pipeline': {'Lib.commonUtils', 'core'},
    'integrations': {'Lib.commonUtils', 'Lib.unreal_remote_execution', 'core', 'pipeline'},
    'keymaps': {'Lib.commonUtils', 'core'},
    'updates': {'core'},
    'preferences': {'Lib.commonUtils', 'core', 'keymaps', 'pipeline', 'updates'},
    'operators': {'Lib.commonUtils', 'core', 'integrations', 'keymaps', 'pipeline', 'updates'},
    'ui': {'Lib.commonUtils', 'core', 'keymaps', 'operators', 'pipeline', 'updates'},
}


def _unit(parts):
    if not parts:
        return None
    if parts[0] == 'Lib' and len(parts) > 1:
        return 'Lib.' + parts[1]
    return parts[0]


def package_edges(root=ROOT):
    edges = defaultdict(set)
    for path in addon_sources(root):
        relative = path.relative_to(root)
        if len(relative.parts) == 1:
            continue
        source = _unit(relative.parts)
        module = list(relative.with_suffix('').parts)
        package = module[:-1]
        tree = ast.parse(path.read_text(encoding='utf-8'), str(path))
        typing_only = {id(child) for node in ast.walk(tree) if isinstance(node, ast.If)
                       and ast.unparse(node.test) in ('TYPE_CHECKING', 'typing.TYPE_CHECKING')
                       for statement in node.body for child in ast.walk(statement)}
        for node in ast.walk(tree):
            if id(node) in typing_only:
                continue
            if not isinstance(node, ast.ImportFrom) or not node.level:
                continue
            base = package[:len(package) - (node.level - 1)] if node.level > 1 else package
            names = node.module.split('.') if node.module else []
            targets = [base + names] if names else [base + [alias.name] for alias in node.names]
            for target in targets:
                unit = _unit(target)
                if unit and unit != source:
                    edges[source].add((unit, str(relative)))
    return edges


class ImportBoundaryTests(unittest.TestCase):
    def test_no_unlisted_package_dependency(self):
        violations = sorted(f'{source} -> {target} ({file})'
                            for source, rows in package_edges().items()
                            for target, file in rows if target not in ALLOWED.get(source, ()))
        self.assertEqual(violations, [], 'New cross-package imports; respect the layering or update ALLOWED.')

    def test_allowed_list_has_no_stale_edges(self):
        actual = {source: {target for target, _ in rows} for source, rows in package_edges().items()}
        stale = sorted(f'{source} -> {target}' for source, targets in ALLOWED.items()
                       for target in targets - actual.get(source, set()))
        self.assertEqual(stale, [], 'Remove dependencies that no longer exist from ALLOWED.')


if __name__ == '__main__':
    unittest.main()
