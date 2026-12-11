"""Unreal Engine bridge: remote execution, send (import) and rename."""


def register():
    from ...pipeline.export import senders
    from ...pipeline.export.export_settings import Engine
    from . import send_unreal
    senders.register_sender(Engine.UNREAL, send_unreal.trigger_unreal_import)


def unregister():
    from ...pipeline.export import senders
    from ...pipeline.export.export_settings import Engine
    from . import send_unreal
    senders.unregister_sender(Engine.UNREAL, send_unreal.trigger_unreal_import)
