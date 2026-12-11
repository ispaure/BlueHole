"""Blue Hole's patches to Epic's remote execution client and the Unreal bridge glue."""

from support.stages import TestStage

TEST_STAGE = TestStage.REGRESSION

import json
import socket
from types import SimpleNamespace
import unittest

from support.addon_loader import install

LOCAL, REMOTE = 'local-node', 'unreal-node'


class FakeSocket:
    """A TCP socket whose recv() hands back pre-split chunks, then a timeout or EOF."""

    def __init__(self, chunks, end=None):
        self.chunks, self.end, self.sent = list(chunks), end, []

    def recv(self, size):
        if self.chunks:
            chunk = self.chunks.pop(0)
            assert len(chunk) <= size
            return chunk
        if self.end is not None:
            raise self.end
        return b''

    def sendall(self, data):
        self.sent.append(data)


def chunked(data, size):
    return [data[index:index + size] for index in range(0, len(data), size)]


def send_to_unreal(path):
    return True


class UnrealBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prefs = SimpleNamespace(bridge=SimpleNamespace(
            ue_enable_exec_code_override=False, ue_op_exec_code_override='',
            ue_remote_exec_multicast_group_endpoint_address='239.0.0.9',
            ue_remote_exec_multicast_group_endpoint_port=7000,
            ue_remote_exec_multicast_bind_address='10.0.0.2',
            ue_remote_exec_command_endpoint_address='10.0.0.2',
            ue_remote_exec_command_endpoint_port=7001))
        load = install(cls, '_bluehole_unreal_bridge', {
            'core.prefs': dict(prefs=lambda: cls.prefs),
            'integrations.unreal.overrides.ue_exec_code_override':
                dict(run_unreal_python_commands_override=lambda commands: True),
            'integrations.unreal.send_unreal': dict(trigger_unreal_import=send_to_unreal),
        })
        cls.remote = load('Lib.unreal_remote_execution.remote_execution')
        cls.communicate = load('integrations.unreal.communicate_unreal')
        cls.unreal = load('integrations.unreal')
        cls.senders = load('pipeline.export.senders')
        cls.Engine = load('pipeline.export.export_settings').Engine

    def connection(self, chunks, end=None):
        connection = self.remote._RemoteExecutionCommandConnection(self.remote.RemoteExecutionConfig(), LOCAL, REMOTE)
        connection._command_channel_socket = FakeSocket(chunks, end)
        return connection

    def result_bytes(self, output, type_=None):
        message = self.remote._RemoteExecutionMessage(type_ or self.remote._TYPE_COMMAND_RESULT, REMOTE, LOCAL,
                                                      dict(success=True, result='None', output=output))
        return message.to_json_bytes()

    # ------------------------------------------------------------------------------------------------------------------
    # Lib/unreal_remote_execution (vendored from Epic's Send to Unreal, with Blue Hole patches)

    def test_large_response_split_across_tcp_reads_is_reassembled(self):
        output = [dict(type='Info', output='x' * 9000)]
        data = self.result_bytes(output)
        for size in (4096, 7):
            with self.subTest(chunk=size):
                result = self.connection(chunked(data, size))._receive_message(self.remote._TYPE_COMMAND_RESULT)
                self.assertEqual(result.data['output'], output)

    def test_multibyte_text_split_mid_character_is_reassembled(self):
        output = [dict(type='Info', output='Résumé 東京 ' * 400)]
        data = self.result_bytes(output)
        split = data.index('東'.encode()) + 1  # Cut inside a three-byte character.
        chunks = chunked(data[:split], 4096) + chunked(data[split:], 4096)
        result = self.connection(chunks)._receive_message(self.remote._TYPE_COMMAND_RESULT)
        self.assertEqual(result.data['output'], output)

    def test_timeout_and_dropped_connection_raise_clear_errors(self):
        partial = chunked(self.result_bytes([]), 10)[:3]
        with self.assertRaisesRegex(RuntimeError, 'Timed out waiting'):
            self.connection(partial, socket.timeout())._receive_message(self.remote._TYPE_COMMAND_RESULT)
        with self.assertRaisesRegex(RuntimeError, 'closed the command connection'):
            self.connection(partial)._receive_message(self.remote._TYPE_COMMAND_RESULT)

    def test_unexpected_or_misaddressed_responses_are_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'unexpected response type'):
            self.connection([self.result_bytes([], self.remote._TYPE_PONG)])._receive_message(
                self.remote._TYPE_COMMAND_RESULT)
        stray = self.remote._RemoteExecutionMessage(self.remote._TYPE_COMMAND_RESULT, REMOTE, 'someone-else',
                                                    dict(success=True)).to_json_bytes()
        with self.assertRaisesRegex(RuntimeError, 'receive filter'):
            self.connection([stray])._receive_message(self.remote._TYPE_COMMAND_RESULT)

    def test_run_command_sends_one_addressed_command(self):
        connection = self.connection([self.result_bytes([])])
        self.assertTrue(connection.run_command('print(1)', True, self.remote.MODE_EXEC_FILE)['success'])
        sent = json.loads(b''.join(connection._command_channel_socket.sent))
        self.assertEqual((sent['type'], sent['source'], sent['dest'], sent['data']['command']),
                         (self.remote._TYPE_COMMAND, LOCAL, REMOTE, 'print(1)'))

    def test_default_config_keeps_epic_endpoints_and_is_not_shared(self):
        first, second = self.remote.RemoteExecutionConfig(), self.remote.RemoteExecutionConfig()
        self.assertEqual(first.multicast_group_endpoint, ('239.0.0.1', 6766))
        self.assertEqual(first.multicast_bind_address, '0.0.0.0')
        self.assertEqual(first.command_endpoint, ('127.0.0.1', 6776))
        self.assertIsNot(first, second)
        self.assertIsNone(self.remote.RemoteExecution()._broadcast_connection)

    # ------------------------------------------------------------------------------------------------------------------
    # integrations.unreal

    def test_remote_execution_uses_the_active_environment_endpoints(self):
        config = self.communicate._remote_execution()._config
        self.assertEqual(config.multicast_group_endpoint, ('239.0.0.9', 7000))
        self.assertEqual(config.multicast_bind_address, '10.0.0.2')
        self.assertEqual(config.command_endpoint, ('10.0.0.2', 7001))

    def test_bridge_registration_installs_and_removes_the_unreal_sender(self):
        self.addCleanup(self.senders.unregister_sender, self.Engine.UNREAL)
        self.unreal.register()
        self.assertIs(self.senders.sender_for(self.Engine.UNREAL), send_to_unreal)
        self.assertIsNone(self.senders.sender_for(self.Engine.UNITY))
        self.unreal.unregister()
        self.assertIsNone(self.senders.sender_for(self.Engine.UNREAL))


if __name__ == '__main__':
    unittest.main()
