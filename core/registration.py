"""Registration helpers shared by Blue Hole's packages."""

from ..Lib.commonUtils.runtime.diagnostics import log, Severity


def _label(module) -> str:
    return getattr(module, 'TOOL_NAME', module.__name__.rsplit('.', 1)[-1])


def module_registrar(tool_name, modules, *, severity=Severity.DEBUG):
    """
    Return ``register`` and ``unregister`` functions for an ordered group of modules.

    Modules register in order and unregister in reverse.  A failed registration
    unregisters the modules that already succeeded before re-raising, and
    unregistration continues past a failing module, re-raising the first error
    once every module has been attempted.
    """
    modules = tuple(modules)

    def register():
        log(severity, tool_name, f'=== Registering {tool_name} ===')
        registered = []
        try:
            for module in modules:
                module.register()
                registered.append(module)
                log(Severity.DEBUG, tool_name, f'Registered: {_label(module)}')
        except Exception:
            for module in reversed(registered):
                try:
                    module.unregister()
                except Exception as exc:
                    log(Severity.ERROR, tool_name, f'Rollback of {_label(module)} failed: {type(exc).__name__}: {exc}')
            raise
        log(severity, tool_name, 'Registration complete')

    def unregister():
        log(severity, tool_name, f'=== Unregistering {tool_name} ===')
        first_error = None
        for module in reversed(modules):
            try:
                module.unregister()
                log(Severity.DEBUG, tool_name, f'Unregistered: {_label(module)}')
            except Exception as exc:
                log(Severity.ERROR, tool_name, f'Unregistering {_label(module)} failed: {type(exc).__name__}: {exc}')
                first_error = first_error or exc
        if first_error is not None:
            raise first_error
        log(severity, tool_name, 'Unregistration complete')

    return register, unregister
