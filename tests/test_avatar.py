import queue
import unittest
from unittest.mock import Mock, patch

import src.avatar as avatar


class AvatarLifecycleTests(unittest.TestCase):

    def setUp(self):
        self.original_process = avatar._avatar_process
        self.original_command_queue = avatar._command_queue
        self.original_status_queue = avatar._status_queue

        avatar._avatar_process = None
        avatar._command_queue = None
        avatar._status_queue = None

        self.addCleanup(
            setattr, avatar, "_avatar_process", self.original_process
        )
        self.addCleanup(
            setattr, avatar, "_command_queue", self.original_command_queue
        )
        self.addCleanup(
            setattr, avatar, "_status_queue", self.original_status_queue
        )

    def configure_startup(
        self,
        process,
        ready=True,
        status_error=None
    ):
        command_queue = Mock()
        status_queue = Mock()
        ready_event = Mock()

        ready_event.wait.return_value = ready

        if status_error is None:
            status_queue.get_nowait.side_effect = queue.Empty
        else:
            status_queue.get_nowait.return_value = (
                "error",
                status_error
            )

        context = Mock()
        context.Queue.side_effect = [
            command_queue,
            status_queue
        ]
        context.Event.return_value = ready_event
        context.Process.return_value = process

        context_patch = patch(
            "src.avatar.multiprocessing.get_context",
            return_value=context
        )
        context_patch.start()
        self.addCleanup(context_patch.stop)

        return (
            context,
            command_queue,
            status_queue,
            ready_event
        )

    def assert_avatar_state_reset(self):
        self.assertIsNone(avatar._avatar_process)
        self.assertIsNone(avatar._command_queue)
        self.assertIsNone(avatar._status_queue)

    def test_successful_startup(self):
        process = Mock()
        process.is_alive.return_value = True

        (
            context,
            command_queue,
            status_queue,
            ready_event
        ) = self.configure_startup(process)

        result = avatar.start_avatar()

        self.assertTrue(result)
        process.start.assert_called_once()
        ready_event.wait.assert_called_once_with(timeout=15)

        context.Process.assert_called_once_with(
            target=avatar._avatar_process_main,
            args=(
                command_queue,
                status_queue,
                ready_event
            ),
            name="AIAvatar",
            daemon=True
        )

        self.assertIs(avatar._avatar_process, process)
        self.assertIs(avatar._command_queue, command_queue)

    def test_repeated_startup_does_not_create_another_process(self):
        process = Mock()
        process.is_alive.return_value = True
        avatar._avatar_process = process

        with patch(
            "src.avatar.multiprocessing.get_context"
        ) as get_context:
            result = avatar.start_avatar()

        self.assertTrue(result)
        get_context.assert_not_called()
        process.start.assert_not_called()

    def test_process_start_failure_returns_false(self):
        process = Mock()
        process.start.side_effect = RuntimeError(
            "Process could not start"
        )

        _, _, _, ready_event = self.configure_startup(process)

        result = avatar.start_avatar()

        self.assertFalse(result)
        self.assert_avatar_state_reset()
        ready_event.wait.assert_not_called()

    def test_startup_can_retry_after_process_start_failure(self):
        failed_process = Mock()
        failed_process.start.side_effect = RuntimeError(
            "Process could not start"
        )

        successful_process = Mock()
        successful_process.is_alive.return_value = True

        (
            context,
            command_queue,
            status_queue,
            ready_event
        ) = self.configure_startup(failed_process)

        retry_command_queue = Mock()
        retry_status_queue = Mock()
        retry_status_queue.get_nowait.side_effect = queue.Empty

        retry_ready_event = Mock()
        retry_ready_event.wait.return_value = True

        context.Process.side_effect = [
            failed_process,
            successful_process
        ]
        context.Queue.side_effect = [
            command_queue,
            status_queue,
            retry_command_queue,
            retry_status_queue
        ]
        context.Event.side_effect = [
            ready_event,
            retry_ready_event
        ]

        self.assertFalse(avatar.start_avatar())
        self.assert_avatar_state_reset()

        self.assertTrue(avatar.start_avatar())

        self.assertEqual(context.Process.call_count, 2)
        self.assertIs(avatar._avatar_process, successful_process)
        self.assertIs(avatar._command_queue, retry_command_queue)

    def test_startup_timeout_terminates_process(self):
        process = Mock()
        process.is_alive.return_value = True

        _, _, _, ready_event = self.configure_startup(
            process,
            ready=False
        )

        result = avatar.start_avatar()

        self.assertFalse(result)
        self.assert_avatar_state_reset()
        ready_event.wait.assert_called_once_with(timeout=15)
        process.terminate.assert_called_once()
        process.join.assert_called_once_with(timeout=3)

    def test_startup_error_returns_false(self):
        process = Mock()
        process.is_alive.return_value = True

        _, _, _, ready_event = self.configure_startup(
            process,
            status_error="Qt initialization failed"
        )

        result = avatar.start_avatar()

        self.assertFalse(result)
        self.assert_avatar_state_reset()
        ready_event.wait.assert_called_once_with(timeout=15)

    def test_exited_process_during_startup_returns_false(self):
        process = Mock()
        process.is_alive.return_value = False

        self.configure_startup(process)

        result = avatar.start_avatar()

        self.assertFalse(result)
        self.assert_avatar_state_reset()

    def test_set_speaking_sends_boolean_commands(self):
        process = Mock()
        process.is_alive.return_value = True
        command_queue = Mock()

        avatar._avatar_process = process
        avatar._command_queue = command_queue

        avatar.set_speaking(True)
        avatar.set_speaking(False)

        self.assertEqual(
            command_queue.put.call_args_list,
            [
                unittest.mock.call(("speak", True)),
                unittest.mock.call(("speak", False))
            ]
        )

    def test_set_speaking_ignores_stopped_process(self):
        process = Mock()
        process.is_alive.return_value = False
        command_queue = Mock()

        avatar._avatar_process = process
        avatar._command_queue = command_queue

        avatar.set_speaking(True)

        command_queue.put.assert_not_called()

    def test_stop_avatar_shuts_down_gracefully(self):
        process = Mock()
        process.is_alive.side_effect = [True, False]
        command_queue = Mock()

        avatar._avatar_process = process
        avatar._command_queue = command_queue

        avatar.stop_avatar()

        command_queue.put.assert_called_once_with(
            ("stop", None)
        )
        process.join.assert_called_once_with(timeout=3)
        process.terminate.assert_not_called()
        self.assertIsNone(avatar._avatar_process)

    def test_stop_avatar_terminates_unresponsive_process(self):
        process = Mock()
        process.is_alive.side_effect = [True, True, False]
        command_queue = Mock()

        avatar._avatar_process = process
        avatar._command_queue = command_queue

        avatar.stop_avatar()

        command_queue.put.assert_called_once_with(
            ("stop", None)
        )
        process.terminate.assert_called_once()
        process.join.assert_has_calls([
            unittest.mock.call(timeout=3),
            unittest.mock.call(timeout=2)
        ])
        self.assertIsNone(avatar._avatar_process)

    def test_stop_avatar_handles_already_stopped_process(self):
        process = Mock()
        process.is_alive.return_value = False
        command_queue = Mock()

        avatar._avatar_process = process
        avatar._command_queue = command_queue

        avatar.stop_avatar()

        command_queue.put.assert_not_called()
        process.terminate.assert_not_called()
        self.assertIsNone(avatar._avatar_process)


if __name__ == "__main__":
    unittest.main()