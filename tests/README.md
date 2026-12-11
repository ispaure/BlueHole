# Blue Hole validation

## Layout

Tests are grouped by what they protect. Each group keeps its fixtures in its own
`fixtures/` folder.

| Folder | Covers |
| --- | --- |
| `structure/` | Frozen identifiers, package import boundaries and import resolution |
| `addon/` | Environment settings, preflight, Perforce, pie actions, core hooks (registration, update guards, export callbacks, senders), the Unreal bridge, and cross-file references (idnames, help links, package allowlist) |
| `deluxe/` | Deluxe keymaps: catalog, profiles, editor, runtime, baseline, categories |
| `updater/` | Add-on updates and reload transactions |
| `release/` | Release adapter, retention, manager profiles and manager suite routing |
| `shared/` | Vendored commonUtils contracts and copy pin |
| `blender/` | Drivers that need a real Blender binary (`blender_*.py`) |
| `support/` | Helpers only: stage labels, add-on module loader, keymap fakes, identifier inventory |

Run tests through discovery from the repository root, so that `support` can be
imported: `python -m unittest discover -s tests`. To run one group, add `-p` with
a filename pattern, or name modules such as `addon.test_core_hooks`.

## Test levels

Every test source declares one stage from the shared commonUtils contract, the
same one Logistics uses: `TEST_STAGE = TestStage.SMOKE`, `REGRESSION` or
`EXTENDED`. To override the stage for one class or method, use
`@stage(TestStage.X)` from `support.stages`. Blender drivers declare it in a
comment, `# TEST_STAGE = TestStage.EXTENDED`, because they never run under
unittest discovery.

- **SMOKE**: quick, broad checks that the checkout is coherent: structure guards,
  environment settings, keymap layers, pie actions and the pinned shared copy.
- **REGRESSION**: every other portable test.
- **EXTENDED**: real-Blender drivers, run by `Scripts/validation.py native`.

`python -m Scripts.test_structure --check` validates every declaration without
importing a test; `--inventory` prints each file's stage and cases. The roots it
covers are declared in `test-structure.json`. A new test file without a stage fails
this check.

`python -m Scripts.validation portable --output … --junit …` accepts
`--profile smoke|daily|full` (cumulative) and `--mode fast|diagnostic`. The smoke
stage always runs first. In fast mode a smoke failure stops the run, and the
cases left unrun are counted in the report. `--fail-fast` stops at the first
failure. Release acceptance only accepts evidence from a complete full-profile
run.

## Build manager route

Blue Hole uses the Build Manager's shared test route, the same one NOLF, NOLF 2,
Catcade and Yasashii Karaoke use. `build-project.json` declares `test_route`;
`build-tests.json` declares the `portable.contracts` suite, its smoke arguments and
the structure checker. Blue Hole's adapter builds no test phases of its own.

- **Test** (the "Portable contracts" preset) is served by the Manager itself. It
  copies the checkout and runs `test-structure`, then `portable.contracts.smoke`, then
  `portable.contracts`, each with its own JUnit report.
- **Check, Package, Prepare GitHub release and Reviewed GitHub draft** get those same
  three steps in front of their first step. The adapter then runs `shared-copy`,
  followed by `blender-integration` (Check) or by the package, inspection, native
  and acceptance steps (Package and releases).

The route names the live checkout in `BLUEHOLE_CHECKOUT`. Source identity, the
package allowlist and the bridge test read git from there, and the portable run
refuses to start unless the copy it tests is byte-identical to that checkout, so
`test_route.source` must list every tracked top-level entry. Package and release
acceptance read the portable report from the plan's run folder
(`test-route-*/reports/portable.contracts.json`).

The pinned shared-copy check needs your `BLUEHOLE_SHARED_SOURCE` setting, which only
the adapter can read, so it is its own `shared-copy` step and evidence rather than
a portable test. Focused filename patterns are no longer offered through the
Manager: run one file with `python -m unittest discover -s tests -p <file>`.

## Historical keymap migration evidence

The category 03 migration harness, its tests and its native evidence fixtures were
retired; they remain at the git tag `archive/keymap-category03-harness` with the
[historical receipt](../docs/history/deluxe-keymaps-category03.md). Category 04/05
tests retain their reference reconciliation checks. The production catalog's full
ordered binding digest and category/subsection isolation are checked by
`test_deluxe_profiles.py` against the JSON runtime.

