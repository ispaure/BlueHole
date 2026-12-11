"""
Blender native keymap access: keyconfigs, maps, events, operator properties, snapshots,
source verification and the ownership record of a native item.  Also batches merged keyconfig
updates.
"""

from dataclasses import dataclass, field
from contextlib import contextmanager
from collections.abc import Mapping
import math
import sys
import bpy
from ..provider_policy import module_matches
from ..descriptors import EVENT_FIELDS, KeymapScope, KeymapEvent, KeymapTarget, KeymapOverride, freeze as _freeze
from .state import (_FEATURES, _Pending)


_MISSING = object()


def _freeze_rna_array(prop, value):
    """Read a fixed numeric RNA array with its complete declared shape.

    Only Blender's observed array/vector/matrix classes are accepted here. This
    does not make arbitrary iterable objects valid descriptor/property values.
    """
    try:
        from mathutils import Matrix, Vector
        import mathutils
    except ImportError as exc:
        raise ValueError('unreadable_property_schema') from exc
    array_type = getattr(getattr(bpy, 'types', None), 'bpy_prop_array', None)
    scalar_type = {'BOOLEAN': bool, 'INT': int, 'FLOAT': float}.get(prop.type)
    raw_dimensions = tuple(prop.array_dimensions)
    if scalar_type is None or len(raw_dimensions) != 3:
        raise ValueError('unreadable_property_schema')
    dimensions = []
    ended = False
    for dimension in raw_dimensions:
        if type(dimension) is not int or dimension < 0 or (ended and dimension):
            raise ValueError('unreadable_property_schema')
        if dimension == 0:
            ended = True
        else:
            dimensions.append(dimension)
    if (not dimensions or type(prop.array_length) is not int
            or math.prod(dimensions) != prop.array_length):
        raise ValueError('unreadable_property_schema')

    def read(part, depth):
        if depth == len(dimensions):
            if type(part) is not scalar_type:
                raise ValueError('unreadable_property_schema')
            return _freeze(part)  # Reject nonfinite floats; canonicalize negative zero.
        remaining = len(dimensions) - depth
        kind = type(part)
        if not ((isinstance(array_type, type) and kind is array_type)
                or (scalar_type is float and remaining == 1 and kind in
                    tuple(getattr(mathutils, name, None) for name in ('Vector', 'Color', 'Euler', 'Quaternion')))
                or (scalar_type is float and kind is Matrix and remaining == 2)):
            raise ValueError('unreadable_property_schema')
        if len(part) != dimensions[depth]:
            raise ValueError('unreadable_property_schema')
        return tuple(read(part[index], depth + 1) for index in range(dimensions[depth]))

    return read(value, 0)


def _pointer(obj):
    try:
        return ('native', obj.as_pointer())
    except AttributeError:
        return ('python', id(obj))
    except (ReferenceError, RuntimeError):
        return None


def _same(a, b):
    if a is None or b is None:
        return False
    pointer = _pointer(a)
    return pointer is not None and pointer == _pointer(b)


def _members(collection):
    return tuple(collection)


def _contains(collection, obj):
    return any(_same(item, obj) for item in _members(collection))


def _remove_native_item(map_, item):
    """Single native removal leaf; fault probes may replace it temporarily."""
    map_.keymap_items.remove(item)


def _selector_key(selector):
    return (selector.scope, selector.event, selector.target, selector.source_role)


def _scope_event(request):
    if isinstance(request, KeymapOverride):
        return request.selector.scope, request.selector.event
    return request.scope, request.event


def _assignment_dependency_ready(request):
    if request.required_class and not hasattr(getattr(bpy, 'types', None), request.required_class):
        return False
    if request.required_addon and not _addon_enabled(request.required_addon):
        return False
    return not request.requires_operator or _operator_available(request.target.idname)


def _operator_available(idname):
    try:
        namespace, name = idname.split('.')
        getattr(getattr(bpy.ops, namespace), name).get_rna_type()
    except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False
    return True


def _addon_enabled(name):
    # Logistics may install the same provider as a legacy add-on or as an
    # extension in any repository namespace.
    return any(module_matches(module_name, (name,))
               and getattr(module, '__addon_enabled__', False)
               for module_name, module in tuple(sys.modules.items()))


