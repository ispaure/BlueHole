"""
Feature handles: registration, refresh, reconciliation, release and category pairing.
"""

import time
from ..descriptors import KeymapAssignment, KeymapOverride, KeymapDiagnostic
from .state import (_BOUND_CATEGORIES, _CLEANUP_RETRY_REASONS, _COUNTS, _CREATED_MAPS, _FEATURES,
                    _PAIR_ALIASES, _PENDING_CLEANUP, _Pending, _RETAINED_EDITED)
from .native import (_assignment_dependency_ready, _config, _contains, _event, _members, _pointer, _same,
                     _scope, _scope_event, _snapshot, get_window_manager)
from .cleanup import (_diagnostic, _forget_handle_pairs, _live_owned_members, _ready_cleanup_keys,
                      _remember_pair, _remove_empty_map, _remove_owned, _retain_edited, _retry_cleanup,
                      _retry_cleanup_key, _valid_owned, retained_edits)
from .assignments import (_conflicting_owned_event, _create_assignment, _remove_raw)
from .overrides import (_create_override, _merged_order, _preflight_override, _proof_generation)


_RECONCILE_CURSOR = 0


class FeatureHandle:
    """One owner and its requests. ``release`` may safely be called repeatedly."""

    def __init__(self, owner_id, assignments, overrides):
        self.owner_id = owner_id
        self.assignments = tuple(assignments)
        self.overrides = tuple(overrides)
        self._owned = {}
        self._cancelled = set()
        self._overtakes = {}
        self._blocked = {}
        self._retry_after = {}
        self._retry_delay = {}
        self._released = False
        self.diagnostics = ()
        self._refreshes = 0

    def refresh(self, budget=None, *, manual=True):
        if self._released:
            return self.diagnostics
        requests = tuple(request for request in (*self.assignments, *self.overrides)
                         if request.request_id not in self._cancelled)
        if budget is not None and budget < len(requests):
            self.diagnostics = (KeymapDiagnostic(self.owner_id, '*', 'pending',
                                                 'feature_exceeds_reconcile_budget'),)
            return self.diagnostics
        diagnostics = []
        staged = []
        preflight_failed = False
        seen_requests = set()
        for request in requests:
            key = request.request_id
            cleanup_key = self.owner_id, key
            if cleanup_key in _PENDING_CLEANUP:
                _retry_cleanup_key(cleanup_key)
                if cleanup_key in _PENDING_CLEANUP:
                    diagnostics.append(_diagnostic(self, request, 'pending',
                                                   _PENDING_CLEANUP[cleanup_key][0][1]))
                else:
                    diagnostics.append(_diagnostic(self, request, 'released',
                                                   'cleanup_complete'))
                preflight_failed = True
                continue
            if not manual and time.monotonic() < self._retry_after.get(key, 0):
                diagnostics.append(_diagnostic(self, request, 'pending', 'retry_backoff'))
                preflight_failed = True
                continue
            if any(owned.owner_id == self.owner_id and owned.request_id == key
                   and _valid_owned(owned) for owned in _RETAINED_EDITED.values()):
                diagnostics.append(_diagnostic(self, request, 'unsupported',
                                               'user_edited_owned_item_retained'))
                preflight_failed = True
                continue
            semantic_key = _scope_event(request)
            if semantic_key in seen_requests:
                diagnostics.append(_diagnostic(self, request, 'unsupported',
                                               'conflicting_assignment'))
                preflight_failed = True
                continue
            seen_requests.add(semantic_key)
            prior = self._owned.get(key)
            if isinstance(request, KeymapAssignment) and not _assignment_dependency_ready(request):
                if prior is not None:
                    removal = _remove_owned(prior)
                    if removal not in _CLEANUP_RETRY_REASONS:
                        self._owned.pop(key, None)
                diagnostics.append(_diagnostic(self, request, 'pending', 'waiting_for_provider'))
                preflight_failed = True
                continue
            if prior is not None:
                if not _valid_owned(prior):
                    self._owned.pop(key, None)
                    try:
                        configs = get_window_manager().keyconfigs
                        current_config = next((config for role in ('addon', 'default', 'active')
                                               if (config := getattr(configs, role, None)) is not None
                                               and _pointer(config) == prior.config_pointer), None)
                        current_map = (next((map_ for map_ in _members(current_config.keymaps)
                                             if _pointer(map_) == prior.map_pointer), None)
                                       if current_config is not None else None)
                    except (AttributeError, ReferenceError, RuntimeError, TypeError):
                        current_map = None
                    if current_map is not None:
                        _remove_empty_map(current_config, current_map)
                        self._cancelled.add(key)
                        diagnostics.append(_diagnostic(self, request, 'released', 'user_removed_owned_item'))
                        continue
                    prior = None
                else:
                    try:
                        live = _live_owned_members(prior)
                        if live is None:
                            raise _Pending('stale_owned_reference')
                        live_map, live_item = live
                        current_snapshot = _snapshot(live_item, _scope(live_map).is_modal)
                    except _Pending:
                        diagnostics.append(_diagnostic(self, request, 'pending',
                                                       'owned_snapshot_unavailable'))
                        preflight_failed = True
                        continue
                    if current_snapshot != prior.snapshot:
                        _retain_edited(prior)
                        self._owned.pop(key, None)
                        self._cancelled.add(key)
                        diagnostics.append(_diagnostic(self, request, 'released',
                                                       'user_edited_owned_item_retained'))
                        continue
                if prior is not None and isinstance(request, KeymapOverride):
                    try:
                        proof = _preflight_override(request)
                        if not (_same(proof[0], prior.source_config) and _same(proof[1], prior.source_map)
                                and _same(proof[2], prior.source_item) and proof[3] == prior.source_snapshot):
                            raise _Pending('source_generation_changed')
                        _merged_order(request, prior, proof[2])
                    except _Pending as issue:
                        if issue.reason == 'merged_priority_unproved':
                            self._blocked[key] = _proof_generation(proof)
                        removal = _remove_owned(prior)
                        if removal not in _CLEANUP_RETRY_REASONS:
                            self._owned.pop(key, None)
                        else:
                            diagnostics.append(_diagnostic(self, request, 'pending',
                                                           removal))
                            preflight_failed = True
                            continue
                        diagnostics.append(_diagnostic(self, request, issue.status, issue.reason, issue.role, issue.capability))
                        preflight_failed = True
                        continue
                    later = ()
                    if request.capability == 'ordinary_tail':
                        source_items = _members(prior.map.keymap_items)
                        own_index = next((i for i, item in enumerate(source_items)
                                          if _same(item, prior.item)), -1)
                        later = source_items[own_index + 1:] if own_index >= 0 else ()
                    try:
                        relevant_later = any(_event(item) == request.selector.event
                                             and bool(item.active) for item in later)
                    except _Pending:
                        diagnostics.append(_diagnostic(self, request, 'pending',
                                                       'unreadable_later_provider'))
                        preflight_failed = True
                        continue
                    if relevant_later:
                        if self._overtakes.get(key, 0) >= 2:
                            diagnostics.append(_diagnostic(self, request, 'unsupported',
                                                           'provider_priority_conflict', 'addon'))
                            continue
                        attempts = self._overtakes.get(key, 0) + 1
                        self._overtakes[key] = attempts
                        removal = _remove_owned(prior)
                        if removal in _CLEANUP_RETRY_REASONS:
                            diagnostics.append(_diagnostic(self, request, 'pending',
                                                           removal))
                            preflight_failed = True
                            continue
                        self._owned.pop(key, None)
                        try:
                            replacement = _create_override(request, proof, self.owner_id)
                            replacement.overtakes = attempts
                            replacement.owner_id = self.owner_id
                            replacement.request_id = key
                            self._owned[key] = replacement
                            self._retry_after.pop(key, None)
                            self._retry_delay.pop(key, None)
                            _COUNTS['reinsertions'] += 1
                            diagnostics.append(_diagnostic(self, request, 'applied',
                                                           'owned_tail_reinserted', 'addon'))
                        except _Pending as issue:
                            self._backoff(key)
                            diagnostics.append(_diagnostic(self, request, issue.status, issue.reason,
                                                           issue.role, issue.capability))
                        continue
                    diagnostics.append(_diagnostic(self, request, 'applied', 'already_registered', request.selector.source_role))
                    continue
                elif prior is not None:
                    diagnostics.append(_diagnostic(self, request, 'applied', 'already_registered', 'addon'))
                    continue
            try:
                scope, event = _scope_event(request)
                if _conflicting_owned_event(self.owner_id, scope, event,
                                            getattr(request, 'dispatch_group', '')):
                    raise _Pending('conflicting_assignment', 'unsupported')
                if isinstance(request, KeymapOverride):
                    proof = _preflight_override(request)
                    blocked = self._blocked.get(key)
                    if blocked == _proof_generation(proof):
                        raise _Pending('merged_priority_unproved', role='user')
                    self._blocked.pop(key, None)
                    staged.append((request, proof))
                else:
                    if request.scope.is_tool is not None and request.scope.is_tool is not False:
                        raise _Pending('unproved_tool_scope', 'unsupported')
                    staged.append((request, None))
            except _Pending as issue:
                diagnostics.append(_diagnostic(self, request, issue.status, issue.reason, issue.role, issue.capability))
                preflight_failed = True
        if preflight_failed:
            diagnostics.extend(_diagnostic(self, request, 'pending', 'feature_preflight_incomplete')
                               for request, _ in staged)
            self._refreshes += 1
            self.diagnostics = tuple(diagnostics)
            return self.diagnostics
        created = []
        for request, proof in staged:
            try:
                owned = (_create_override(request, proof, self.owner_id) if proof
                         else _create_assignment(request, self.owner_id))
                owned.owner_id = self.owner_id
                owned.request_id = request.request_id
                self._owned[request.request_id] = owned
                self._retry_after.pop(request.request_id, None)
                self._retry_delay.pop(request.request_id, None)
                created.append((request, owned))
                diagnostics.append(_diagnostic(self, request, 'applied', 'structural_registration',
                                                request.selector.source_role if proof else 'addon'))
            except _Pending as issue:
                self._backoff(request.request_id)
                if proof is not None and issue.reason == 'merged_priority_unproved':
                    self._blocked[request.request_id] = _proof_generation(proof)
                diagnostics.append(_diagnostic(self, request, issue.status, issue.reason, issue.role, issue.capability))
                self._rollback_creation(created, staged, request, diagnostics)
                break
            except Exception:
                self._backoff(request.request_id)
                diagnostics.append(_diagnostic(self, request, 'unsupported', 'creation_or_setter_failed'))
                self._rollback_creation(created, staged, request, diagnostics)
                break
        self._refreshes += 1
        self.diagnostics = tuple(diagnostics)
        return self.diagnostics

    def _rollback_creation(self, created, staged, failed, diagnostics):
        """Report final transaction state, including unattempted and queued work."""
        outcomes = {}
        for request, owned in reversed(created):
            outcomes[request.request_id] = _remove_raw(owned)
            self._owned.pop(request.request_id, None)
        diagnostics[:] = [row for row in diagnostics if row.request_id not in outcomes]
        for request, _ in staged:
            if request.request_id in outcomes:
                outcome = outcomes[request.request_id]
                reason = outcome if outcome in _CLEANUP_RETRY_REASONS else 'feature_creation_rolled_back'
                diagnostics.append(_diagnostic(self, request, 'pending', reason))
            elif request.request_id != failed.request_id:
                diagnostics.append(_diagnostic(self, request, 'pending', 'feature_creation_not_attempted'))

    def _backoff(self, request_id):
        delay = min(2.0, self._retry_delay.get(request_id, 0.125) * 2)
        self._retry_delay[request_id] = delay
        self._retry_after[request_id] = time.monotonic() + delay

    def release(self):
        if self._released:
            return ()
        self._released = True
        results = []
        for request_id, owned in reversed(tuple(self._owned.items())):
            results.append((request_id, _remove_owned(owned)))
        self._owned.clear()
        _forget_handle_pairs(self)
        if _FEATURES.get(self.owner_id) is self:
            del _FEATURES[self.owner_id]
        return tuple(results)

    @property
    def owned_pairs(self):
        pairs = []
        for request_id, owned in self._owned.items():
            if _valid_owned(owned):
                _remember_pair(self, request_id, owned)
                pairs.append((owned.map, owned.item))
        return pairs

    @property
    def stats(self):
        return {'owned': len(self._owned), 'refreshes': self._refreshes,
                'pending': sum(d.status == 'pending' for d in self.diagnostics),
                'unsupported': sum(d.status == 'unsupported' for d in self.diagnostics)}