## Structure guards

`test_frozen_identifiers.py` compares every operator/menu `bl_idname`, registered
property name and environment `.ini` mapping with `fixtures/frozen_identifiers.json`.
Saved keymaps, profiles and files depend on them, so module moves must not change
them. Regenerate with `python tests/support/identifier_inventory.py --write` only for an
intentional change that ships with a migration. `test_import_boundaries.py` keeps
cross-package imports within the allowed layering (core ← pipeline ← integrations;
keymaps and updates depend only on core; preferences, operators and ui sit on top).
`test_import_resolution.py` checks that every relative import, including lazy ones
inside functions that neither registration nor smoke tests execute, names a module
and binding that exist. `test_environment_settings.py` covers per-platform path
selection, the preference ↔ `env_variables.ini` mapping and the ini round-trip.

## Reproducible keymap audit

`python Scripts/keymap_inventory.py --output tmp/test-results/keymap-refactor/inventory.json`
records source-file hashes, semantic catalog identity, provider counts, duplicate
candidates, and every shared-event chain without importing Blender.

`python tests/blender/blender_keymap_preset.py --blender /path/to/Blender --preset
/path/to/Logistics/preset --output tmp/test-results/keymap-refactor/preset` copies a
plugin preset, redirects its preferences, and runs under macOS write/network
confinement. The receipt records Blender/provider versions, source preservation,
native parity checks, and toggle timings through Preferences redraw. Use
`--assignment ID --suppression ID --samples 20` for repeatable latency cases.
`--reference-ref blender-4.5.1/alpha` additionally captures the historical payload.
It never runs the source preset. Third-party source stays in temporary copies.

`python Scripts/keymap_compare.py before.json after.json --role user --output
tmp/test-results/keymap-refactor/delta.json` compares exported snapshots without
discarding duplicate bindings, unreadable values, or registration-order changes.
Structural snapshot equality is not proof of keyboard dispatch; dispatch tests
must record their actual event/context and observed outcome separately.

## Deluxe runtime keymaps

`python3 -m unittest discover -s tests -p 'test_keymap_runtime.py' -q` checks
exact ownership, replacement gates, rollback, bounded reconciliation and lifecycle.
The GUI driver `tests/blender/blender_keymap_runtime.py` exercises the integrated runtime
with a real installed provider and disposable resources. See the
[runtime contract and native command](../docs/deluxe-keymaps-runtime.md).

Run `python -m unittest discover -s tests -v` for the existing adapter contracts.
They use isolated fixtures and the actual vendored library without Blender startup.
They do not connect to Perforce or validate add-on registration.

## Deluxe keymap baseline

`python3 -m unittest discover -s tests -p 'test_keymap_baseline.py' -v` checks
the read-only Blender exporter, deterministic row/duplicate identities, conservative
comparisons, collisions, and ownership ledger. Sanitized native fixtures are in
`tests/deluxe/fixtures/deluxe_keymaps/`; private captures and disposable resources belong
only under ignored `test-results/deluxe-keymaps-baseline/`.

See [the baseline receipt](../docs/deluxe-keymaps-baseline.md) for snapshot/comparison
commands, GUI isolation, source preservation, actual input outcomes, and unresolved
rows. Development source on `blender-5.2.2/alpha` was tested with the explicitly
approved Blender 4.5.1 reference app. Only disposable compatibility-test copies
lowered the declared minimum; this does not establish Blender 5.2.2 compatibility.

## Embedded shared-library smoke test

With an installed Blender executable, run from the repository root:

```sh
python tests/blender/blender_shared_smoke.py --blender "/path/to/Blender"
```

The launcher selects background factory startup, disables blend-file autoexecution
and supplies temporary user resource/configuration folders before Blender starts.
The script reuses selected existing portable shared regression modules for streams,
range buffers, batch outcomes, publication, recovery envelopes, provider boundaries,
renaming, content inventories, INI/text preservation, merge models, format
registration, SSE and JSON/XML. Selected unencrypted ZIP extraction cases need no
optional cryptography dependency. Blue Hole retains only namespace/lifecycle and
embedded-command checks; shared assertions stay in their library test owners.
Both standalone and vendored namespaces load the actual committed vendor copy and
keep separate registries. The consumer pie-action tests also run in this suite. Legacy diagnostic dialogs are disabled during the suite.
It neither registers Blue Hole nor opens or saves user projects/preferences.
Failures produce a nonzero process status; no additional packages are installed.

