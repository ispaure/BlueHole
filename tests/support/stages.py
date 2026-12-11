"""The shared TestStage contract, loaded from Blue Hole's vendored commonUtils.

Test modules declare ``TEST_STAGE = TestStage.SMOKE | REGRESSION | EXTENDED`` and may
override a class or method with ``@stage(TestStage.MEMBER)``. The file is loaded by
path so tests never import the add-on package (or Blender) to read their stage.
"""

import importlib.util
from pathlib import Path
import sys

_NAME = 'bluehole_commonutils_testing_stages'
_SOURCE = Path(__file__).resolve().parents[2] / 'Lib/commonUtils/testing/stages.py'


def load():
    module = sys.modules.get(_NAME)
    if module is None:
        spec = importlib.util.spec_from_file_location(_NAME, _SOURCE)
        module = importlib.util.module_from_spec(spec)
        sys.modules[_NAME] = module
        spec.loader.exec_module(module)
    return module


_stages = load()
TestStage = _stages.TestStage
STAGE_ORDER = _stages.STAGE_ORDER
PROFILES = _stages.PROFILES
stage = _stages.stage
classify = _stages.classify
validate = _stages.validate

__all__ = ['TestStage', 'STAGE_ORDER', 'PROFILES', 'stage', 'classify', 'validate', 'load']