def register_feature(owner_id, assignments=(), overrides=()):
    assignments, overrides = tuple(assignments), tuple(overrides)
    ids = [request.request_id for request in (*assignments, *overrides)]
    if len(ids) > 16:
        raise ValueError('request_budget_exceeded')
    if not owner_id or any(not id_ for id_ in ids) or len(ids) != len(set(ids)):
        raise ValueError('owner and request IDs must be nonempty and unique')
    existing = _FEATURES.get(owner_id)
    if existing is not None:
        if existing.assignments != assignments or existing.overrides != overrides:
            raise ValueError('owner_id already registered with different requests')
        existing.refresh()
        return existing
    handle = FeatureHandle(owner_id, assignments, overrides)
    _FEATURES[owner_id] = handle
    handle.refresh()
    return handle


def reconcile(budget=16, *, max_requests=None, time_budget=0.004):
    """Round-robin whole features within a request and monotonic time budget."""
    global _RECONCILE_CURSOR
    remaining = max(0, budget if max_requests is None else max_requests)
    deadline = time.monotonic() + max(0.0, time_budget)
    cleanup = _ready_cleanup_keys()
    cleanup_count = min(remaining, len(cleanup))
    result = list(_retry_cleanup(limit=cleanup_count, keys=cleanup))
    remaining -= cleanup_count
    handles = tuple(_FEATURES.values())
    if not handles:
        return tuple(result)
    start = _RECONCILE_CURSOR % len(handles)
    visited = 0
    while visited < len(handles):
        if not remaining or time.monotonic() >= deadline:
            break
        handle = handles[(start + visited) % len(handles)]
        count = len(handle.assignments) + len(handle.overrides)
        if count > remaining:
            result.append(KeymapDiagnostic(handle.owner_id, '*', 'pending',
                                           'feature_exceeds_reconcile_budget'))
            visited += 1
            continue
        result.extend(handle.refresh(manual=False))
        _COUNTS['checked'] += count
        remaining -= count
        visited += 1
    _RECONCILE_CURSOR = (start + visited) % len(handles)
    for category in tuple(_BOUND_CATEGORIES):
        sync_category_pairs(category)
    return tuple(result)


