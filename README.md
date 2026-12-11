# Blue Hole

Blue Hole adds project settings, asset export tools, keymaps and menus to Blender.
It requires **Blender 5.2.2 or newer** and supports Windows, macOS and Linux;
external tools and individual integrations may have narrower platform support.

Development targets `blender-5.2.2/alpha`. The `blender-4.5.1/*` branches retain
the legacy version for existing installations.

## Install and start

Follow the [installation guide](https://blue-hole.weebly.com/installation.html),
then enable Blue Hole in Blender's add-on preferences. With the built-in
Blender keymap preset selected, open **Addon Settings → Keymaps** and click
**Enable Blue Hole Keymaps & Pie Menus** to use the shortcut catalog.
The switch applies directly without importing saved preferences. [Keymap guide](keymaps/keymaps_user_guide.md)

## Update from Blender

The top of the **Blue Hole** header menu and **Addon Settings → Help & Updates**
show update status and provide **Check for Updates** and **Update Blue Hole**.
Choose **Main** (default), **Beta**, or **Alpha** in Help & Updates. Like Logistics,
Blue Hole selects the newest branch whose Blender minimum does not exceed the
running Blender version. Checks respect Blender's **Allow Online Access** setting.
Updates install only when you press the update button. You can cancel a check or
download before Blue Hole starts reloading.

Installed copies download and validate a commit-pinned package, unload Blue Hole,
replace its files, and reload it without restarting Blender. Custom `envFiles`
environments are preserved; `envFiles/default` comes from the new package.
Blender preferences and the open scene are retained. Failed activation restores
the previous installation. A Logistics-managed preset also receives the new
installed revision and channel so subsequent launches keep that selection.
Git checkouts and checkout links remain managed through Git or Logistics.
Apply any pending Blue Hole source, channel or disable change in Logistics before
updating that preset in Blender.

If Blender exits during the folder swap, close all Blender instances and wait
for any Logistics operation on the preset to finish. Look beside the `BlueHole`
add-on folder for `.bluehole-update-*`. Its `previous` folder holds the previous
installation. If `BlueHole` is missing, move `previous` back to `BlueHole`. If a
replacement is present in a Logistics preset, compare its `.bluehole-update.json`
commit with `installed_bluehole.commit` in the preset's `.logistics-addons.json`.
When they differ, move the replacement aside and move `previous` back to `BlueHole`.
For a standalone install interrupted during reload, you can restore `previous`
the same way. After recovery, remove the stale update lock if no operation owns
it. The lock is `.BlueHole.lock` beside a standalone add-on or `.<preset name>.lock`
beside a Logistics preset. Reopen Blender and check the installed version before
discarding the recovery folder.

## What you can do

| Tool | Use |
| --- | --- |
| Environments | Switch project paths, export rules, containers and source-control settings. Each environment has `envFiles/<name>/env_variables.ini`. |
| Asset containers | Organize exportable assets as hierarchies, meshes or collections. |
| Batch export | Export configured assets with project directory and transform settings. |
| Engine bridges | Send configured assets to Unreal, Unity or Godot. Set the matching project paths first. |
| Perforce | Query status, add, checkout and sync files using separately installed command-line tools. |
| Keymaps and pie menus | Enable shortcuts for navigation, selection, transforms and commonly used tools. |
| Header menu | Access exports, containers, project directories and help from Blender. |
| Pipeline utilities | Sort, rename and prepare scene objects for your pipeline. |

Perforce is the implemented source-control wrapper. Git and Plastic SCM choices
in the interface do not provide the same complete file-operation workflow.

For a new project, copy an existing environment, select it in preferences and
set its paths before exporting. Environment settings belong to the project;
keymaps and menu preferences belong to your Blender installation.

## Guides and development

The add-on is layered; each package imports only from the ones below it
(`tests/structure/test_import_boundaries.py` enforces this):

| Package | Contents |
| --- | --- |
| `core/` | Preferences access, events and update guards, registration and UI helpers |
| `pipeline/` | Environments, scene utilities and export containers |
| `integrations/` | Perforce, source-control handlers and the Unreal bridge |
| `keymaps/`, `updates/` | Keymap runtime and editor; the self-updater |
| `preferences/`, `operators/`, `ui/` | Blender preferences, operators, menus and pies |
| `Lib/` | Vendored `commonUtils` and Unreal remote execution |

- [Environments](pipeline/environment/README.md): storage, switching and setting mappings.
- [Preferences](preferences/README.md), [keymaps](keymaps/README.md) and [Deluxe mode](keymaps/deluxe_mode.md).
- [UI](ui/README.md) and [actions](ui/actions/README.md): extending menus and commands.
- [Perforce wrapper](integrations/README.md): command results and file status.
- [commonUtils](Lib/commonUtils/README.md): the vendored shared utilities.

Run `python -m unittest discover -s tests -v` for adapter checks outside Blender.
GitHub runs them on Windows, macOS and Linux. They check shared command contracts
and Deluxe activation and recovery with disposable fixtures.

Portable contracts can also run inside Blender's embedded Python with the
[isolated smoke-test launcher](tests/README.md#embedded-shared-library-smoke-test).

The shared copy checker compares `Lib/commonUtils` against the commit recorded in
`Lib/commonUtils.revision`, applying Git line-ending rules. It rejects missing or
obsolete files, changed content and linked files or directories. Unfinished edits
in the source checkout do not change the recorded shared revision.

[Website](https://blue-hole.weebly.com) ·
[Feedback](https://blue-hole.weebly.com/contact.html)

## License

MIT. Copyright © 2026 Marc-André Voyer.
`Lib/unreal_remote_execution/remote_execution.py` is Epic Games' Unreal remote-execution
client from the Send to Unreal add-on (MIT License, © Epic Games, Inc.), with Blue Hole
changes listed in [its README](Lib/unreal_remote_execution/README.md).

## Alpha build tooling

The current Blender 5.2.2 alpha line has project-owned checks and installable ZIP
preparation for the external Build Deployment Manager. See the
[alpha packaging and release review guide](docs/alpha-release.md).
