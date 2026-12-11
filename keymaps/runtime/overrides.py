"""
Overrides of existing (stock or provider) keymap items, including provider verification and
merged-order checks.
"""

import sys
import bpy
from ..provider_policy import PROVIDERS, module_matches
from ..descriptors import KeymapEvent, KeymapTarget
from .state import (_COUNTS, _CREATED_MAPS, _PROVIDER_REF_IDS, _Pending)
from .native import (_Owned, _config, _contains, _event, _exact_source, _members, _one_map, _pointer,
                     _preflight_merged_source, _same, _scope, _set_property, _snapshot, _update_merged)
from .cleanup import (_live_owned_members, _remove_empty_map)
from .assignments import (_new_item, _remove_raw, _validate_created)


_CONTEXT_PROOFS = frozenset(('stock_object_mode_select_all',
                             'synthetic_ordinary_provider',
                             'machin3tools_object_toggle_smooth',
                             'transform_translate_precision_cancel'))


_MODAL_PROOF = 'transform_translate_precision_cancel'


def _preflight_override(request):
    selector = request.selector
    if not request.replacement_active:
        raise _Pending('inactive_replacement_unsupported', 'unsupported', capability=request.capability)
    if request.replacement_event is not None and request.replacement_event != selector.event:
        raise _Pending('replacement_event_mismatch', 'unsupported', capability=request.capability)
    if request.capability not in ('ordinary_tail', 'modal_head'):
        raise _Pending('unsupported_capability', 'unsupported', capability=request.capability)
    if request.context not in _CONTEXT_PROOFS:
        raise _Pending('unproved_context', 'unsupported', capability=request.capability)
    if request.context == _MODAL_PROOF and request.capability != 'modal_head':
        raise _Pending('unproved_context', 'unsupported', capability=request.capability)
    if request.context == 'synthetic_ordinary_provider' and hasattr(bpy, 'app'):
        raise _Pending('test_capability_unavailable_in_blender', 'unsupported', capability=request.capability)
    if request.context == 'stock_object_mode_select_all':
        if not (selector.scope.name == 'Object Mode'
                and selector.scope.space_type == 'EMPTY'
                and selector.scope.region_type == 'WINDOW'
                and selector.scope.is_modal is False
                and selector.scope.is_tool in (False, None)
                and selector.event == KeymapEvent('A')
                and selector.target == KeymapTarget(
                    idname='object.select_all', properties={'action': 'SELECT'})
                and selector.source_role in ('default', 'active')
                and request.capability == 'ordinary_tail'):
            raise _Pending('unproved_stock_context', 'unsupported', capability=request.capability)
    if request.context == 'machin3tools_object_toggle_smooth':
        provider = KeymapTarget(idname='machin3.toggle_smooth', properties={
            'toggle_subd_overlays': False,
            'toggle_korean_bevel_overlays': True,
            'mode': 'SUBD',
        })
        if not (selector.scope.name == '3D View Generic'
                and selector.scope.space_type == 'VIEW_3D'
                and selector.scope.region_type == 'WINDOW'
                and selector.scope.is_modal is False
                and selector.scope.is_tool in (False, None)
                and selector.event == KeymapEvent('TAB', alt=True)
                and selector.target == provider
                and selector.source_role == 'addon'
                and request.capability == 'ordinary_tail'):
            raise _Pending('unproved_provider_context', 'unsupported', capability=request.capability)
    if selector.scope.is_tool not in (False, None):
        raise _Pending('unproved_tool_scope', 'unsupported', capability=request.capability)
    if request.capability == 'ordinary_tail':
        if selector.scope.is_modal or request.replacement.modal_value or selector.target.modal_value:
            raise _Pending('unsupported_capability', 'unsupported', capability=request.capability)
    else:
        if not selector.scope.is_modal or not request.replacement.modal_value or not selector.target.modal_value:
            raise _Pending('unsupported_capability', 'unsupported', capability=request.capability)
        if selector.source_role not in ('default', 'active'):
            raise _Pending('unsupported_source_role', 'unsupported', selector.source_role)
        if not _same(_config('active'), _config('default')):
            raise _Pending('unproved_active_modal_config', 'unsupported', selector.source_role)
        modal_event = KeymapEvent('LEFT_SHIFT', value='ANY', any=True,
                                  shift=-1, ctrl=-1, alt=-1, oskey=-1, hyper=-1)
        if not (request.context == _MODAL_PROOF
                and selector.scope.name == 'Transform Modal Map'
                and selector.scope.space_type == 'EMPTY'
                and selector.scope.region_type == 'WINDOW'
                and selector.scope.is_modal is True
                and selector.scope.is_tool in (False, None)
                and selector.event == modal_event
                and selector.target == KeymapTarget(modal_value='PRECISION')
                and request.replacement == KeymapTarget(modal_value='CANCEL')):
            raise _Pending('unproved_modal_context', 'unsupported', capability=request.capability)
    _exact_source(selector)
    _update_merged()
    _preflight_merged_source(selector)
    source_config, source_map, source_item = _exact_source(selector)
    if request.context == 'machin3tools_object_toggle_smooth':
        _verify_machin3_provider(source_map, source_item)
    if request.capability == 'modal_head':
        observed_tokens = {getattr(item, 'propvalue', None)
                           for item in _members(source_map.keymap_items)}
        if request.replacement.modal_value not in observed_tokens:
            raise _Pending('modal_token_not_observed', 'unsupported', selector.source_role,
                           request.capability)
    source_items = _members(source_map.keymap_items)
    source_index = next(i for i, item in enumerate(source_items) if _same(item, source_item))
    return source_config, source_map, source_item, _snapshot(source_item, selector.scope.is_modal), source_index