The printed JSON records Blender, embedded Python, the shared revision and test/skip
counts. Skipped platform cases do not establish coverage.
Passing on an older Blender establishes only those portable contracts in that
runtime. It does not establish compatibility of the target branch's registration,
operators, UI or exports. Use the declared target Blender for those separate checks.

## Pie action dependency contract

Pie action descriptors use the existing string menu-ID form of pie_menu_action.
Menus depend on the actions they draw; declaration metadata does not import those
menus back. tests/addon/test_pie_actions.py rejects that dependency and checks all target
IDs against literal menu declarations, without registering or executing the UI.
The test also requires the retained actions to match actual UI references.
Shortcut bindings now live only in JSON.

Selected archive cases also check late source changes at ZIP publication and
one-pass removal selections. They use plain ZIP fixtures without optional
encryption packages and do not register the add-on.

The portable member-rebuilding module checks retained-name and stored-name
iterators, container comments, ordering, attributes, cancellation and size bounds.

Portable wiki catalog and directory snapshot/cache cases exercise junction-safe
traversal in the embedded Python version, including versions before pathlib
added `Path.is_junction`. Viewer tests remain in their Qt host suite.

## Deluxe lifecycle performance

`python3 tests/blender/blender_keymap_performance.py --blender /path/to/Blender --output
tmp/test-results/keymap-performance` runs the current checkout in an isolated GUI
with factory preferences. It records three load/unload cycles, three Deluxe
toggle cycles, merged-update counts, and separate CPU profiles. Application
startup and profiling overhead are excluded from the cycle timings. It also
checks stable merged bindings, complete owned-resource cleanup, and preservation
of a native Preferences shortcut edit across refresh and disable/enable. It also
edits category/section choices through native checkbox properties, verifies JSON
persistence after reopening the store, and checks that legacy preference switches
cannot override the catalog. Draft toggles must update the live keymaps without writing JSON. Discard
restores saved behavior. Native checks also compare every offered input type
against Blender's classification and cover Repeat changes when switching inputs
or event phases,
the 24 shipped default disables, artist-created add-on disables, provider source
removal/recreation, context-menu source detection, and save/reopen of a
disposable userpref.blend to reject leaked preview deltas. Add `--capture-editor` to capture the Sections
UI enabled and with its subsection, category and master disabled, plus
the scrollable binding tree, binding inspector and a live default-disable rule.
The report includes editor draw timings. The checks
also verify checkbox reset on Discard and draft preservation across master
toggles. On macOS the child is confined to the output directory with network access denied.
The test does not load or save the user's preferences.

The embedded driver also compiles vendored production Python sources without
importing their optional toolkits. Syntax acceptance is separate from import,
registration and runtime behavior.

## Shared-library contract audit

`test_shared_contracts.py` resolves the add-on's shared imports and checks callable
argument shapes against the actual vendored modules. It also checks function global
bindings, including names brought in through wildcard exports, without importing
or registering Blender consumer modules. Blender property factory names are an
explicit static allowlist; the native check below validates the loaded modules.
The embedded smoke suite includes these checks and preserves namespace isolation.

## Native add-on fixture check

```sh
python tests/blender/blender_addon_smoke.py --blender "/path/to/Blender"
```

This driver copies tracked add-on files into a temporary package and starts Blender
with factory settings and private user resources. It enables/disables the add-on
twice, checks preference and shared Perforce providers, inspects live function
bindings, exercises save callbacks with source control disabled, exports a fixture
mesh through Blue Hole to FBX and GLB, verifies position restoration, and checks
operator/timer/handler/keymap cleanup. It neither connects to a Perforce server nor
sends assets to an engine. Temporary projects, exports and settings are removed
when the process exits; the printed JSON records the exercised phases.

For an explicitly chosen older-runtime check, add `--test-minimum-version 4.5.1`.
Only the temporary copy's `bl_info` minimum changes; the checkout keeps its declared
version. A pass in Blender 4.5.1 validates those fixture workflows there and does
not establish Blender 5.2.2 compatibility or interactive viewport behavior.

