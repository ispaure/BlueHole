"""
Registration and runtime management for Blue Hole append menus.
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

from ....core.registration import module_registrar

from . import (
    VIEW3D_MT_add,
    OUTLINER_MT_object,
)

# ----------------------------------------------------------------------------------------------------------------------
# REGISTER / UNREGISTER

TOOL_NAME = 'Append Menus'

register, unregister = module_registrar(TOOL_NAME, (
    VIEW3D_MT_add,
    OUTLINER_MT_object,
))
