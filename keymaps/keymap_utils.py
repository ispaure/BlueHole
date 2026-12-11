"""Exact, session-owned Blender keymap registration and replacement.

No selector is an ownership token. Only a native item created in this session and
still present in its original configuration/map may be removed by this module.
"""

__author__ = 'Marc-André Voyer'
__copyright__ = 'Copyright (C) 2020-2026, Marc-André Voyer'
__license__ = "MIT License"
__maintainer__ = 'Marc-André Voyer'
__email__ = 'marcandre.voyer@gmail.com'
__status__ = 'Production'

from dataclasses import dataclass, field
from contextlib import contextmanager
from collections.abc import Mapping
import math
import sys
import time

import bpy
from .provider_policy import PROVIDERS, module_matches

from .descriptors import (EVENT_FIELDS, SCOPE_FIELDS, KeymapScope, KeymapEvent, KeymapTarget,
                          KeymapAssignment, KeymapSelector, KeymapOverride, KeymapDiagnostic, freeze as _freeze)

# Implementation lives in keymaps/runtime/.  Every runtime name stays importable from here, so
# callers and tests that use keymap_utils.<name> keep working.
# fmt: off
from .runtime.state import (_BOUND_CATEGORIES, _CLEANUP_RETRY_REASONS, _COUNTS, _CREATED_MAPS, _FEATURES,
                            _PAIR_ALIASES, _PENDING_CLEANUP, _PROVIDER_REF_IDS, _Pending, _RETAINED_EDITED,
                            _UNREADABLE_CLEANUP_REASONS)
from .runtime.native import (_MISSING, _Owned, _addon_enabled, _assignment_dependency_ready, _config,
                             _contains, _declared_properties_match, _enum_flag_identifiers, _event,
                             _exact_source, _freeze_rna_array, _maps, _members, _one_map,
                             _operator_available, _operator_property_group, _pointer,
                             _preflight_merged_source, _properties, _read_property_group,
                             _remove_native_item, _request_merged_update, _same, _scope, _scope_event,
                             _selector_key, _set_property, _set_property_group, _snapshot, _target,
                             _update_merged, batch_merged_updates, get_addon_keyconfig,
                             get_keyconfig_sequence, get_window_manager)
from .runtime.cleanup import (_cleanup_key, _cleanup_one, _diagnostic, _dormant_cleanup,
                              _forget_handle_pairs, _live_owned_members, _queue_cleanup, _ready_cleanup_keys,
                              _remember_pair, _remove_empty_map, _remove_owned, _retain_edited,
                              _retry_cleanup, _retry_cleanup_key, _valid_owned, blocking_cleanup,
                              drain_cleanup, pending_cleanup, retained_edits, retry_unreadable_cleanup,
                              unreadable_cleanup_pending)
from .runtime.assignments import (_conflicting_owned_event, _create_assignment, _create_modal_assignment,
                                  _legacy_event_readback, _new_item, _remove_raw, _validate_created)
from .runtime.overrides import (_CONTEXT_PROOFS, _MODAL_PROOF, _create_override, _merged_order,
                                _preflight_override, _proof_generation, _verify_machin3_provider)
from .runtime.features import (FeatureHandle, bind_category_pairs, drain_legacy, owned_pairs_for_map,
                               owned_request_for_merged_item, reconcile, register_feature, release_all,
                               release_owned_pairs, runtime_diagnostics, runtime_stats, sync_category_pairs)
# fmt: on


def capture_scope(map_):
    return _scope(map_)


def resolve_scope(stated, config):
    """Resolve a catalog scope's observable tool state without changing maps."""
    if config is None or stated.is_tool is not None:
        return stated
    try:
        candidates = [capture_scope(map_) for map_ in config.keymaps
                      if map_.name == stated.name
                      and map_.space_type == stated.space_type
                      and map_.region_type == stated.region_type
                      and not map_.is_modal]
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        return stated
    return candidates[0] if len(candidates) == 1 else stated


def capture_event(item):
    return _event(item)


def capture_target(item, *, modal=False):
    return _target(item, modal)


def capture_selector(map_, item, *, source_role='default', ledger_id='', sample_id=''):
    """Read every effective field from a native source row for a strict selector."""
    scope = _scope(map_)
    if not _contains(map_.keymap_items, item):
        raise ValueError('item is not a member of source map')
    return KeymapSelector(scope, _event(item), _target(item, scope.is_modal),
                          source_role, ledger_id, sample_id)


def get_or_create_keymap(kc, keymap_name, space_type, region_type='WINDOW'):
    if kc is None or not _same(kc, get_addon_keyconfig()):
        return None
    try:
        maps = [map_ for map_ in _members(kc.keymaps)
                if (scope := _scope(map_)).name == keymap_name
                and scope.space_type == space_type and scope.region_type == region_type
                and not scope.is_modal]
        if len(maps) > 1:
            return None
        if maps:
            return maps[0]
        before_maps = {_pointer(candidate) for candidate in _members(kc.keymaps)}
        map_ = kc.keymaps.new(name=keymap_name, space_type=space_type,
                              region_type=region_type)
        if _pointer(map_) in before_maps:
            return None
        _CREATED_MAPS[(_pointer(kc), _pointer(map_))] = (kc, map_)
        return map_
    except (_Pending, AttributeError, ReferenceError, RuntimeError, TypeError):
        return None


def find_matching_kmi(km, idname, property_name=None, property_value=None):
    if km is None:
        return None
    for item in km.keymap_items:
        if getattr(item, 'idname', None) == idname and (property_name is None or
                getattr(getattr(item, 'properties', None), property_name, _MISSING) == property_value):
            return item
    return None


def remove_matching_kmis(km, idname, property_name=None, property_value=None):
    """Legacy name retained for callers; matching cannot authorize deletion."""
    return 0


# Public Blender adapter boundary. Internal ownership records never leave this module.
Pending = _Pending


def configuration(role):
    return _config(role)


def native_identity(value):
    return _pointer(value)


def same_identity(left, right):
    return _same(left, right)


def contains_native(collection, value):
    return _contains(collection, value)


def matching_maps(config, scope):
    return _maps(config, scope)


def matching_map(config, scope, *, required=True):
    return _one_map(config, scope, required=required)


def exact_source(selector):
    return _exact_source(selector)


def verify_merged_source(selector):
    return _preflight_merged_source(selector)


def snapshot_item(item, modal):
    return _snapshot(item, modal)


def flush_merged():
    return _update_merged()


def request_merged_update():
    return _request_merged_update()


def provider_enabled(name):
    return _addon_enabled(name)


def verify_override(request):
    return _preflight_override(request)


def declared_properties_match(actual, expected):
    return _declared_properties_match(actual, expected)


def release_features(owners):
    """Release selected owners in reverse registration order."""
    selected = set(owners)
    return tuple((owner, handle.release()) for owner, handle in reversed(tuple(_FEATURES.items()))
                 if owner in selected)


def owned_item_tokens(config):
    """Immutable native identities used to exclude our own modal aliases."""
    pointer = _pointer(config)
    return frozenset((owned.map_pointer, owned.item_pointer, owned.item_id)
                     for handle in _FEATURES.values() for owned in handle._owned.values()
                     if owned.config_pointer == pointer)
