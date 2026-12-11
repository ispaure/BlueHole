"""
March 2026 refactor of exportUtils2 for loose mesh exports.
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

# Blender

# Blue Hole
from ..export_settings import Engine, ExportSettings
from ....Lib.commonUtils.runtime.diagnostics import log, Severity
from ...scene import object_utils
from ... import project_utils
from ....core.prefs import prefs
from .container import LooseMeshContainer
from ..model.container_group import ContainerGroup
from pathlib import Path

# ----------------------------------------------------------------------------------------------------------------------
# CODE

ah_tool_name = 'Asset Individual Exporter (V3)'


class LooseMeshContainerGroup(ContainerGroup):

    CONTAINERS_NAME = 'Meshes'

    def __init__(self, export_settings: ExportSettings):
        super().__init__(export_settings)

    def set_containers_from_selection(self, silent_if_empty: bool):
        selection_obj_lst = object_utils.get_selection()

        # Wipe existing list of meshes
        self.container_lst = []

        # For each selected mesh, create a LooseMeshContainer
        for obj in selection_obj_lst:
            mesh_container_cls = LooseMeshContainer(obj, self.export_settings)
            self.container_lst.append(mesh_container_cls)

        # If no selection, throw error
        if not silent_if_empty and len(self.container_lst) == 0:
            self.__critical_set_containers_selection_missing()
            return False

        return True

    def set_containers_from_scene(self, silent_if_empty: bool):
        msg = f'Set Containers from Scene unsupported for {self.CONTAINERS_NAME}.'
        log(Severity.CRITICAL, self.CONTAINERS_NAME, msg)

    # ------------------------------------------------------------------------------------------------------------------
    # CRITICAL ERROR MESSAGES

    def __critical_set_containers_selection_missing(self):
        msg = f'The {ah_tool_name} could not export meshes because the selection was empty. Aborting export!'
        log(Severity.CRITICAL, ah_tool_name, msg, popup=True)


def batch_export_loose_mesh(path_append):
    """
    Export selected mesh files to the desired location relative to the open project.

    :param path_append: Directory to export to. Must be an entry from the
        "DirectoryStructure" section of env_variables.ini.
    """
    # Get path of desired subproject directory to export to
    exp_dir = str(project_utils.get_project_sub_dir(path_append))

    # Create ExportSettings class
    exp_set_cls = ExportSettings(
        # NAME
        name='Loose Mesh',

        # EXPORT OPTIONS
        exp_format='FBX',
        exp_dir=Path(exp_dir),
        zero_root_transform=prefs().bridge.exp_select_zero_root_transform,

        # INCLUDED ELEMENTS
        include_render=False,
        include_collision=False,
        include_socket=False,

        # FBX SPECIFIC OPTIONS
        axis_up='Z',
        axis_fwd='-Y',
        mesh_smooth_type='FACE',
        bake_anim=False,
        apply_scale_options='FBX_SCALE_NONE',
        rename_collisions_for_ue=False,
        use_mesh_modifiers=True,

        # ENGINE
        engine=Engine.UNDEFINED,
    )

    export_meshes = LooseMeshContainerGroup(exp_set_cls)
    export_meshes.set_containers_from_selection(silent_if_empty=False)
    export_meshes.export_proc(send=False)
