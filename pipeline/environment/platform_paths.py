"""
Per-platform path settings.

Environment paths are stored as one preference per desktop platform, named
``<base>`` (Windows), ``<base>_mac`` and ``<base>_linux``, optionally followed by
``_alternate`` for a fallback location.  These names are persisted in
``userpref.blend`` and in ``env_variables.ini``, so they stay as they are; this
module is the one place that knows how to pick the current platform's field.
"""

from ...Lib.commonUtils.runtime.platform import OS, get_os

SUFFIXES = {OS.WIN: '', OS.MAC: '_mac', OS.LINUX: '_linux'}


def field_name(base: str, platform: OS = None, *, alternate: bool = False) -> str:
    """Return the preference name holding ``base`` for ``platform`` (default: the running platform)."""
    platform = get_os() if platform is None else platform
    if platform not in SUFFIXES:
        raise RuntimeError(f'Unsupported OS for path settings: {platform}')
    return base + SUFFIXES[platform] + ('_alternate' if alternate else '')


def value(group, base: str, platform: OS = None, *, alternate: bool = False) -> str:
    """Read the ``base`` path for ``platform`` from a preference group such as ``prefs().bridge``."""
    return getattr(group, field_name(base, platform, alternate=alternate))


def candidates(group, base: str, platform: OS = None) -> list:
    """Return the primary and alternate ``base`` paths for ``platform``, in priority order."""
    return [value(group, base, platform), value(group, base, platform, alternate=True)]


def any_platform_values(group, base: str, *, alternate: bool = False) -> list:
    """Return the ``base`` path configured for every platform (primary, then alternate when requested)."""
    names = [field_name(base, platform) for platform in SUFFIXES]
    if alternate:
        names += [field_name(base, platform, alternate=True) for platform in SUFFIXES]
    return [getattr(group, name) for name in names]
