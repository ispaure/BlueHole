"""
Removal of owned keymap items, the retry queue for removals that could not complete,
request pairing and retained user edits.
"""

import bpy
from ..descriptors import KeymapDiagnostic
from .state import (_CLEANUP_RETRY_REASONS, _COUNTS, _CREATED_MAPS, _FEATURES, _PAIR_ALIASES,
                    _PENDING_CLEANUP, _Pending, _RETAINED_EDITED, _UNREADABLE_CLEANUP_REASONS)
from .native import (_contains, _members, _operator_available, _pointer, _remove_native_item,
                     _request_merged_update, _same, _scope, _snapshot, _update_merged, get_window_manager)


def _diagnostic(handle, request, status, reason, role='', capability=''):
    if not capability and status in ('pending', 'unsupported'):
        capability = getattr(request, 'capability', '')
    return KeymapDiagnostic(handle.owner_id, request.request_id, status, reason,
                            getattr(request, 'ledger_id', '') or getattr(getattr(request, 'selector', None), 'ledger_id', ''),
                            getattr(request, 'sample_id', '') or getattr(getattr(request, 'selector', None), 'sample_id', ''),
                            role, getattr(request, 'context', ''), capability)


def _live_owned_members(owned):
    if any(token is None for token in (owned.config_pointer, owned.map_pointer,
                                       owned.item_pointer)):
        return None
    try:
        configs = get_window_manager().keyconfigs
        config = next((candidate for role in ('addon', 'default', 'active')
                       if (candidate := getattr(configs, role, None)) is not None
                       and _pointer(candidate) == owned.config_pointer), None)
        if config is None:
            return None
        map_ = next((candidate for candidate in _members(config.keymaps)
                     if _pointer(candidate) == owned.map_pointer), None)
        if map_ is None:
            return None
        if owned.item_pointer is None:
            return None
        for item in _members(map_.keymap_items):
            if _pointer(item) != owned.item_pointer:
                continue
            live_id = getattr(item, 'id', None)
            if owned.item_id is None:
                if hasattr(bpy, 'app'):
                    return None
            elif live_id != owned.item_id:
                return None
            return map_, item
        return None
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        return None


def _valid_owned(owned):
    return _live_owned_members(owned) is not None


def _remove_owned(owned):
    live = _live_owned_members(owned)
    if live is None:
        return 'stale_owned_reference'
    map_, item = live
    try:
        if _snapshot(item, _scope(map_).is_modal) != owned.snapshot:
            _retain_edited(owned)
            return 'user_edited_owned_item_retained'
    except _Pending as issue:
        reason = 'owned_snapshot_unavailable'
        if (issue.reason == 'waiting_for_provider' and owned.snapshot
                and item.idname == owned.snapshot[1].idname):
            reason = 'owned_operator_unavailable'
        _queue_cleanup(owned, reason)
        return reason
    try:
        _remove_native_item(map_, item)
        _COUNTS['removed'] += 1
        _remove_empty_map(owned.config, map_)
        try:
            _request_merged_update()
        except _Pending:
            return 'released_merged_update_failed'
        return 'released'
    except (AttributeError, ReferenceError, RuntimeError, ValueError):
        if _valid_owned(owned):
            _queue_cleanup(owned)
            return 'owned_remove_failed'
        return 'released'


def _cleanup_key(owned):
    return owned.owner_id, owned.request_id


def _queue_cleanup(owned, reason='owned_remove_failed'):
    key = _cleanup_key(owned)
    records = _PENDING_CLEANUP.setdefault(key, [])
    if not any(record[0] is owned for record in records):
        records.append((owned, reason))


def _cleanup_one(owned):
    if not _valid_owned(owned):
        return 'stale_owned_reference'
    if not owned.snapshot:
        _retain_edited(owned)
        return 'unreadable_owned_item_retained'
    return _remove_owned(owned)


