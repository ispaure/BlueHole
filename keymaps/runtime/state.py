"""
Shared runtime state: the registries every runtime module reads and mutates.

Containers here are mutated in place and never rebound, so each module can import them by name.
"""


class _Pending(Exception):
    def __init__(self, reason, status='pending', role='', capability=''):
        self.reason = reason
        self.status = status
        self.role = role
        self.capability = capability


_FEATURES = {}
_BOUND_CATEGORIES = {}
_CREATED_MAPS = {}
_RETAINED_EDITED = {}
_PAIR_ALIASES = {}
_PENDING_CLEANUP = {}
_UNREADABLE_CLEANUP_REASONS = frozenset(('owned_snapshot_unavailable', 'owned_operator_unavailable'))
_CLEANUP_RETRY_REASONS = _UNREADABLE_CLEANUP_REASONS | {'owned_remove_failed'}
_PROVIDER_REF_IDS = {}
_COUNTS = {'checked': 0, 'created': 0, 'removed': 0, 'reinsertions': 0}