@dataclass
class _Owned:
    config: object
    map: object
    item: object
    snapshot: tuple
    source_config: object = None
    source_map: object = None
    source_item: object = None
    source_snapshot: tuple = ()
    source_index: int = -1
    overtakes: int = 0
    detached: bool = False
    owner_id: str = ''
    request_id: str = ''
    item_id: int | None = field(default=None, init=False)
    config_pointer: tuple | None = field(default=None, init=False)
    map_pointer: tuple | None = field(default=None, init=False)
    item_pointer: tuple | None = field(default=None, init=False)

    def __post_init__(self):
        self.config_pointer = _pointer(self.config)
        self.map_pointer = _pointer(self.map)
        self.item_pointer = _pointer(self.item)
        try:
            self.item_id = self.item.id
        except (AttributeError, ReferenceError, RuntimeError):
            self.item_id = None


_MERGED_BATCH_DEPTH = 0


_MERGED_DIRTY = False


def get_window_manager():
    return getattr(bpy.context, 'window_manager', None)


def get_addon_keyconfig():
    wm = get_window_manager()
    return getattr(getattr(wm, 'keyconfigs', None), 'addon', None)


def get_keyconfig_sequence(check_user=True, check_addon=True, check_default=False):
    wm = get_window_manager()
    configs = getattr(wm, 'keyconfigs', None)
    if configs is None:
        return []
    return [config for enabled, role in ((check_user, 'user'), (check_addon, 'addon'),
                                         (check_default, 'default'))
            if enabled and (config := getattr(configs, role, None)) is not None]


def _scope(map_):
    try:
        return KeymapScope(map_.name, map_.space_type, map_.region_type,
                           map_.is_modal, getattr(map_, 'is_tool', None))
    except (AttributeError, ReferenceError, RuntimeError, ValueError) as exc:
        raise _Pending('unreadable_scope') from exc


def _maps(config, scope):
    try:
        return [map_ for map_ in _members(config.keymaps)
                if map_.name == scope.name and _scope(map_) == scope]
    except (AttributeError, ReferenceError, RuntimeError, TypeError) as exc:
        raise _Pending('unreadable_keymaps') from exc


def _one_map(config, scope, *, required=True):
    maps = _maps(config, scope)
    if len(maps) > 1:
        raise _Pending('ambiguous_scope', 'unsupported')
    if not maps and required:
        raise _Pending('missing_scope')
    return maps[0] if maps else None


def _config(role):
    wm = get_window_manager()
    config = getattr(getattr(wm, 'keyconfigs', None), role, None)
    if config is None:
        raise _Pending('keyconfig_unavailable', role=role)
    return config


def _update_merged():
    """Flush immediately, including inside a batch, before merged-map proofs."""
    global _MERGED_DIRTY
    wm = get_window_manager()
    update = getattr(getattr(wm, 'keyconfigs', None), 'update', None)
    if callable(update):
        try:
            # Keep backing properties through Blender's operator-type rebind.
            # They are needed to distinguish artist edits when a provider returns.
            update(keep_properties=True)
        except (AttributeError, ReferenceError, RuntimeError, TypeError) as exc:
            raise _Pending('merged_update_failed') from exc
    _MERGED_DIRTY = False


def _request_merged_update():
    global _MERGED_DIRTY
    _MERGED_DIRTY = True
    if not _MERGED_BATCH_DEPTH:
        _update_merged()


@contextmanager
def batch_merged_updates():
    """Coalesce source mutations on the main thread; flush before returning.

    Source membership, readback, and removal checks still run for every item.
    Callers that inspect merged keymaps must use _update_merged first. Nested
    batches and failed operations flush at the outer boundary, including any
    rollback removals. This is a merge boundary, not a source transaction.
    """
    global _MERGED_BATCH_DEPTH
    _MERGED_BATCH_DEPTH += 1
    try:
        yield
    finally:
        _MERGED_BATCH_DEPTH -= 1
        if not _MERGED_BATCH_DEPTH and _MERGED_DIRTY:
            _update_merged()


def _event(item):
    try:
        values = tuple(getattr(item, field, None) for field in EVENT_FIELDS)
        if values[0] in ('', None) or values[1] in ('', None) or any(value == '' for value in values):
            raise _Pending('unreadable_event')
        return KeymapEvent(*values)
    except (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError) as exc:
        raise _Pending('unreadable_event') from exc