def _retry_cleanup_key(key):
    records = _PENDING_CLEANUP.get(key, ())
    remaining = []
    for owned, reason in records:
        if _dormant_cleanup(owned, reason):
            remaining.append((owned, reason))
            continue
        if reason == 'owned_operator_unavailable' and _valid_owned(owned):
            try:
                # Operator registration can queue Blender's property-RNA
                # rebind. Flush it before touching a previously freed pointer.
                _update_merged()
            except _Pending:
                remaining.append((owned, reason))
                continue
        outcome = _cleanup_one(owned)
        if outcome in _CLEANUP_RETRY_REASONS:
            remaining.append((owned, outcome))
        else:
            handle = _FEATURES.get(key[0])
            if handle is not None and handle._owned.get(key[1]) is owned:
                handle._owned.pop(key[1], None)
    _PENDING_CLEANUP.pop(key, None)
    if remaining:
        _PENDING_CLEANUP[key] = remaining


def _dormant_cleanup(owned, reason):
    if reason != 'owned_operator_unavailable':
        return False
    live = _live_owned_members(owned)
    return (live is not None and live[1].idname == owned.snapshot[1].idname
            and not _operator_available(live[1].idname))


def _ready_cleanup_keys():
    return tuple(key for key, records in _PENDING_CLEANUP.items()
                 if any(not _dormant_cleanup(owned, reason) for owned, reason in records))


def _retry_cleanup(limit=None, *, keys=None):
    diagnostics = []
    if keys is None:
        keys = _ready_cleanup_keys()
    for key in keys[:limit]:
        _retry_cleanup_key(key)
        pending = _PENDING_CLEANUP.get(key)
        diagnostics.append(KeymapDiagnostic(key[0], key[1],
                                            'pending' if pending else 'released',
                                            pending[0][1] if pending else 'cleanup_complete'))
    return tuple(diagnostics)


def retry_unreadable_cleanup(budget):
    """Retry released bindings during preference reload without registering anything."""
    keys = tuple(key for key in _ready_cleanup_keys() if any(
        reason in _UNREADABLE_CLEANUP_REASONS for _, reason in _PENDING_CLEANUP[key]))
    _retry_cleanup(limit=budget, keys=keys)
    return unreadable_cleanup_pending()


def pending_cleanup():
    return tuple({'owner_id': owner_id, 'request_id': request_id, 'reason': reason}
                 for (owner_id, request_id), records in _PENDING_CLEANUP.items()
                 for _, reason in records)


def blocking_cleanup():
    """An unloaded operator can't dispatch. Its row still requires exact cleanup."""
    return bool(_ready_cleanup_keys())


def unreadable_cleanup_pending():
    return any(reason in _UNREADABLE_CLEANUP_REASONS
               for records in _PENDING_CLEANUP.values() for _, reason in records)


def drain_cleanup(budget=16):
    """Retry released ownership without refreshing or creating any bindings."""
    _retry_cleanup(limit=budget)
    return not _PENDING_CLEANUP


def _remember_pair(handle, request_id, owned):
    key = id(owned.map), id(owned.item)
    _PAIR_ALIASES[key] = (owned.map, owned.item, handle, request_id)


def _forget_handle_pairs(handle):
    for key, alias in tuple(_PAIR_ALIASES.items()):
        if alias[2] is handle:
            _PAIR_ALIASES.pop(key, None)


def _retain_edited(owned):
    owned.detached = True
    _RETAINED_EDITED[(owned.config_pointer, owned.map_pointer, owned.item_pointer,
                      owned.item_id)] = owned
    _CREATED_MAPS.pop((owned.config_pointer, owned.map_pointer), None)


def retained_edits():
    """Visible source rows transferred to the user after direct source edits."""
    rows = []
    for key, owned in tuple(_RETAINED_EDITED.items()):
        if not _valid_owned(owned):
            _RETAINED_EDITED.pop(key, None)
            continue
        try:
            scope = _scope(owned.map)
            current = _snapshot(owned.item, scope.is_modal)
        except _Pending:
            current = None
            scope = None
        rows.append({'owner_id': owned.owner_id, 'request_id': owned.request_id,
                     'scope': scope, 'current': current})
    return tuple(rows)


def _remove_empty_map(config, map_):
    key = (_pointer(config), _pointer(map_))
    recorded = _CREATED_MAPS.get(key)
    if recorded is None or not (_same(recorded[0], config) and _same(recorded[1], map_)):
        return
    try:
        if _contains(config.keymaps, map_) and not _members(map_.keymap_items):
            config.keymaps.remove(map_)
            _CREATED_MAPS.pop(key, None)
    except (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError):
        pass