def _proof_generation(proof):
    return (_pointer(proof[0]), _pointer(proof[1]), _pointer(proof[2]),
            proof[3], proof[4])


def _verify_machin3_provider(source_map, source_item):
    policy = PROVIDERS['MACHIN3tools']
    matches = [(name, module) for name, module in tuple(sys.modules.items())
               if module_matches(name, policy.modules) and getattr(module, '__addon_enabled__', False) is True]
    if len(matches) != 1:
        _PROVIDER_REF_IDS.clear()
        raise _Pending('provider_unavailable', role='addon')
    module_name, module = matches[0]
    if any(record[0] is not module for record in _PROVIDER_REF_IDS.values()):
        _PROVIDER_REF_IDS.clear()
    info = getattr(module, 'bl_info', None)
    version = info.get('version', ()) if isinstance(info, dict) else ()
    if not isinstance(version, (tuple, list)) or tuple(version[:3]) not in policy.replacement_versions:
        raise _Pending('unproved_provider_version', 'unsupported', 'addon')
    addons = getattr(getattr(bpy.context, 'preferences', None), 'addons', None)
    if addons is None:
        _PROVIDER_REF_IDS.clear()
        raise _Pending('provider_unavailable', role='addon')
    try:
        entry = addons.get(module_name) if hasattr(addons, 'get') else next(
            (entry for entry in addons if getattr(entry, 'module', None) == module_name), None)
        if entry is None or getattr(entry, 'module', None) != module_name or \
                getattr(getattr(entry, 'preferences', None), 'activate_smooth', None) is not True:
            _PROVIDER_REF_IDS.clear()
            raise _Pending('provider_unavailable', role='addon')
    except (AttributeError, ReferenceError, RuntimeError, TypeError) as exc:
        raise _Pending('provider_unavailable', role='addon') from exc
    try:
        bpy.ops.machin3.toggle_smooth.get_rna_type()
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
        raise _Pending('provider_operator_unavailable', role='addon') from exc
    source_id = getattr(source_item, 'id', None)
    if source_id is None:
        raise _Pending('provider_reference_unreadable', 'unsupported', 'addon')
    try:
        pairs = tuple(module.keymaps)
        for key, record in tuple(_PROVIDER_REF_IDS.items()):
            if not any(map_ is record[1] and item is record[2] for map_, item in pairs):
                _PROVIDER_REF_IDS.pop(key, None)
        trusted = False
        for map_, item in pairs:
            if not (_same(map_, source_map) and _same(item, source_item)):
                continue
            key = (id(module), id(map_), id(item))
            record = _PROVIDER_REF_IDS.get(key)
            item_id = getattr(item, 'id', None)
            if record is not None and (record[0] is not module or record[1] is not map_
                                       or record[2] is not item or record[3] != item_id):
                raise _Pending('provider_reference_generation_changed', 'unsupported', 'addon')
            if item_id != source_id:
                continue
            _PROVIDER_REF_IDS[key] = (module, map_, item, item_id)
            trusted = True
            break
        if not trusted:
            raise _Pending('provider_reference_missing', role='addon')
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
        raise _Pending('provider_reference_unreadable', 'unsupported', 'addon') from exc