On October 23, 2026, the 5.2.2 alpha source passed both the embedded shared suite
and native registration/save/FBX/GLB fixture checks in Blender 4.5.1 LTS/Python 3.11.
The vendor copy is byte-checked against its recorded commonUtils commit. Shared
workflow documentation uses canonical repository URLs because `.github` files are
intentionally excluded from vendored packages.

Split-catalog regressions in `test_deluxe_catalog.py` cover shared record relocation,
section addition/removal, malformed and duplicate JSON, broken references, stale
external edits, rollback, and interrupted-save recovery. The native performance
driver fingerprints every catalog file during previews and captures the in-field
**Input Key…** prompt as well as the binding/default-rule panels.

`blender_zenuv.py` uses an explicitly supplied Logistics checkout, Blender binary,
and private add-on library to install legacy Zen UV into disposable resources,
upgrade through Logistics' real `AddonLibrary.apply`, then dispatch the two Deluxe
UV gestures in a foreground Blender window. It verifies removal of the old module
and absence of legacy `BH_Keymaps.py`. macOS confinement blocks network access and
writes outside the test output; temporary presets are removed on exit. The
4.5.1 case lowers only the copied Blue Hole compatibility declaration.

```sh
python3 tests/blender/blender_zenuv.py --blender /path/to/Blender --version 5.2.2 \
  --logistics-source /path/to/logistics --library /path/to/Blender_Addons_Library \
  --output tmp/test-results/zenuv-540/blender-522
```

The Other reorganization is checked against the historical ordered binding
fingerprint while normalizing only organizational owner names. The native merged
keymap digest also matches the catalog before reorganization. Capture checks
verify that selecting another keyboard key preserves Repeat without writing JSON.

The lifecycle driver also verifies the context-grouped binding editor,
category filters and name/key search, direct context creation, typed operator
suggestions, menu properties, unavailable operator persistence, category moves, and independent
command settings for bindings that use the same operator. It exercises operator
changes, reset, undo, deletion, save/reload, and preview cleanup. Catalog files
remain unchanged until Save and Apply Changes. Editor captures include the
context tree and the selected binding's command settings.

## Current release acceptance

`Scripts/validation.py native` requires Blender 5.2.2 and runs addon smoke,
`blender_keymap_performance.py` and `blender_addon_update.py --local`. With a
package receipt, all three use the exact reviewed ZIP bytes. The lifecycle
probe covers master/category/section toggles, structural editing, live preview,
provider source restoration, save/reload and a second-process preference reopen.
The updater probe covers personal profiles, custom environments, replaced default
environments and rollback after partial candidate registration. No additional
Python packages are installed in Blender. The online updater probe is run again
after pushing alpha to verify the published download path.

`factory-defaults.json` must match the split authoring catalog; the portable suite
checks it. Regenerate it with `Scripts/keymap_inventory.py --write-factory
keymaps/factory-defaults.json` after deliberate shipped-default edits. Package
members must match `Scripts/package-files.json`; candidate discovery alone never
satisfies that release gate.

The plugin-preset benchmark reports cumulative toggle, list-ready and painted
latency. Use at least 20 samples and report median/p95, fixture/provider versions
and cold versus warm behavior. Full category/master rebuilds and structural
first-draw cost are separate measurements. All bpy/RNA work stays on Blender's
main thread. Watcher time budgets are soft boundaries between atomic features,
not permission to interrupt an RNA mutation mid-operation.

Reviewed dispatch-chain signatures establish semantic identity and relative
order. Native keyboard-event receipts establish dispatch only for their named
stock/provider/modal cases. Missing plugin, hardware or OS cases remain explicit
coverage limits. A saved preference capture is evidence, never runtime input.

On Blender 5.2.2, `blender_keymap_runtime.py --stock-only --blender /path/to/Blender`
exercises actual stock replacement, poll fallback, pass-through and modal
cancel/restoration without a plugin dependency. The full provider mode still
requires a compatible installed MACHIN3tools fixture. The tested 1.13.2 fixture
cannot import on this build because `bpy_types` is absent; do not represent that
failed provider setup as a dispatch pass or silently patch the plugin under test.
