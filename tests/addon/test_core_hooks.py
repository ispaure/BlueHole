"""Registration rollback, update guards, export callbacks and engine senders."""

from support.stages import TestStage

TEST_STAGE = TestStage.REGRESSION

import unittest

from support.addon_loader import install


class Module:
    def __init__(self, name, log, *, register_error=None, unregister_error=None):
        self.__name__ = name
        self.log, self.register_error, self.unregister_error = log, register_error, unregister_error

    def register(self):
        self.log.append(('register', self.__name__))
        if self.register_error:
            raise self.register_error

    def unregister(self):
        self.log.append(('unregister', self.__name__))
        if self.unregister_error:
            raise self.unregister_error


class CoreHookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load = install(cls, '_bluehole_core_hooks')
        cls.registration = load('core.registration')
        cls.events = load('core.events')
        cls.senders = load('pipeline.export.senders')
        cls.Engine = load('pipeline.export.export_settings').Engine

    def tearDown(self):
        self.events.UPDATE_GUARDS.clear()
        self.events.EXPORT_BEGIN_CALLBACKS.clear()
        self.events.EXPORT_END_CALLBACKS.clear()
        for engine in self.Engine:
            self.senders.unregister_sender(engine)

    # ------------------------------------------------------------------------------------------------------------------
    # core.registration

    def test_registrar_registers_in_order_and_unregisters_in_reverse(self):
        log = []
        register, unregister = self.registration.module_registrar('Test', [Module(n, log) for n in 'abc'])
        register()
        unregister()
        self.assertEqual(log, [('register', 'a'), ('register', 'b'), ('register', 'c'),
                               ('unregister', 'c'), ('unregister', 'b'), ('unregister', 'a')])

    def test_failed_registration_rolls_back_only_what_succeeded(self):
        log = []
        modules = [Module('a', log), Module('b', log), Module('c', log, register_error=RuntimeError('boom')),
                   Module('d', log)]
        register, _ = self.registration.module_registrar('Test', modules)
        with self.assertRaisesRegex(RuntimeError, 'boom'):
            register()
        self.assertEqual(log, [('register', 'a'), ('register', 'b'), ('register', 'c'),
                               ('unregister', 'b'), ('unregister', 'a')])

    def test_unregister_attempts_every_module_and_reraises_the_first_error(self):
        log = []
        first, second = ValueError('first'), KeyError('second')
        modules = [Module('a', log, unregister_error=second), Module('b', log), Module('c', log, unregister_error=first)]
        _, unregister = self.registration.module_registrar('Test', modules)
        with self.assertRaises(ValueError) as raised:
            unregister()
        self.assertIs(raised.exception, first)
        self.assertEqual(log, [('unregister', 'c'), ('unregister', 'b'), ('unregister', 'a')])

    # ------------------------------------------------------------------------------------------------------------------
    # core.events

    def test_update_guard_objection_blocks_and_registration_is_idempotent(self):
        calls = []
        def guard():
            calls.append('guard')
            raise ValueError('Save your keymap draft first')
        self.events.register_update_guard(guard)
        self.events.register_update_guard(guard)
        with self.assertRaisesRegex(ValueError, 'keymap draft'):
            self.events.check_update_guards()
        self.assertEqual(calls, ['guard'])
        self.events.unregister_update_guard(guard)
        self.events.check_update_guards()
        self.events.unregister_update_guard(guard)  # Removing twice is harmless.

    def test_failing_export_callback_does_not_stop_the_others(self):
        received = []
        def broken(*_):
            raise RuntimeError('external add-on bug')
        self.events.register_export_begin_callback(broken)
        self.events.register_export_begin_callback(lambda: received.append('begin'))
        self.events.register_export_end_callback(broken)
        self.events.register_export_end_callback(lambda success: received.append(('end', success)))
        self.events.emit_export_begin()
        self.events.emit_export_end(True)
        self.assertEqual(received, ['begin', ('end', True)])

    def test_unregister_releases_every_listener_and_guard(self):
        self.events.register_update_guard(lambda: None)
        self.events.register_export_begin_callback(lambda: None)
        self.events.register_export_end_callback(lambda success: None)
        self.events.unregister()
        self.assertEqual((self.events.UPDATE_GUARDS, self.events.EXPORT_BEGIN_CALLBACKS,
                          self.events.EXPORT_END_CALLBACKS), ([], [], []))

    # ------------------------------------------------------------------------------------------------------------------
    # pipeline.export.senders

    def test_engines_without_a_sender_are_export_only(self):
        for engine in self.Engine:
            self.assertIsNone(self.senders.sender_for(engine))

    def test_unregister_leaves_a_newer_sender_in_place(self):
        old, new = (lambda path: True), (lambda path: True)
        self.senders.register_sender(self.Engine.UNREAL, old)
        self.senders.register_sender(self.Engine.UNREAL, new)
        self.senders.unregister_sender(self.Engine.UNREAL, old)
        self.assertIs(self.senders.sender_for(self.Engine.UNREAL), new)
        self.senders.unregister_sender(self.Engine.UNREAL, new)
        self.assertIsNone(self.senders.sender_for(self.Engine.UNREAL))


if __name__ == '__main__':
    unittest.main()