def _properties(item):
    # A provider can unregister its operator before Blue Hole releases a KMI.
    # Blender may leave that item's property RNA pointing at the freed type;
    # even asking for properties.bl_rna can then segfault (not raise Python).
    # Resolve the live operator first, without touching the property pointer.
    if hasattr(getattr(bpy, 'app', None), 'version') and not _operator_available(item.idname):
        raise _Pending('waiting_for_provider')
    props = getattr(item, 'properties', None)
    if props is None:
        raise _Pending('unreadable_property_schema')
    schema = getattr(getattr(props, 'bl_rna', None), 'properties', None)
    if schema is None:
        # Mapping is useful for a deterministic fake; real Blender must provide RNA.
        if isinstance(props, Mapping):
            return _freeze(props)
        raise _Pending('unreadable_property_schema')
    return _read_property_group(props)


def _operator_property_group(prop, value):
    base = getattr(prop, 'fixed_type', None)
    while base is not None and base.identifier != 'OperatorProperties':
        base = base.base
    operator_properties = getattr(getattr(bpy, 'types', None), 'OperatorProperties', None)
    return base is not None and operator_properties is not None and isinstance(value, operator_properties)


def _read_property_group(props, depth=0):
    if depth > 4:
        raise _Pending('unreadable_property_schema')
    values = {}
    try:
        for prop in props.bl_rna.properties:
            name = prop.identifier
            if name == 'rna_type':
                continue
            value = getattr(props, name)
            if prop.type == 'POINTER':
                if not _operator_property_group(prop, value):
                    raise _Pending('unreadable_property_schema')
                values[name] = _read_property_group(value, depth + 1)
            elif prop.type == 'COLLECTION':
                # Gesture paths, paint strokes and batch-rename actions are
                # value collections. Include even empty collections so later
                # user edits remain visible to the ownership comparison.
                if len(value) > 4096:
                    raise _Pending('unreadable_property_schema')
                values[name] = tuple(_read_property_group(entry, depth + 1) for entry in value)
            elif prop.type == 'ENUM' and value == '':
                raise _Pending('unreadable_property_schema')
            elif getattr(prop, 'is_array', False):
                values[name] = _freeze_rna_array(prop, value)
            elif prop.type == 'ENUM' and getattr(prop, 'is_enum_flag', False) is True:
                allowed = _enum_flag_identifiers(prop)
                if type(value) is not set or any(type(v) is not str or v not in allowed for v in value):
                    raise ValueError('unreadable_property_schema')
                values[name] = tuple(sorted(value))
            else:
                values[name] = _freeze(value)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
        raise _Pending('unreadable_property_schema') from exc
    return _freeze(values)


def _declared_properties_match(actual, expected):
    def named_pairs(entries):
        return isinstance(entries, tuple) and bool(entries) and all(
            isinstance(pair, tuple) and len(pair) == 2 and isinstance(pair[0], str) for pair in entries)

    actual = dict(actual)
    for name, value in expected:
        observed = actual.get(name, _MISSING)
        # Nested tuples of named pairs are macro operator property groups.
        group = named_pairs(value) or value == () and named_pairs(observed)
        if group:
            if not isinstance(observed, tuple) or not _declared_properties_match(observed, value):
                return False
        elif observed != value:
            return False
    return True


def _enum_flag_identifiers(prop):
    if prop.type != 'ENUM' or getattr(prop, 'is_enum_flag', False) is not True:
        raise ValueError('unreadable_property_schema')
    identifiers = tuple(item.identifier for item in prop.enum_items)
    if not identifiers or any(type(identifier) is not str for identifier in identifiers):
        raise ValueError('unreadable_property_schema')
    # Empty enum identifiers are UI separators, never selectable flags.
    allowed = frozenset(identifier for identifier in identifiers if identifier)
    if not allowed:
        raise ValueError('unreadable_property_schema')
    return allowed


def _set_property(item, name, value):
    """Convert reviewed canonical flags/matrix rows to native RNA setter input."""
    _set_property_group(item.properties, name, value)


