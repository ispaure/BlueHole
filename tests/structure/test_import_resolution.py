"""Every relative import in the add-on names a module and a binding that exist.

This catches imports that only run inside functions (lazy imports, rarely used
operators) which neither registration nor the Blender smoke test executes.
"""

from support.stages import TestStage

TEST_STAGE = TestStage.SMOKE

import ast
import unittest

from support.identifier_inventory import ROOT, addon_sources


def _module_file(parts):
    base = ROOT.joinpath(*parts)
    if (base / '__init__.py').is_file():
        return base / '__init__.py'
    if base.with_suffix('.py').is_file():
        return base.with_suffix('.py')
    return None


def _bindings(path):
    names, star = set(), False

    def visit(body):
        nonlocal star
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names.update(n.id for target in targets for n in ast.walk(target) if isinstance(n, ast.Name))
            elif isinstance(node, ast.Import):
                names.update((alias.asname or alias.name).split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                star = star or any(alias.name == '*' for alias in node.names)
                names.update(alias.asname or alias.name for alias in node.names)
            elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for field in ('body', 'orelse', 'finalbody'):
                    visit(getattr(node, field, []))
                for handler in getattr(node, 'handlers', []):
                    visit(handler.body)

    visit(ast.parse(path.read_text(encoding='utf-8')).body)
    return names, star


class ImportResolutionTests(unittest.TestCase):
    def test_relative_imports_resolve(self):
        problems = []
        for path in addon_sources():
            relative = path.relative_to(ROOT)
            package = list(relative.with_suffix('').parts[:-1])
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if not isinstance(node, ast.ImportFrom) or not node.level:
                    continue
                base = package[:len(package) - (node.level - 1)] if node.level > 1 else package
                parts = base + (node.module.split('.') if node.module else [])
                target = _module_file(parts)
                if target is None and not ROOT.joinpath(*parts).is_dir():
                    problems.append(f'{relative}:{node.lineno} missing module {".".join(parts)}')
                    continue
                names, star = _bindings(target) if target else (set(), True)
                for alias in node.names:
                    if alias.name == '*' or alias.name in names or star:
                        continue
                    if _module_file(parts + [alias.name]) is None and not ROOT.joinpath(*parts, alias.name).is_dir():
                        problems.append(f'{relative}:{node.lineno} {".".join(parts)} has no {alias.name}')
        self.assertEqual(problems, [])


if __name__ == '__main__':
    unittest.main()