def runtime_stats():
    owned = sum(len(handle._owned) for handle in _FEATURES.values())
    retained = len(retained_edits())
    pending = sum(len(records) for records in _PENDING_CLEANUP.values())
    tracked = {id(item) for handle in _FEATURES.values() for item in handle._owned.values()}
    tracked.update(id(item) for records in _PENDING_CLEANUP.values() for item, _ in records)
    tracked.update(id(item) for item in _RETAINED_EDITED.values())
    return {**_COUNTS, 'features': len(_FEATURES), 'owned': owned,
            'retained_edited': retained, 'pending_cleanup': pending,
            'tracked_resources': len(tracked)}


def runtime_diagnostics():
    """Immutable diagnostic snapshot for lifecycle and native receipts."""
    return (tuple(diagnostic for handle in tuple(_FEATURES.values())
                  for diagnostic in handle.diagnostics) +
            tuple(KeymapDiagnostic(owner_id, request_id, 'pending', records[0][1])
                  for (owner_id, request_id), records in _PENDING_CLEANUP.items()))


def release_all():
    results = tuple((owner, handle.release()) for owner, handle in tuple(_FEATURES.items()))
    _retry_cleanup(limit=16)
    for config, map_ in tuple(_CREATED_MAPS.values()):
        _remove_empty_map(config, map_)
    pending_maps = {(_pointer(owned.config), _pointer(owned.map))
                    for records in _PENDING_CLEANUP.values() for owned, _ in records}
    for key in tuple(_CREATED_MAPS):
        if key not in pending_maps:
            _CREATED_MAPS.pop(key, None)
    for category in tuple(_BOUND_CATEGORIES):
        sync_category_pairs(category)
    _BOUND_CATEGORIES.clear()
    return results


