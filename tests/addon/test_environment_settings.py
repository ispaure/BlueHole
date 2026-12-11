"""Environment settings: per-platform path selection, the mapping to preference
properties, and the env_variables.ini round-trip, without Blender."""

from support.stages import TestStage

TEST_STAGE = TestStage.SMOKE

import importlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
NAME = '_bluehole_environment_tests'
GROUP_CLASSES = {'bridge': 'BridgePG', 'container': 'ContainerPG',
                 'directory': 'DirectoryPG', 'sourcecontrol': 'SourceControlPG'}


class EnvironmentSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        package = types.ModuleType(NAME)
        package.__path__ = [str(ROOT)]

        def stub(suffix, path=None, **attributes):
            module = types.ModuleType(NAME + '.' + suffix)
            if path is not None:
                module.__path__ = [str(path)]
            vars(module).update(attributes)
            return module

        cls.settings = types.SimpleNamespace()
        cls.default_ini = None
        stubs = [
            stub('core', ROOT / 'core'),
            stub('core.blend_file',
                 string_to_bool=lambda value: {'true': True, 'false': False}.get(value),
                 bool_to_string=lambda value: 'true' if value else 'false'),
            stub('core.prefs', prefs=lambda: types.SimpleNamespace(prefs=cls.settings)),
            stub('pipeline', ROOT / 'pipeline'),
            stub('pipeline.environment', ROOT / 'pipeline/environment'),
            stub('pipeline.environment.env_manager', get_default_env_var_path=lambda: cls.default_ini),
        ]
        cls.modules = patch.dict(sys.modules, {NAME: package, **{module.__name__: module for module in stubs}})
        cls.modules.start()
        cls.addClassCleanup(cls.modules.stop)
        cls.addClassCleanup(lambda: [sys.modules.pop(key, None) for key in tuple(sys.modules)
                                     if key == NAME or key.startswith(NAME + '.')])
        cls.platform_paths = importlib.import_module(NAME + '.pipeline.environment.platform_paths')
        cls.model = importlib.import_module(NAME + '.pipeline.environment.model')
        cls.mapping = importlib.import_module(NAME + '.pipeline.environment.mapping')
        cls.OS = importlib.import_module(NAME + '.Lib.commonUtils.runtime.platform').OS

    # ------------------------------------------------------------------------------------------------------------------
    # Per-platform paths

    def test_platform_field_names_keep_persisted_suffixes(self):
        field, OS = self.platform_paths.field_name, self.OS
        self.assertEqual(field('sc_path', OS.WIN), 'sc_path')
        self.assertEqual(field('sc_path', OS.MAC), 'sc_path_mac')
        self.assertEqual(field('sc_path', OS.LINUX, alternate=True), 'sc_path_linux_alternate')
        self.assertEqual(field('sc_path', OS.WIN, alternate=True), 'sc_path_alternate')
        with self.assertRaises(RuntimeError):
            field('sc_path', OS.ANDROID)

    def test_platform_values_read_the_matching_preference(self):
        group = types.SimpleNamespace(sc_path='W', sc_path_alternate='WA', sc_path_mac='M',
                                      sc_path_mac_alternate='MA', sc_path_linux='L', sc_path_linux_alternate='LA')
        self.assertEqual(self.platform_paths.candidates(group, 'sc_path', self.OS.MAC), ['M', 'MA'])
        self.assertEqual(self.platform_paths.value(group, 'sc_path', self.OS.LINUX), 'L')
        self.assertEqual(self.platform_paths.any_platform_values(group, 'sc_path'), ['W', 'M', 'L'])
        self.assertEqual(self.platform_paths.any_platform_values(group, 'sc_path', alternate=True),
                         ['W', 'M', 'L', 'WA', 'MA', 'LA'])

    def test_every_platform_path_base_has_a_mapped_field_per_platform(self):
        mapped = {setting.pref_path for setting in self._all_settings()}
        for base, alternate in (('bridge.sc_path', True), ('bridge.unity_assets_path', False),
                                ('bridge.godot_project_root_path', False)):
            group, name = base.split('.')
            for platform in self.platform_paths.SUFFIXES:
                self.assertIn(f'{group}.{self.platform_paths.field_name(name, platform)}', mapped)
                if alternate:
                    self.assertIn(f'{group}.{self.platform_paths.field_name(name, platform, alternate=True)}', mapped)

    # ------------------------------------------------------------------------------------------------------------------
    # Mapping

    def _all_settings(self):
        m = self.mapping
        return m.directory_setting_lst + m.bridge_setting_lst + m.container_setting_lst + m.source_control_setting_lst

    def test_every_mapped_setting_names_a_declared_preference(self):
        properties = json.loads((ROOT / 'tests/structure/fixtures/frozen_identifiers.json').read_text())['class_properties']
        for setting in self._all_settings():
            group, name = setting.pref_path.split('.')
            self.assertIn(name, properties[GROUP_CLASSES[group]], setting.pref_path)
            self.assertIn(setting.var_type, (str, int, float, bool), setting.pref_path)

    def test_ini_keys_are_unique(self):
        keys = [(setting.ini_section, setting.ini_value) for setting in self._all_settings()]
        self.assertEqual(len(keys), len(set(keys)))

    def test_default_environment_defines_every_mapped_key(self):
        default = ROOT / 'envFiles/default/env_variables.ini'
        missing = [f'[{s.ini_section}] {s.ini_value}' for s in self._all_settings()
                   if self.model.configUtils.config_section_map(default, s.ini_section, s.ini_value) is None]
        self.assertEqual(missing, [])

    # ------------------------------------------------------------------------------------------------------------------
    # env_variables.ini round-trip

    def _environment(self, directory, default_text, current_text):
        type(self).default_ini = Path(directory, 'default.ini')
        self.default_ini.write_text(default_text, encoding='utf-8')
        current = Path(directory, 'current.ini')
        current.write_text(current_text, encoding='utf-8')
        return current

    def test_pref_reads_active_value_then_default_and_converts_type(self):
        Setting = self.model.Setting
        with TemporaryDirectory() as directory:
            current = self._environment(directory, '[S]\nflag = false\ncount = 3\nratio = 0.5\nname = base\n',
                                        '[S]\nflag = true\n')
            type(self).settings = types.SimpleNamespace(group=types.SimpleNamespace())
            for pref, key, kind in (('group.flag', 'flag', bool), ('group.count', 'count', int),
                                    ('group.ratio', 'ratio', float), ('group.name', 'name', str)):
                Setting(pref, 'S', key, kind).set_pref_from_ini(current)
            self.assertEqual(vars(self.settings.group), dict(flag=True, count=3, ratio=0.5, name='base'))

    def test_ini_only_stores_values_that_differ_from_default(self):
        Setting = self.model.Setting
        config = self.model.configUtils
        with TemporaryDirectory() as directory:
            current = self._environment(directory, '[S]\nflag = false\nname = base\npath = /a\n',
                                        '[S]\npath = /old\n')
            group = types.SimpleNamespace(flag=False, name='custom', path='/new')
            pref_obj = types.SimpleNamespace(group=group)
            for key, kind in (('flag', bool), ('name', str), ('path', str)):
                Setting(f'group.{key}', 'S', key, kind).set_ini_from_pref(pref_obj, current)
            self.assertIsNone(config.config_section_map(current, 'S', 'flag'), 'same as default: not stored')
            self.assertEqual(config.config_section_map(current, 'S', 'name'), 'custom')
            self.assertEqual(config.config_section_map(current, 'S', 'path'), '/new')

            # Writing back and reading again gives the same preference values.
            type(self).settings = types.SimpleNamespace(group=types.SimpleNamespace())
            for key, kind in (('flag', bool), ('name', str), ('path', str)):
                Setting(f'group.{key}', 'S', key, kind).set_pref_from_ini(current)
            self.assertEqual(vars(self.settings.group), vars(group))


if __name__ == '__main__':
    unittest.main()