def _set_property_group(properties, name, value):
    schema = getattr(getattr(properties, 'bl_rna', None), 'properties', ())
    prop = next((prop for prop in schema if prop.identifier == name), None)
    if prop is not None and prop.type == 'POINTER':
        child = getattr(properties, name)
        if not _operator_property_group(prop, child):
            raise ValueError('unreadable_property_schema')
        for key, entry in value:
            _set_property_group(child, key, entry)
        return
    if prop is not None and prop.type == 'ENUM' and getattr(prop, 'is_enum_flag', False) is True:
        allowed = _enum_flag_identifiers(prop)
        if (type(value) is not tuple
                or any(type(flag) is not str or flag not in allowed for flag in value)
                or value != tuple(sorted(set(value)))):
            raise ValueError('unreadable_property_schema')
        value = set(value)
    elif prop is not None and prop.type == 'FLOAT' and getattr(prop, 'is_array', False):
        from mathutils import Matrix
        if type(getattr(properties, name)) is Matrix:
            # Native RNA tuple input is column-major for this property, whereas
            # Matrix readback and our canonical signature preserve logical rows.
            # The observed typed Matrix setter preserves that same row ordering.
            if (type(value) is not tuple or not value
                    or any(type(row) is not tuple or not row
                           or any(type(part) is not float for part in row) for row in value)):
                raise ValueError('unreadable_property_schema')
            matrix = Matrix(value)
            if _freeze_rna_array(prop, matrix) != value:
                raise ValueError('unreadable_property_schema')
            value = matrix
    setattr(properties, name, value)


def _target(item, modal):
    try:
        if modal:
            token = item.propvalue
            if not token or token == 'NONE':
                raise _Pending('unknown_modal_token', 'unsupported')
            return KeymapTarget(modal_value=token)
        idname = item.idname
        if not idname:
            raise _Pending('unreadable_target')
        return KeymapTarget(idname=idname, properties=_properties(item))
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
        raise _Pending('unreadable_target') from exc


def _snapshot(item, modal):
    try:
        return (_event(item), _target(item, modal), bool(item.active))
    except (AttributeError, ReferenceError, RuntimeError) as exc:
        raise _Pending('unreadable_item') from exc


def _exact_source(selector):
    if selector.source_role not in ('default', 'active', 'addon'):
        raise _Pending('unsupported_source_role', 'unsupported', selector.source_role)
    config = _config(selector.source_role)
    map_ = _one_map(config, selector.scope)
    if not _same(_config(selector.source_role), config):
        raise _Pending('source_generation_changed')
    matches = []
    for item in _members(map_.keymap_items):
        try:
            if _event(item) != selector.event:
                continue
            if selector.scope.is_modal:
                if getattr(item, 'propvalue') != selector.target.modal_value:
                    continue
            elif getattr(item, 'idname') != selector.target.idname:
                continue
            if _snapshot(item, selector.scope.is_modal) == (selector.event, selector.target, True):
                matches.append(item)
        except (AttributeError, ReferenceError, RuntimeError, ValueError) as exc:
            raise _Pending('unreadable_candidate_target') from exc
        except _Pending:
            # An unreadable candidate can mask an otherwise apparent exact match.
            raise
    if len(matches) > 1:
        raise _Pending('ambiguous_source', 'unsupported', selector.source_role)
    if not matches:
        raise _Pending('source_missing_or_edited', role=selector.source_role)
    if any(_same(matches[0], owned.item) and _same(map_, owned.map)
           for handle in _FEATURES.values() for owned in handle._owned.values()):
        raise _Pending('source_is_runtime_owned', 'unsupported', selector.source_role)
    return config, map_, matches[0]


def _preflight_merged_source(selector):
    merged = _one_map(_config('user'), selector.scope)
    candidates = []
    for item in _members(merged.keymap_items):
        if _event(item) != selector.event:
            continue
        try:
            discriminator = item.propvalue if selector.scope.is_modal else item.idname
        except (AttributeError, ReferenceError, RuntimeError, ValueError) as exc:
            raise _Pending('unreadable_merged_target', role='user') from exc
        wanted = selector.target.modal_value if selector.scope.is_modal else selector.target.idname
        if discriminator != wanted:
            continue
        snapshot = _snapshot(item, selector.scope.is_modal)
        if snapshot[:2] == (selector.event, selector.target):
            candidates.append(snapshot)
    if len(candidates) > 1:
        raise _Pending('ambiguous_merged_source', 'unsupported', 'user')
    if not candidates:
        raise _Pending('merged_source_missing_or_edited', role='user')
    if not candidates[0][2]:
        raise _Pending('merged_source_inactive', role='user')
