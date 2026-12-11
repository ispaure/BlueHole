"""Unreal Python remote execution client, vendored from Epic Games' Send to Unreal 1.6.1.

Only ``remote_execution.py`` is used by Blue Hole. It is Epic's code under the MIT
License (``LICENSE.md``) with the Blue Hole changes listed in ``README.md``; the rest
of Send to Unreal is not shipped.
"""

from . import remote_execution

__all__ = ['remote_execution']
