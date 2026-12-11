"""
This loads up the Blue Hole Preferences [Help & Update] Section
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

import bpy
from bpy.props import BoolProperty, EnumProperty

from ...core import blend_file
from ...updates import addon_updates
from ...Lib.commonUtils.configuration import legacy as configUtils


# ----------------------------------------------------------------------------------------------------------------------
# DEBUG

show_verbose = True


# ----------------------------------------------------------------------------------------------------------------------
# CODE

class HelpUpdatePG(bpy.types.PropertyGroup):

    update_channel: EnumProperty(
        name='Update channel',
        description='Use the newest compatible Blender branch in this channel',
        items=[('main', 'Main', 'Stable updates'), ('beta', 'Beta', 'Beta updates'),
               ('alpha', 'Alpha', 'Development updates')],
        default='main', update=addon_updates.invalidate,
    )

    # UPDATES -----------------------------------------------------------------------------------------

    # Auto Updates
    auto_update_addon: BoolProperty(
        name='When enabled, addon will update automatically on startup if needed.',
        default=False
    )

    update_version_lst = [('Addon-Only', 'Addon-Only', ''), ('Deluxe', 'Deluxe', '')]

    update_version: EnumProperty(
        name="Update Version",
        description="Defines the version to use when auto-updating.",
        items=update_version_lst,
        default='Addon-Only'
    )


def label_row(path, prop, row, label=''):
    row.label(text=label)
    row.prop(path, prop, text='')


def draw(preference, context, layout):

    column = layout.column()
    updates = column.box()
    updates.label(text='Blue Hole Updates')
    addon_updates.draw_update(updates, details=True)
    updates.label(text='Updates install only when you press Update Blue Hole.')
    updates.label(text='Custom environments are kept; the default environment is updated.')
    column.separator()

    # Support
    row = column.row()
    row.label(text="Support Links:")

    row = column.row()
    row.operator("wm.bh_open_url", text='Guide').url = configUtils.config_section_map(
        blend_file.get_url_cfg_path(), 'BlueHoleWebsite', 'home'
    )
    row.operator("wm.bh_open_url", text='Keymaps').url = configUtils.config_section_map(
        blend_file.get_url_cfg_path(), 'BlueHoleWebsite', 'keymaps'
    )
    row.operator("wm.bh_open_url", text='Pie Menus').url = configUtils.config_section_map(
        blend_file.get_url_cfg_path(), 'BlueHoleWebsite', 'pie_menus'
    )

    row = column.row()
    row.operator("wm.bh_help_submit_feedback", text='Submit Feedback', icon='WINDOW')
    row.operator("wm.bh_join_bh_discord", text='Join the Blue Hole Discord', icon='FUND')


# ----------------------------------------------------------------------------------------------------------------------
# REGISTER / UNREGISTER

def register():
    bpy.utils.register_class(HelpUpdatePG)


def unregister():
    bpy.utils.unregister_class(HelpUpdatePG)

