"""
Registration and runtime management for Blue Hole custom menus.

This module orchestrates registration and unregistration of all custom menu modules,
including the Blue Hole header menu.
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
    containers_menu,
    directories_menu,
    export_send_menus,
    food_menu,
    help_menu,
    import_menu,
    misc_menu,
    music_menu,
    sort_menu,
    source_control_menu,
    theme_menu,
    update_menus,
    header_menu,
)

# ----------------------------------------------------------------------------------------------------------------------
# REGISTER / UNREGISTER

TOOL_NAME = 'Custom Menus'

register, unregister = module_registrar(TOOL_NAME, (
    containers_menu,
    directories_menu,
    export_send_menus,
    food_menu,
    help_menu,
    import_menu,
    misc_menu,
    music_menu,
    sort_menu,
    source_control_menu,
    theme_menu,
    update_menus,
    header_menu,
))