def _merged_order(request, owned, source_item):
    _update_merged()
    own_live = _live_owned_members(owned)
    if own_live is None or not _contains(owned.source_map.keymap_items, source_item):
        raise _Pending('source_generation_changed')
    merged_config = _config('user')
    merged_map = _one_map(merged_config, request.selector.scope)
    items = _members(merged_map.keymap_items)
    own_snapshot = _snapshot(own_live[1], request.selector.scope.is_modal)
    source_snapshot = _snapshot(source_item, request.selector.scope.is_modal)
    owned_positions = []
    source_positions = []
    for i, item in enumerate(items):
        if _event(item) != request.selector.event:
            continue
        try:
            discriminator = (item.propvalue if request.selector.scope.is_modal else item.idname)
        except (AttributeError, ReferenceError, RuntimeError, ValueError) as exc:
            raise _Pending('unreadable_merged_target') from exc
        if discriminator not in (owned.snapshot[1].modal_value or owned.snapshot[1].idname,
                                 source_snapshot[1].modal_value or source_snapshot[1].idname):
            continue
        snapshot = _snapshot(item, request.selector.scope.is_modal)
        if snapshot == own_snapshot:
            owned_positions.append(i)
        if snapshot == source_snapshot:
            source_positions.append(i)
    # Merged items may be distinct native objects. The full emitted fields and
    # unique ordering are the available structural proof there.
    if len(owned_positions) != 1 or len(source_positions) != 1 or owned_positions[0] >= source_positions[0]:
        raise _Pending('merged_priority_unproved', 'unsupported', 'user')


def _create_override(request, proof, owner_id):
    source_config, source_map, source_item, source_snapshot, source_index = proof
    if _snapshot(source_item, request.selector.scope.is_modal) != source_snapshot or not _contains(source_map.keymap_items, source_item):
        raise _Pending('source_generation_changed')
    if request.capability == 'modal_head':
        before = {_pointer(item) for item in _members(source_map.keymap_items)}
        try:
            item = source_map.keymap_items.new_from_item(source_item, head=True)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
            candidates = [candidate for candidate in _members(source_map.keymap_items)
                          if _pointer(candidate) not in before]
            if len(candidates) == 1:
                partial = _Owned(source_config, source_map, candidates[0], (),
                                 owner_id=owner_id, request_id=request.request_id)
                _remove_raw(partial)
            raise _Pending('modal_copy_unavailable', 'unsupported') from exc
        owned = _Owned(source_config, source_map, item, (), source_config, source_map,
                       source_item, source_snapshot, source_index,
                       owner_id=owner_id, request_id=request.request_id)
        try:
            item.propvalue = request.replacement.modal_value
            _validate_created(owned, request.selector.event, request.replacement)
            _merged_order(request, owned, source_item)
            _COUNTS['created'] += 1
            return owned
        except Exception:
            _remove_raw(owned)
            raise
    addon = _config('addon')
    addon_map = _one_map(addon, request.selector.scope, required=False)
    created_map = False
    if addon_map is None:
        before_maps = {_pointer(candidate) for candidate in _members(addon.keymaps)}
        addon_map = addon.keymaps.new(name=request.selector.scope.name,
                                      space_type=request.selector.scope.space_type,
                                      region_type=request.selector.scope.region_type)
        if _pointer(addon_map) in before_maps:
            raise _Pending('existing_map_scope_conflict', 'unsupported')
        created_map = True
        _CREATED_MAPS[(_pointer(addon), _pointer(addon_map))] = (addon, addon_map)
    if _scope(addon_map) != request.selector.scope:
        if created_map:
            _remove_empty_map(addon, addon_map)
        raise _Pending('created_scope_mismatch', 'unsupported')
    try:
        item = _new_item(addon, addon_map, request.replacement, request.selector.event,
                         owner_id, request.request_id)
    except Exception:
        if created_map:
            _remove_empty_map(addon, addon_map)
        raise
    owned = _Owned(addon, addon_map, item, (), source_config, source_map,
                   source_item, source_snapshot, source_index,
                   owner_id=owner_id, request_id=request.request_id)
    try:
        for key, value in request.replacement.properties:
            _set_property(item, key, value)
        _validate_created(owned, request.selector.event, request.replacement)
        _merged_order(request, owned, source_item)
        _COUNTS['created'] += 1
        return owned
    except Exception:
        _remove_raw(owned)
        if created_map:
            _remove_empty_map(addon, addon_map)
        raise