def release_owned_pairs(pairs):
    """Compatibility release of exact registered pairs; never search by operator."""
    for category, bound in tuple(_BOUND_CATEGORIES.items()):
        if bound is pairs:
            drain_legacy(category)
            pairs.clear()
            return
    removed = []
    for map_, item in reversed(tuple(pairs)):
        alias = _PAIR_ALIASES.get((id(map_), id(item)))
        if alias is None or alias[0] is not map_ or alias[1] is not item:
            continue
        handle, request_id = alias[2], alias[3]
        if _FEATURES.get(handle.owner_id) is not handle:
            continue
        handle._cancelled.add(request_id)
        owned = handle._owned.get(request_id)
        if owned is not None:
            outcome = _remove_owned(owned)
            if outcome not in _CLEANUP_RETRY_REASONS:
                handle._owned.pop(request_id, None)
            removed.append((handle.owner_id, request_id, outcome))
        else:
            removed.append((handle.owner_id, request_id, 'cancelled_pending'))
    pairs.clear()
    return tuple(removed)


def owned_pairs_for_map(map_):
    return [pair for handle in _FEATURES.values() for pair in handle.owned_pairs
            if _same(pair[0], map_)]


def owned_request_for_merged_item(map_, item):
    """Identify one unchanged merged row for navigation to its owning feature.

    A merged item's ID is not an add-on ownership token. Require a unique
    snapshot plus the original live source before returning a request ID.
    """
    try:
        if (not _contains(_config('user').keymaps, map_)
                or not _contains(map_.keymap_items, item)
                or item.is_user_modified or item.is_user_defined):
            return None
        scope = _scope(map_)
        snapshot = _snapshot(item, scope.is_modal)
        candidates = [candidate for candidate in map_.keymap_items
                      if _event(candidate) == snapshot[0]
                      and _snapshot(candidate, scope.is_modal) == snapshot]
        if len(candidates) != 1:
            return None
        matches = [(handle.owner_id, request_id)
                   for handle in _FEATURES.values() for request_id, owned in handle._owned.items()
                   if owned.snapshot == snapshot and _scope(owned.map) == scope
                   and _valid_owned(owned) and _snapshot(owned.item, scope.is_modal) == snapshot]
        return matches[0] if len(matches) == 1 else None
    except (_Pending, AttributeError, ReferenceError, RuntimeError, ValueError):
        return None


def bind_category_pairs(category, pairs):
    """Bind the category's actual mutable list before its register loop."""
    _BOUND_CATEGORIES[category] = pairs
    sync_category_pairs(category)


def sync_category_pairs(category):
    pairs = _BOUND_CATEGORIES.get(category)
    if pairs is None:
        return
    pairs[:] = [pair for owner_id, handle in _FEATURES.items()
                if owner_id.startswith('legacy:' + category + ':')
                for pair in handle.owned_pairs]


def drain_legacy(category):
    results = []
    for owner_id, handle in tuple(_FEATURES.items()):
        if owner_id.startswith('legacy:' + category + ':'):
            results.append((owner_id, handle.release()))
    sync_category_pairs(category)
    return tuple(results)
