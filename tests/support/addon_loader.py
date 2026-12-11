"""Import individual add-on modules under a private package name, without Blender.

The add-on uses relative imports, so its modules must load inside a package. This
installs a throwaway package that points at the checkout, plus any stub modules a
test needs (``bpy``, ``core.prefs`` ...), and keeps them in ``sys.modules`` until the
test class finishes, so lazy imports inside functions resolve to the same objects.
"""

import importlib
from pathlib import Path
import sys
import types
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def stub_module(name, *, package=None, **attributes):
    module = types.ModuleType(name)
    if package is not None:
        module.__path__ = [str(package)]
    vars(module).update(attributes)
    return module


def install(test_class, prefix, stubs=None):
    """Install the package and stubs for ``test_class``; return an ``import_module`` function.

    ``stubs`` maps dotted names below the package (``'core.prefs'``) or top-level
    names (``'bpy'``, given with a leading ``'/'``) to attribute dictionaries. A value
    of ``Ellipsis`` installs a package stub that resolves submodules from the checkout.
    """
    modules = {prefix: stub_module(prefix, package=ROOT)}
    for name, attributes in (stubs or {}).items():
        full = name[1:] if name.startswith('/') else prefix + '.' + name
        if attributes is Ellipsis:
            modules[full] = stub_module(full, package=ROOT.joinpath(*name.split('.')))
        else:
            modules[full] = stub_module(full, **attributes)
    patcher = patch.dict(sys.modules, modules)
    patcher.start()
    test_class.addClassCleanup(patcher.stop)
    test_class.addClassCleanup(lambda: [sys.modules.pop(key, None) for key in tuple(sys.modules)
                                        if key == prefix or key.startswith(prefix + '.')])
    return lambda name: importlib.import_module(prefix + '.' + name)
