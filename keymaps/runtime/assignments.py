"""
Creation and validation of owned keymap assignments, and owned-event conflict checks.
"""

from ..descriptors import EVENT_FIELDS, KeymapEvent
from .state import (_COUNTS, _CREATED_MAPS, _FEATURES, _PENDING_CLEANUP, _Pending)
from .native import (_Owned, _config, _declared_properties_match, _members, _one_map, _pointer,
                     _remove_native_item, _request_merged_update, _scope, _set_property, _snapshot)
from .cleanup import (_live_owned_members, _queue_cleanup, _remove_empty_map, _valid_owned)


def _new_item(config, map_, target, event, owner_id, request_id):
    kwargs = dict(type=event.type, value=event.value, any=event.any,
                  shift=event.shift, ctrl=event.ctrl, alt=event.alt,
                  oskey=event.oskey, key_modifier=event.key_modifier,
                  direction=event.direction, repeat=event.repeat, head=False)
    # Blender versions differ on repeat/head keyword support; a rejected schema
    # fails closed rather than emitting an item with silently changed fields.
    before = {_pointer(item) for item in _members(map_.keymap_items)}
    try:
        item = map_.keymap_items.new(target.idname, **kwargs)
        # Hyper is exposed on newer keymap items but is not accepted by every
        # version's creation API. Set it on the owned item, then verify readback.
        if event.hyper not in (None, False):
            if not hasattr(item, 'hyper'):
                raise AttributeError('Hyper modifier is unavailable')
            item.hyper = event.hyper
    except (TypeError, AttributeError, ValueError, RuntimeError) as exc:
        candidates = [item for item in _members(map_.keymap_items)
                      if _pointer(item) not in before]
        if len(candidates) == 1:
            partial = _Owned(config, map_, candidates[0], (), owner_id=owner_id,
                             request_id=request_id)
            _remove_raw(partial)
        raise _Pending('unsupported_creation_schema', 'unsupported') from exc
    return item


def _validate_created(owned, expected_event, expected_target, expected_active=True):
    if not _valid_owned(owned):
        raise _Pending('created_membership_lost')
    actual = _snapshot(owned.item, _scope(owned.map).is_modal)
    if actual != (expected_event, expected_target, expected_active):
        raise _Pending('created_readback_mismatch', 'unsupported')
    owned.snapshot = actual


def _legacy_event_readback(actual, expected):
    defaults = KeymapEvent(expected.type, expected.value)
    for field in EVENT_FIELDS:
        observed = getattr(actual, field)
        wanted = getattr(expected, field)
        if observed is None and field not in ('type', 'value') and wanted == getattr(defaults, field):
            continue
        if observed != wanted:
            return False
    return True


def _create_assignment(request, owner_id):
    if request.scope.is_modal:
        return _create_modal_assignment(request, owner_id)
    if request.target.modal_value:
        raise _Pending('unsupported_assignment_kind', 'unsupported')
    config = _config('addon')
    map_ = _one_map(config, request.scope, required=False)
    created_map = False
    if map_ is None:
        if request.scope.is_tool is not None:
            raise _Pending('unproved_tool_scope', 'unsupported')
        before_maps = {_pointer(candidate) for candidate in _members(config.keymaps)}
        map_ = config.keymaps.new(name=request.scope.name, space_type=request.scope.space_type,
                                  region_type=request.scope.region_type)
        if _pointer(map_) in before_maps:
            raise _Pending('existing_map_scope_conflict', 'unsupported')
        created_map = True
        _CREATED_MAPS[(_pointer(config), _pointer(map_))] = (config, map_)
    actual_scope = _scope(map_)
    if (actual_scope.name, actual_scope.space_type, actual_scope.region_type,
            actual_scope.is_modal) != (request.scope.name, request.scope.space_type,
                                       request.scope.region_type, request.scope.is_modal) or \
            (request.scope.is_tool is not None and actual_scope.is_tool != request.scope.is_tool) or \
            actual_scope.is_tool is True:
        if created_map:
            _remove_empty_map(config, map_)
        raise _Pending('created_scope_mismatch', 'unsupported')
    try:
        item = _new_item(config, map_, request.target, request.event,
                         owner_id, request.request_id)
    except Exception:
        if created_map:
            _remove_empty_map(config, map_)
        raise
    owned = _Owned(config, map_, item, (), owner_id=owner_id,
                   request_id=request.request_id)
    try:
        for key, value in request.target.properties:
            _set_property(item, key, value)
        item.active = request.active
        if request.declared_properties_only:
            actual = _snapshot(item, False)
            if not _legacy_event_readback(actual[0], request.event) or \
                    actual[2] != request.active or actual[1].idname != request.target.idname:
                raise _Pending('created_readback_mismatch', 'unsupported')
            if not _declared_properties_match(actual[1].properties, request.target.properties):
                raise _Pending('created_readback_mismatch', 'unsupported')
            owned.snapshot = actual
        else:
            _validate_created(owned, request.event, request.target, request.active)
        _request_merged_update()
        if not _valid_owned(owned):
            raise _Pending('created_membership_lost')
        _COUNTS['created'] += 1
        return owned
    except Exception:
        _remove_raw(owned)
        if created_map:
            _remove_empty_map(config, map_)
        raise


