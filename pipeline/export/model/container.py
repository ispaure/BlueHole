"""
March 2026 refactor: Model Container.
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

from typing import Optional
from abc import ABC, abstractmethod
from pathlib import Path

import bpy

from ..export_settings import Engine, ExportSettings
from ...scene import object_utils, scene_utils
from ....Lib.commonUtils.filesystem import files as fileUtils
from ....Lib.commonUtils.runtime.diagnostics import log, Severity
from ...environment.source_content_path import get_valid_source_content_path

# ----------------------------------------------------------------------------------------------------------------------
# CODE


class Container(ABC):
    """
    Generic Container class.
    """

    CONTAINER_NAME = 'Model'

    def __init__(self, root, export_settings: ExportSettings):
        self.root = root
        self.export_settings: ExportSettings = export_settings
        self.name: str = self.__get_name()
        self.path: Path = self.__get_path()

    def __get_path(self) -> Path:
        exp_dir = self.export_settings.exp_dir
        exp_name_incl_ext = f'{self.name}.{self.export_settings.exp_format.lower()}'
        return Path(exp_dir, exp_name_incl_ext)

    def get_path_uasset(self) -> Optional[Path]:

        if self.export_settings.engine != Engine.UNREAL:
            return None

        source_content_path: Optional[Path] = get_valid_source_content_path()

        if source_content_path is None:
            return None

        content_path = source_content_path.parent / 'Content'

        if not content_path.is_dir():
            return None

        relative_path = self.path.relative_to(source_content_path)

        return (content_path / relative_path).with_suffix('.uasset')


    def __get_name(self) -> str:
        name = object_utils.get_obj_name(self.root)

        # Check that the name does not contain clearly invalid characters.
        for char in name:
            if char in ['\\', '/', ':']:
                self.__critical_root_illegal_char(name)

        return name

    def _get_log_name(self) -> str:
        return f'{self.CONTAINER_NAME}: {self.name}'

    def export_proc(self):
        """
        Run the export procedure for this container.
        """
        made_visible: list[object] = []
        root_translation = None
        success = False
        try:
            scene_utils.set_object_mode()
            scene_utils.deselect_all()

            # Rename elements before export (can be customized per instance).
            self._rename_before_export()

            # Get list of objects to export (can be customized per instance).
            obj_lst = self._get_obj_lst()

            # Validate before any visibility/transform/export mutation.
            object_utils.validate_obj_lst_in_view_layer(obj_lst)

            # Make invisible objects visible.
            made_visible = []
            for obj in obj_lst:
                if not obj.visible_get():
                    obj.hide_set(False)
                    made_visible.append(obj)

            # If zero root transform is enabled, store root position and move to origin.
            if self.export_settings.zero_root_transform:
                root_translation = object_utils.get_obj_world_translation(self.root)
                object_utils.set_zero_obj_world_translation(self.root)

            # If exporting to Unity, apply a custom rotation to the root.
            if self.export_settings.engine == Engine.UNITY:
                self.__permanently_apply_unity_rotation_to_root()

            object_utils.select_obj_lst(obj_lst)

            view_layer = bpy.context.view_layer
            view_layer.objects.active = self.root

            success = self.__export()

        except RuntimeError:
            msg = (
                f'{self.CONTAINER_NAME} export cancelled.\n\n'
                f'Container: {self.name}\n\n'
                f'The export was aborted because one or more objects could not be selected.\n'
                f'See previous error message for detailed diagnostics.'
            )

            log(Severity.ERROR, self._get_log_name(), msg, popup=True)

        finally:
            # Restore visibility.
            for obj in made_visible:
                obj.hide_set(True)

            # Restore previous root position.
            if root_translation is not None:
                object_utils.set_obj_world_translation(self.root, root_translation)

            scene_utils.deselect_all()

        return success

    @abstractmethod
    def _rename_before_export(self) -> None:
        """
        Must be implemented by subclasses to define renames before export.
        """
        pass

    @abstractmethod
    def _get_obj_lst(self):
        """
        Must be implemented by subclasses to get the export selection.
        """
        pass

    def __permanently_apply_unity_rotation_to_root(self):
        """
        If exporting to Unity, permanently affect the root rotation.

        This seems to solve orientation correctly in a lasting way.
        """
        object_utils.deselect_all()  # Unsure if needed, but keeping for now
        object_utils.select_obj_lst([self.root])
        bpy.ops.object.transform_apply(rotation=True)
        bpy.ops.transform.rotate(value=-1.57079632679, orient_axis='X', constraint_axis=(True, False, False))
        bpy.ops.object.transform_apply(rotation=True)
        bpy.ops.transform.rotate(value=1.57079632679, orient_axis='X', constraint_axis=(True, False, False))
        object_utils.deselect_all()

    def __export(self):
        """
        Export the container and ensure the target directory and file state are valid first.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)

        # Force file to be writable, even if checkout was unsuccessful.
        file_cls = fileUtils.File(self.path)
        file_cls.make_writable()

        if self.export_settings.exp_format == 'FBX':
            msg = f'Exporting ".{self.export_settings.exp_format}" file to "{self.path}"...'
            log(Severity.INFO, 'Blue Hole Export', msg)
            bpy.ops.export_scene.fbx(
                filepath=str(self.path),
                use_selection=True,
                axis_forward=self.export_settings.axis_fwd,
                axis_up=self.export_settings.axis_up,
                mesh_smooth_type=self.export_settings.mesh_smooth_type,
                use_mesh_modifiers=self.export_settings.use_mesh_modifiers,
                apply_scale_options=self.export_settings.apply_scale_options,
                bake_anim=self.export_settings.bake_anim,
            )
        elif self.export_settings.exp_format in ['GLTF', 'GLB']:
            msg = f'Exporting ".{self.export_settings.exp_format}" file to "{self.path}"...'
            log(Severity.INFO, 'Blue Hole Export', msg)
            result = bpy.ops.export_scene.gltf(
                filepath=str(self.path),
                use_selection=True,
                export_animations=self.export_settings.bake_anim,
                export_apply=self.export_settings.use_mesh_modifiers,  # Applies mesh modifiers. Written as this arg for export_scene.gltf
                export_format='GLTF_SEPARATE' if self.export_settings.exp_format == 'GLTF' else 'GLB'  # Embed all in one file
            )
            return 'FINISHED' in result
        else:
            msg = f'Export Format of "{self.export_settings.exp_format}" is not implemented in Blue Hole!'
            log(Severity.CRITICAL, 'Container Export', msg)

        return True

    # ------------------------------------------------------------------------------------------------------------------
    # CRITICAL ERROR MESSAGES

    def __critical_root_illegal_char(self, name):
        msg = (
            f'{self.CONTAINER_NAME} Container validation failed.\n\n'
            f'What went wrong:\n'
            f'The Asset Hierarchy root "{name}" contains illegal characters. '
            f'The following characters are not allowed in Asset Hierarchy names: "\\", "/", ":"\n\n'
            f'These characters are restricted because they can cause issues with file paths, '
            f'export operations, and downstream tools such as game engines or source control systems.\n\n'
            f'What to do:\n'
            f'Rename the Asset Hierarchy root "{name}" to remove any illegal characters. '
            f'Use only letters, numbers, underscores, and other safe characters.\n\n'
            f'Export aborted.'
        )

        log(Severity.CRITICAL, f'{self.CONTAINER_NAME}: {name}', msg, popup=True)


class ContainerDummy(Container):
    """ Simple container that doesn't throw on initialization. Not meant for export, just simple queries """
    def __init__(self, root, export_settings):
        super().__init__(root, export_settings)

    def _get_obj_lst(self):
        return None  # Don't need anything specific

    def _rename_before_export(self):
        return None  # Don't need anything specific
