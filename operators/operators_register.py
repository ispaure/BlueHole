"""
Top-level registration and refresh management for Blue Hole operators.

This module orchestrates registration and unregistration of all operator modules.

Child operator modules are responsible for:
- registering their own Blender operator classes
- unregistering their own Blender operator classes

This module is responsible for:
- registration order
- centralized high-level logging
"""

# ----------------------------------------------------------------------------------------------------------------------
# AUTHORSHIP INFORMATION - THIS FILE BELONGS TO THE BLUE HOLE BLENDER PLUGIN https://github.com/ispaure/BlueHole

__author__ = 'Marc-André Voyer'
__copyright__ = 'Copyright (C) 2020-2026, Marc-André Voyer'
__license__ = "MIT License"
__maintainer__ = 'Marc-André Voyer'
__email__ = 'marcandre.voyer@gmail.com'
__status__ = 'Production'

# ----------------------------------------------------------------------------------------------------------------------
# IMPORTS

from ..Lib.commonUtils.runtime.diagnostics import Severity
from ..core.registration import module_registrar

from . import (
    add_ops,
    box_xray_ops,
    directory_ops,
    environment_ops,
    export_send_ops,
    external_addon_ops,
    food_ops,
    help_ops,
    import_ops,
    model_ops,
    music_ops,
    other_ops,
    rename_ops,
    save_ops,
    selection_more_less_ops,
    sort_ops,
    source_control_ops,
    theme_ops,
    transform_ops,
    ui_ops,
    update_ops,
)

# ----------------------------------------------------------------------------------------------------------------------
# REGISTER / UNREGISTER

TOOL_NAME = 'Operators'

register, unregister = module_registrar(TOOL_NAME, (
    add_ops,
    box_xray_ops,
    directory_ops,
    environment_ops,
    export_send_ops,
    external_addon_ops,
    food_ops,
    help_ops,
    import_ops,
    model_ops,
    music_ops,
    other_ops,
    rename_ops,
    save_ops,
    selection_more_less_ops,
    sort_ops,
    source_control_ops,
    theme_ops,
    transform_ops,
    ui_ops,
    update_ops,
), severity=Severity.INFO)
