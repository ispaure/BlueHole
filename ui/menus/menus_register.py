"""
Top-level registration and refresh management for Blue Hole menus.

This module orchestrates registration and unregistration of all menu modules.

Child menu modules are responsible for:
- registering their own menus
- unregistering their own menus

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

from ...Lib.commonUtils.runtime.diagnostics import Severity
from ...core.registration import module_registrar

from .custom import custom_menus_register
from .append import append_menus_register
from .override import override_menus_register
from .pie import pies_register

# ----------------------------------------------------------------------------------------------------------------------
# REGISTER / UNREGISTER

TOOL_NAME = 'Menus'

register, unregister = module_registrar(TOOL_NAME, (
    custom_menus_register,
    append_menus_register,
    override_menus_register,
    pies_register,
), severity=Severity.INFO)
