"""
Engine send targets for exported containers.

The export pipeline does not know how to deliver a file to a game engine.  An
integration registers a sender for its engine when Blue Hole registers, and
``ContainerGroup.export_proc(send=True)`` calls the sender for the export's
engine after each successful container export.  Engines without a registered
sender (Unity and Godot export straight into the project) are export-only.
"""

from typing import Callable, Dict, Optional

from .export_settings import Engine

Sender = Callable[[str], bool]

_senders: Dict[Engine, Sender] = {}


def register_sender(engine: Engine, sender: Sender) -> None:
    """Deliver exported files for ``engine`` with ``sender(path) -> success``."""
    _senders[engine] = sender


def unregister_sender(engine: Engine, sender: Optional[Sender] = None) -> None:
    """Remove the sender for ``engine``; with ``sender`` given, only if it is still the registered one."""
    if sender is None or _senders.get(engine) is sender:
        _senders.pop(engine, None)


def sender_for(engine: Engine) -> Optional[Sender]:
    return _senders.get(engine)