def _create_modal_assignment(request, owner_id):
    """Add a reversible modal alias to the actual built-in handler map.

    Blender does not merge add-on modal maps into its modal handlers. Register
    only in an existing default modal map, never in the saved user keyconfig.
    """
    if not request.target.modal_value:
        raise _Pending('unsupported_assignment_kind', 'unsupported')
    config = _config('default')
    map_ = _one_map(config, request.scope)
    event = request.event
    kwargs = {name: getattr(event, name) for name in EVENT_FIELDS
              if name not in {'map_type', 'hyper'}}
    before = {_pointer(item) for item in _members(map_.keymap_items)}

    def remove_partial():
        for candidate in _members(map_.keymap_items):
            if _pointer(candidate) not in before:
                _remove_raw(_Owned(config, map_, candidate, (), owner_id=owner_id,
                                   request_id=request.request_id))

    try:
        item = map_.keymap_items.new_modal(request.target.modal_value, **kwargs)
    except (TypeError, ValueError, RuntimeError) as exc:
        remove_partial()
        raise _Pending('unsupported_modal_token_or_event', 'unsupported') from exc
    owned = _Owned(config, map_, item, (), owner_id=owner_id, request_id=request.request_id)
    try:
        # new_modal has no head argument. Copy the freshly created item to the
        # front so a built-in ANY event cannot swallow a more specific alias.
        # Both objects are ours, so removing the temporary tail is safe.
        front = map_.keymap_items.new_from_item(item, head=True)
        owned = _Owned(config, map_, front, (), owner_id=owner_id, request_id=request.request_id)
        _remove_native_item(map_, item)
        item = front
        if event.hyper not in (None, False):
            item.hyper = event.hyper
        item.active = request.active
        _validate_created(owned, event, request.target, request.active)
        _request_merged_update()
        _COUNTS['created'] += 1
        return owned
    except Exception:
        remove_partial()
        raise


def _remove_raw(owned):
    live = _live_owned_members(owned)
    if live is None:
        return 'stale_owned_reference'
    map_, item = live
    try:
        _remove_native_item(map_, item)
        _remove_empty_map(owned.config, map_)
        try:
            _request_merged_update()
        except _Pending:
            return 'released_merged_update_failed'
        return 'released'
    except (AttributeError, ReferenceError, RuntimeError, ValueError):
        if not _valid_owned(owned):
            return 'released'
        if not owned.snapshot:
            try:
                owned.snapshot = _snapshot(item, _scope(map_).is_modal)
            except _Pending:
                owned.snapshot = ()
        _queue_cleanup(owned)
        return 'owned_remove_failed'


def _conflicting_owned_event(owner_id, scope, event, dispatch_group=''):
    for other in _FEATURES.values():
        if other.owner_id == owner_id:
            continue
        for owned in other._owned.values():
            # Only a matching captured event can conflict. Native membership
            # checks scan Blender collections, so avoid them for unrelated rows.
            if not owned.snapshot or not owned.snapshot[2] or owned.snapshot[0] != event:
                continue
            live = _live_owned_members(owned)
            if live is not None and _scope(live[0]) == scope:
                # Reviewed poll chains (and Blender's paired modal actions)
                # deliberately share an event. Unrelated assignments still fail.
                if dispatch_group and any(request.request_id == owned.request_id
                                          and request.dispatch_group == dispatch_group
                                          for request in other.assignments):
                    continue
                return True
    for records in _PENDING_CLEANUP.values():
        for owned, _ in records:
            if owned.snapshot and (not owned.snapshot[2] or owned.snapshot[0] != event):
                continue
            live = _live_owned_members(owned)
            if live is None or _scope(live[0]) != scope:
                continue
            if not owned.snapshot or (owned.snapshot[2] and owned.snapshot[0] == event):
                return True
    return False
