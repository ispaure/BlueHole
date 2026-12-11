"""Inventory of Blender-facing identifiers that saved data depends on.

Blender stores operator and menu idnames in keymaps, user profiles and the Deluxe
catalog, property names in ``userpref.blend`` and ``.blend`` files, and Blue Hole
stores environment settings under fixed ``.ini`` sections and keys.  Moving or
renaming Python modules must leave all of them unchanged.

The inventory is collected with ``ast`` only, so it runs without Blender.  It is
keyed by identifier, never by file path, so modules can move freely.

Regenerate after an intentional, migrated identifier change with:

    python tests/support/identifier_inventory.py --write
"""

import argparse
import ast
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / 'tests/structure/fixtures/frozen_identifiers.json'
EXCLUDED = ('tests', 'Scripts', 'Lib', '.venv', '.manager-tooling', 'tmp', 'test-results', '.github')
PROPERTY_FACTORIES = frozenset((
    'BoolProperty', 'BoolVectorProperty', 'CollectionProperty', 'EnumProperty', 'FloatProperty',
    'FloatVectorProperty', 'IntProperty', 'IntVectorProperty', 'PointerProperty', 'StringProperty'))


def addon_sources(root=ROOT):
    for path in sorted(root.rglob('*.py')):
        relative = path.relative_to(root)
        if relative.parts[0] in EXCLUDED or '__pycache__' in relative.parts:
            continue
        yield path


def _factory_name(node):
    if isinstance(node, ast.Call):
        function = node.func
        if isinstance(function, ast.Attribute):
            return function.attr
        if isinstance(function, ast.Name):
            return function.id
    return None


def _literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return ast.unparse(node)


def _class_identifiers(node, idnames, properties):
    names = []
    for statement in node.body:
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name) and target.id == 'bl_idname':
                    idnames.add(_literal(statement.value))
        elif (isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name)
              and _factory_name(statement.annotation) in PROPERTY_FACTORIES):
            names.append(statement.target.id)
    if names:
        properties.setdefault(node.name, set()).update(names)


def _type_extensions(tree, extensions):
    # bpy.types.Scene.name = PointerProperty(...) survives in .blend files.
    constants = {target.id: node.value.value for node in tree.body if isinstance(node, ast.Assign)
                 and isinstance(node.value, ast.Constant) for target in node.targets
                 if isinstance(target, ast.Name)}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'setattr'
                and len(node.args) == 3 and _factory_name(node.args[2]) in PROPERTY_FACTORIES
                and ast.unparse(node.args[0]).startswith('bpy.types.')):
            name = node.args[1]
            name = constants.get(name.id, name.id) if isinstance(name, ast.Name) else _literal(name)
            extensions.add(ast.unparse(node.args[0]).removeprefix('bpy.types.') + '.' + name)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or _factory_name(node.value) not in PROPERTY_FACTORIES:
            continue
        for target in node.targets:
            if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Attribute)
                    and ast.unparse(target.value).startswith('bpy.types.')):
                extensions.add(ast.unparse(target).removeprefix('bpy.types.'))


def _ini_settings(tree, settings):
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _factory_name(node) == 'Setting'):
            continue
        values = {keyword.arg: keyword.value for keyword in node.keywords}
        if {'pref_path', 'ini_section', 'ini_value'} <= values.keys():
            settings.add('{} -> [{}] {}'.format(*(_literal(values[key]) for key in
                                                 ('pref_path', 'ini_section', 'ini_value'))))


def collect(root=ROOT):
    idnames, properties, extensions, settings = set(), {}, set(), set()
    for path in addon_sources(root):
        tree = ast.parse(path.read_text(encoding='utf-8'), str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                _class_identifiers(node, idnames, properties)
        _type_extensions(tree, extensions)
        _ini_settings(tree, settings)
    return {
        'bl_idnames': sorted(idnames),
        'class_properties': {name: sorted(values) for name, values in sorted(properties.items())},
        'type_extensions': sorted(extensions),
        'ini_settings': sorted(settings),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--write', action='store_true', help='Replace the frozen snapshot')
    args = parser.parse_args(argv)
    inventory = collect()
    if args.write:
        SNAPSHOT.write_text(json.dumps(inventory, indent=1) + '\n', encoding='utf-8')
        print('Wrote', SNAPSHOT.relative_to(ROOT))
    else:
        json.dump(inventory, sys.stdout, indent=1)
        print()


if __name__ == '__main__':
    main()
