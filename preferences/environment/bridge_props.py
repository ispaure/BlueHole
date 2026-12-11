"""
Enter description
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
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from ...pipeline.environment import platform_paths
from ...core.prefs import prefs

# ----------------------------------------------------------------------------------------------------------------------
# DEBUG

show_verbose = True


# ----------------------------------------------------------------------------------------------------------------------
# CODE

class BridgePG(bpy.types.PropertyGroup):

    active_container_group_tab: EnumProperty(
        name="Container Group",
        description="Choose which container group settings to display",
        items=[
            ('ASSET', "Asset Containers", "Asset container identification and structure rules"),
            ('LOOSE', "Loose Mesh", "Loose Mesh batch export (no container required)"),
        ],
        default='ASSET',
    )

    axis_exp_lst = [('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', ''),
                    ('-X', '-X', ''), ('-Y', '-Y', ''), ('-Z', '-Z', '')]

    # EXPORT PIPELINE OVERRIDES ----------------------------------------------------------------------------------------

    # Pre-Export Validation operator
    enable_pre_export_override: BoolProperty(
        name="Enable Pre-Export Validation",
        description=(
            "Run a custom operator before exporting each Asset Container. "
            "The operator can perform one or more validation checks and should only allow the export to continue "
            "when validation succeeds."
        ),
        default=False
    )

    op_pre_export_override: StringProperty(
        name="Pre-Export Validation Operator",
        description=(
            "Operator IDName to execute before exporting each Asset Container "
            "(example: wm.my_pre_export_validation). "
            "The operator will receive two StringProperty arguments: 'root_name', containing the Blender object name "
            "of the container root, and 'path', containing the expected full export path. "
            "This hook is intended for asset validation or preparation before the export begins. "
            "The operator may internally run one or more validation functions; its result will determine whether "
            "Blue Hole continues with the export."
        ),
        default=""
    )

    # Post-Export Validation operator
    enable_post_export_override: BoolProperty(
        name="Enable Post-Export Validation",
        description=(
            "Run a custom operator after exporting each Asset Container. "
            "The operator can perform validation or processing that requires the exported file to already exist "
            "and should only allow downstream processing to continue when validation succeeds."
        ),
        default=False
    )

    op_post_export_override: StringProperty(
        name="Post-Export Validation Operator",
        description=(
            "Operator IDName to execute after an Asset Container has been exported "
            "(example: wm.my_post_export_validation). "
            "The operator will receive two StringProperty arguments: 'root_name', containing the Blender object name "
            "of the container root, and 'path', containing the full export path. "
            "This hook is intended for validation or processing that requires the exported file to already exist. "
            "The operator may internally run one or more validation functions; its result will determine whether "
            "Blue Hole continues with downstream processing."
        ),
        default=""
    )

    # Set Game Engine
    engine_lst = [('unreal', 'Unreal', ''),
                  ('unity', 'Unity', ''),
                  ('godot', 'Godot', ''),
                  ('disabled', 'Disabled', '')]
    active_game_engine: EnumProperty(name="Solution",
                                     description="Defines the game engine used for send/export",
                                     items=engine_lst,
                                     default='unreal')

    # SOURCE CONTENT PATHS ---------------------------------------------------------------------------------------------
    sc_path: StringProperty(name='Source Content Root Path',
                            subtype='DIR_PATH',
                            description='Root Directory in which all Source Content Asset Directory Structures '
                                        'reside. \nNeeds to be set for Send to Unreal, Unity or Godot',
                            default='<Define Path Here>')

    sc_path_alternate: StringProperty(name='Source Content Root Path (Alternate)',
                                      subtype='DIR_PATH',
                                      description='Root Directory (Alternate) in which all Source Content Asset Directory Structures '
                                                  'reside. Optional path used as fallback. In case of doubt, ignore.',
                                      default='<Define Alternate Path Here (Optional)>')

    sc_path_mac: StringProperty(name='Source Content Root Path',
                                subtype='DIR_PATH',
                                description='Root Directory in which all Source Content Asset Directory Structures '
                                            'reside. \nNeeds to be set for Send to Unreal, Unity or Godot',
                                default='<Define Path Here>')

    sc_path_mac_alternate: StringProperty(name='Source Content Root Path (Alternate)',
                                          subtype='DIR_PATH',
                                          description='Root Directory (Alternate) in which all Source Content Asset Directory Structures '
                                                      'reside. Optional path used as fallback. In case of doubt, ignore.',
                                          default='<Define Alternate Path Here (Optional)>')

    sc_path_linux: StringProperty(name='Source Content Root Path',
                                  subtype='DIR_PATH',
                                  description='Root Directory in which all Source Content Asset Directory Structures '
                                              'reside. \nNeeds to be set for Send to Unreal, Unity or Godot',
                                  default='<Define Path Here>')

    sc_path_linux_alternate: StringProperty(name='Source Content Root Path (Alternate)',
                                            subtype='DIR_PATH',
                                            description='Root Directory (Alternate) in which all Source Content Asset Directory Structures '
                                                        'reside. Optional path used as fallback. In case of doubt, ignore.',
                                            default='<Define Alternate Path Here (Optional)>')

    # EXPORTS: BATCH SELECTION -----------------------------------------------------------------------------------------

    # Hierarchy Root to 0,0,0
    exp_select_zero_root_transform: BoolProperty(
        name='When enabled, sets the selected objects root transforms to 0 upon export.',
        default=True)

    # EXPORTS: ASSET HIERARCHIES (UNREAL) ------------------------------------------------------------------------------

    # Hierarchy Root to 0,0,0
    ue_bridge_zero_root_transform: BoolProperty(
        name='When enabled, sets the hierarchy root transforms to 0 upon export.',
        default=True)

    # Include animation
    ue_bridge_include_animation: BoolProperty(name='When enabled, includes animation in export.',
                                              default=False)

    # Use Automated Export
    ue_automated: BoolProperty(name='Enable Automated Import in Unreal (bypassing the FBX Import Options Window)',
                               default=True)

    # Import Materials
    ue_import_materials: BoolProperty(name='Enable import of materials in Unreal.', default=False)

    # Import Textures
    ue_import_textures: BoolProperty(name='Enable import of textures in Unreal.', default=False)

    # Compute weighted normals
    ue_compute_weighted_normals: BoolProperty(name='Compute weighted normals in Unreal.', default=True)

    # Recompute normals
    ue_recompute_normals: BoolProperty(name='Recompute normals in Unreal.', default=False)

    # Recompute tangents
    ue_recompute_tangents: BoolProperty(name='Recompute tangents in Unreal.', default=False)

    # Enable as Nanite Mesh
    ue_enable_nanite: BoolProperty(name='Enable nanite in Unreal.', default=False)

    # Nanite: Keep Triangle Percent
    ue_nanite_keep_triangle_percent: FloatProperty(
        name='Keep Triangle Percent',
        description='Percentage of source triangles Nanite should keep.',
        default=100.0,
        min=0.0,
        max=100.0
    )

    # Nanite: Trim Relative Error
    ue_nanite_trim_relative_error: FloatProperty(
        name='Trim Relative Error',
        description='Relative error used when trimming Nanite geometry.',
        default=0.0,
        min=0.0
    )

    # Nanite: Fallback Target
    ue_nanite_fallback_target: EnumProperty(
        name='Fallback Target',
        description='Target method used to generate the Nanite fallback mesh.',
        items=[
            ('relative_error', 'Relative Error', ''),
            ('percent_triangles', 'Percent Triangles', ''),
        ],
        default='relative_error'
    )

    # Apply Mesh Modifiers on Export
    ue_use_mesh_modifiers: BoolProperty(name='Apply Mesh Modifiers upon Export', default=True)

    # Override Send operator
    ue_enable_send_override: BoolProperty(
        name="Override Send to Unreal",
        description="Use a custom operator instead of Blue Hole's default Unreal send",
        default=False
    )

    ue_op_send_override: StringProperty(
        name="Send to Unreal Override Operator",
        description=(
            "Operator IDName to run instead of Blue Hole's default Unreal send "
            "(example: wm.my_send_unreal). "
            "This operator will be executed once for every Asset Container being sent. "
            "It will receive a StringProperty named 'path' containing the full file path "
            "to the exported FBX file for that container. "
            "The override operator is responsible for communicating with Unreal and "
            "triggering the asset import using this exported file."
        ),
        default=""
    )

    # Override Rename operator
    ue_enable_rename_override: BoolProperty(
        name="Override Rename to Unreal",
        description="Use a custom operator instead of Blue Hole's default Unreal rename",
        default=False
    )

    ue_op_rename_override: StringProperty(
        name="Rename in Unreal Override Operator",
        description=(
            "Operator IDName to run instead of Blue Hole's default Unreal rename "
            "(example: wm.my_rename_unreal). "
            "This operator will be executed once for every Asset Container being renamed. "
            "It will receive two StringProperty named 'unreal_source_path' and 'unreal_destination_path' which are the "
            "before/after Unreal path (excluding the .uasset segment)"
            "The override operator is responsible for communicating with Unreal and "
            "triggering the asset rename only. The additional execution code (such as renaming .FBX and source control)"
            " is still handled by Blue Hole."
        ),
        default=""
    )

    # Override Execute Code operator
    ue_enable_exec_code_override: BoolProperty(
        name="Override Execute Code in Unreal",
        description="Use a custom operator instead of Blue Hole's default Unreal way of executing arbitrary code",
        default=False
    )

    ue_op_exec_code_override: StringProperty(
        name="Execute Code in Unreal Override Operator",
        description=(
            "Operator IDName to run instead of Blue Hole's default way to execute Unreal code in-general use cases."
            "(example: wm.my_exec_code_unreal). "
            "This operator will be executed to send code in unreal"
            "It will receive a StringProperty named 'code' containing the code to be sent. "
            "The override operator is responsible for communicating with Unreal and "
            "triggering the code from the arg."
        ),
        default=""
    )

    ue_remote_exec_multicast_group_endpoint_address: StringProperty(
        name="Multicast Group Endpoint [Address]",
        description=('The multicast group endpoint tuple that the UDP multicast socket should join '
                     '(must match the "Multicast Group Endpoint" setting in the Python plugin'),
        default="239.0.0.1"
    )

    ue_remote_exec_multicast_group_endpoint_port: IntProperty(
        name="Multicast Group Endpoint [Port]",
        description=('The multicast group endpoint port that the UDP multicast socket should join '
                     '(must match the "Multicast Group Endpoint" setting in the Python plugin'),
        default=6766,
        min=0,
        max=65535,
    )

    ue_remote_exec_multicast_bind_address: StringProperty(
        name="Multicast Bind [Address]",
        description=('The endpoint tuple for the TCP command connection hosted by this client '
                     '(that the remote client will connect to)'),
        default="0.0.0.0"
    )

    ue_remote_exec_command_endpoint_address: StringProperty(
        name="Command Endpoint [Address]",
        description=('The endpoint tuple for the TCP command connection hosted by this client '
                     '(that the remote client will connect to)'),
        default="127.0.0.1"
    )

    ue_remote_exec_command_endpoint_port: IntProperty(
        name="Command Endpoint [Port]",
        description=('The endpoint port for the TCP command connection hosted by this client '
                     '(that the remote client will connect to)'),
        default=6766,
        min=0,
        max=65535,
    )

    # EXPORTS: ASSET HIERARCHIES (UNITY) -------------------------------------------------------------------------------

    # Unity Assets Path
    unity_assets_path: StringProperty(name='Unity Project\'s Assets Path',
                                      subtype='DIR_PATH',
                                      description='The Unity Project\'s Assets folder. Needs to be '
                                                  'set for send to Unity',
                                      default='DEFAULT_STR')

    unity_assets_path_mac: StringProperty(name='Unity Project\'s Assets Path',
                                          subtype='DIR_PATH',
                                          description='The Unity Project\'s Assets folder. Needs to be '
                                                      'set for send to Unity',
                                          default='DEFAULT_STR')

    unity_assets_path_linux: StringProperty(name='Unity Project\'s Assets Path',
                                            subtype='DIR_PATH',
                                            description='The Unity Project\'s Assets folder. Needs to be '
                                                        'set for send to Unity',
                                            default='DEFAULT_STR')

    # Hierarchy Root to 0,0,0
    unity_bridge_zero_root_transform: BoolProperty(
        name='When enabled, sets the hierarchy root transforms to 0 upon export.',
        default=True)

    # Include animation
    unity_bridge_include_animation: BoolProperty(name='When enabled, includes animation in export.',
                                                 default=False)

    # Forward Axis
    unity_forward_axis: EnumProperty(name="Forward Axis",
                                     description="Defines the forward axis upon FBX Export (Unity).",
                                     items=axis_exp_lst,
                                     default='-Z'
                                     )

    # Up Axis
    unity_up_axis: EnumProperty(name="Up Axis",
                                description="Defines the up axis upon FBX Export (Unity).",
                                items=axis_exp_lst,
                                default='Y'
                                )

    # Apply Mesh Modifiers on Export
    unity_use_mesh_modifiers: BoolProperty(name='Apply Mesh Modifiers upon Export', default=True)


    # EXPORTS: ASSET HIERARCHIES (GODOT) -------------------------------------------------------------------------------

    # Godot Root Path
    godot_project_root_path: StringProperty(name='Godot Project\'s Root Path',
                                            subtype='DIR_PATH',
                                            description='The Godot Project\'s Root Path. Needs to be set for send to Godot',
                                            default='DEFAULT_STR')

    godot_project_root_path_mac: StringProperty(name='Godot Project\'s Root Path',
                                                subtype='DIR_PATH',
                                                description='The Godot Project\'s Root Path. Needs to be set for send to Godot',
                                                default='DEFAULT_STR')

    godot_project_root_path_linux: StringProperty(name='Godot Project\'s Root Path',
                                                  subtype='DIR_PATH',
                                                  description='The Godot Project\'s Root Path. Needs to be set for send to Godot',
                                                  default='DEFAULT_STR')

    # Set Export Format
    godot_export_format: EnumProperty(name="Export Format",
                                      description="Defines the export format used for send/export",
                                      items=[('fbx', 'FBX', ''), ('gltf', 'GLTF', ''), ('glb', 'GLB', '')],
                                      default='gltf')

    # Hierarchy Root to 0,0,0
    godot_bridge_zero_root_transform: BoolProperty(
        name='When enabled, sets the hierarchy root transforms to 0 upon export.',
        default=True)

    # Include animation
    godot_bridge_include_animation: BoolProperty(name='When enabled, includes animation in export.',
                                                 default=False)

    # Forward Axis
    godot_forward_axis: EnumProperty(name="Forward Axis",
                                     description="Defines the forward axis upon GLTF Export (Godot).",
                                     items=axis_exp_lst,
                                     default='-Z'
                                     )

    # Up Axis
    godot_up_axis: EnumProperty(name="Up Axis",
                                description="Defines the up axis upon GLTF Export (Godot).",
                                items=axis_exp_lst,
                                default='Y'
                                )

    # Apply Mesh Modifiers on Export
    godot_use_mesh_modifiers: BoolProperty(name='Apply Mesh Modifiers upon Export', default=True)

    # ------------------------------------------------------------------------------------------------------------------


def label_row(path, prop, row, label=''):
    row.label(text=label)
    row.prop(path, prop, text='')


def _row(column, enabled):
    row = column.row()
    row.enabled = enabled
    return row


def _draw_toggle_with_operator(column, bridge, enabled, toggle, toggle_text, operator):
    row = _row(column, enabled)
    row.prop(bridge, toggle, text=toggle_text)
    if getattr(prefs().bridge, toggle):
        row.prop(bridge, operator, text='Operator IDName')


def _draw_platform_path(column, bridge, enabled, base, text):
    _row(column, enabled).prop(bridge, platform_paths.field_name(base), text=text)


def _draw_source_content(column, bridge, enabled):
    _row(column, enabled).prop(bridge, platform_paths.field_name('sc_path'), text='Source Content')
    _row(column, enabled).prop(bridge, platform_paths.field_name('sc_path', alternate=True),
                               text='Source Content (Alternate)')


def _draw_asset_pipeline_overrides(layout, bridge, enabled):
    column = layout.box().column()
    _row(column, enabled).label(text='EXPORT PIPELINE OVERRIDES')
    _draw_toggle_with_operator(column, bridge, enabled, 'enable_pre_export_override',
                               'Enable Pre-Export Validation', 'op_pre_export_override')
    _draw_toggle_with_operator(column, bridge, enabled, 'enable_post_export_override',
                               'Enable Post-Export Validation', 'op_post_export_override')


def _draw_unreal(layout, bridge, enabled):
    box = layout.box()
    column = box.column()
    _draw_source_content(column, bridge, enabled)

    # Blender export behavior
    row = _row(column, enabled)
    row.prop(bridge, 'ue_bridge_zero_root_transform', text='Zero Root Transform on Export')
    row.prop(bridge, 'ue_bridge_include_animation', text='Include Animation')
    _row(column, enabled).prop(bridge, 'ue_use_mesh_modifiers', text='Use Mesh Modifiers')

    # Unreal import / build settings
    unreal_column = box.box().column()
    _row(unreal_column, enabled).label(text='UNREAL IMPORT / BUILD SETTINGS')
    row = _row(unreal_column, enabled)
    row.prop(bridge, 'ue_automated', text='Automated Import')
    row.prop(bridge, 'ue_import_textures', text='Import Textures')
    row.prop(bridge, 'ue_import_materials', text='Import Materials')
    row = _row(unreal_column, enabled)
    row.prop(bridge, 'ue_compute_weighted_normals', text='Compute Weighted Normals')
    row.prop(bridge, 'ue_recompute_normals', text='Recompute Normals')
    row.prop(bridge, 'ue_recompute_tangents', text='Recompute Tangents')
    _row(unreal_column, enabled).prop(bridge, 'ue_enable_nanite', text='Enable Nanite')
    if prefs().bridge.ue_enable_nanite:
        row = _row(unreal_column, enabled)
        row.prop(bridge, 'ue_nanite_keep_triangle_percent', text='Keep Triangle Percent')
        row.prop(bridge, 'ue_nanite_trim_relative_error', text='Trim Relative Error')
        _row(unreal_column, enabled).prop(bridge, 'ue_nanite_fallback_target', text='Fallback Target')

    # Export pipeline overrides
    column = box.box().column()
    _row(column, enabled).label(text='EXPORT PIPELINE OVERRIDES')
    _draw_toggle_with_operator(column, bridge, enabled, 'ue_enable_send_override',
                               'Override Send to Unreal', 'ue_op_send_override')

    # General Unreal overrides
    column = box.box().column()
    _row(column, enabled).label(text='GENERAL UNREAL OVERRIDES')
    _draw_toggle_with_operator(column, bridge, enabled, 'ue_enable_rename_override',
                               'Override Rename in Unreal', 'ue_op_rename_override')
    _draw_toggle_with_operator(column, bridge, enabled, 'ue_enable_exec_code_override',
                               'Override Code Execution in Unreal', 'ue_op_exec_code_override')

    # Remote execution settings (only used when no code execution override is set)
    column = box.box().column()
    _row(column, enabled).label(text='UNREAL PYTHON REMOTE EXECUTION SETTINGS')
    if not prefs().bridge.ue_enable_exec_code_override:
        row = _row(column, enabled)
        row.prop(bridge, 'ue_remote_exec_multicast_group_endpoint_address')
        row.prop(bridge, 'ue_remote_exec_multicast_group_endpoint_port')
        _row(column, enabled).prop(bridge, 'ue_remote_exec_multicast_bind_address')
        row = _row(column, enabled)
        row.prop(bridge, 'ue_remote_exec_command_endpoint_address')
        row.prop(bridge, 'ue_remote_exec_command_endpoint_port')
    else:
        _row(column, enabled).label(text='Unavailable when an override for unreal code execution is set.', icon='ERROR')


def _draw_unity(layout, bridge, enabled):
    column = layout.box().column()
    _draw_source_content(column, bridge, enabled)
    _draw_platform_path(column, bridge, enabled, 'unity_assets_path', 'Unity Assets')

    row = _row(column, enabled)
    row.prop(bridge, 'unity_bridge_zero_root_transform', text='Zero Root Transform on Export')
    row.prop(bridge, 'unity_bridge_include_animation', text='Include Animation')
    row = _row(column, enabled)
    row.prop(bridge, 'unity_forward_axis', text='Forward Axis')
    row.prop(bridge, 'unity_up_axis', text='Up Axis')
    _row(column, enabled).prop(bridge, 'unity_use_mesh_modifiers', text='Use Mesh Modifiers')


def _draw_godot(layout, bridge, enabled):
    column = layout.box().column()
    _draw_source_content(column, bridge, enabled)
    _draw_platform_path(column, bridge, enabled, 'godot_project_root_path', 'Godot Project Root')
    _row(column, enabled).prop(bridge, 'godot_use_mesh_modifiers', text='Use Mesh Modifiers')
    _row(column, enabled).prop(bridge, 'godot_export_format', text='Godot Export Format')

    export_format = prefs().bridge.godot_export_format
    if export_format in {'fbx', 'gltf', 'glb'}:
        row = _row(column, enabled)
        row.prop(bridge, 'godot_bridge_zero_root_transform', text='Zero Root Transform on Export')
        row.prop(bridge, 'godot_bridge_include_animation', text='Include Animation')
    if export_format == 'fbx':
        row = _row(column, enabled)
        row.prop(bridge, 'godot_forward_axis', text='Forward Axis')
        row.prop(bridge, 'godot_up_axis', text='Up Axis')


ENGINE_DRAWERS = {'unreal': _draw_unreal, 'unity': _draw_unity, 'godot': _draw_godot}


def _draw_loose_mesh(layout, bridge, enabled):
    column = layout.box().column()
    _row(column, enabled).label(text='Exports each selected mesh as its own file. No prefixes or container structure required.')
    _row(column, enabled).prop(bridge, 'exp_select_zero_root_transform', text='Zero Root Transform on Export')


def draw(preference, context, layout):
    bridge = preference.bridge
    enabled = prefs().general.active_environment != 'default'

    # Container group tabs. This panel keeps settings shared by every Asset Container type
    # (Hierarchy/Mesh/Collection); Loose Mesh is the batch export of individual meshes.
    _row(layout, enabled).prop(bridge, 'active_container_group_tab', expand=True)

    match bridge.active_container_group_tab:
        case 'ASSET':
            _draw_asset_pipeline_overrides(layout, bridge, enabled)
            _row(layout, enabled).prop(bridge, 'active_game_engine', text='Selected Game Engine')
            drawer = ENGINE_DRAWERS.get(prefs().bridge.active_game_engine)
            if drawer is not None:
                drawer(layout, bridge, enabled)
        case 'LOOSE':
            _draw_loose_mesh(layout, bridge, enabled)


# ----------------------------------------------------------------------------------------------------------------------
# REGISTER / UNREGISTER

def register():
    bpy.utils.register_class(BridgePG)


def unregister():
    bpy.utils.unregister_class(BridgePG)
