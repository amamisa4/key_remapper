import ctypes
import unittest
from unittest import mock

from remapper import hooks, test_mode, winapi


class HookProcTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(hooks, "user32")
        self.user32 = patcher.start()
        self.addCleanup(patcher.stop)
        self.user32.CallNextHookEx.return_value = 123
        self.pause = hooks.Pause()
        self.remapper = mock.Mock(held=set())
        self.remapper.handle.return_value = True

    def call(self, proc, event, message=winapi.WM_KEYDOWN, code=0):
        return proc(code, message, ctypes.addressof(event))

    def test_keyboard_event_is_forwarded_and_swallowed(self):
        proc = hooks.keyboard_proc(self.remapper, self.pause)
        event = winapi.KBDLLHOOKSTRUCT(vkCode=0x51)
        self.assertEqual(1, self.call(proc, event))
        self.call(proc, event, winapi.WM_KEYUP)
        self.assertEqual([mock.call(0x51, True), mock.call(0x51, False)],
                         self.remapper.handle.call_args_list)

    def test_injected_keys_are_ignored_unless_marked_in_test_mode(self):
        proc = hooks.keyboard_proc(self.remapper, self.pause)
        event = winapi.KBDLLHOOKSTRUCT(flags=hooks.LLKHF_INJECTED,
                                       dwExtraInfo=test_mode.TEST_INPUT_MAGIC)
        with mock.patch.dict("os.environ", {test_mode.ENV_NAME: ""}):
            self.assertEqual(123, self.call(proc, event))
        with mock.patch.dict("os.environ", {test_mode.ENV_NAME: "1"}):
            self.assertEqual(1, self.call(proc, event))

    def test_pause_and_negative_code_pass_through(self):
        proc = hooks.keyboard_proc(self.remapper, self.pause)
        event = winapi.KBDLLHOOKSTRUCT()
        self.assertEqual(123, self.call(proc, event, code=-1))
        self.pause.active = True
        self.assertEqual(123, self.call(proc, event))
        self.remapper.handle.assert_not_called()

    def test_exception_passes_input_through(self):
        self.remapper.handle.side_effect = RuntimeError
        proc = hooks.keyboard_proc(self.remapper, self.pause)
        with mock.patch.object(hooks.logger, "exception") as log:
            self.assertEqual(123, self.call(proc, winapi.KBDLLHOOKSTRUCT()))
        log.assert_called_once()

    def test_injected_mouse_events_are_ignored(self):
        proc = hooks.mouse_proc(self.remapper, self.pause)
        self.assertEqual(1, self.call(proc, winapi.MSLLHOOKSTRUCT()))
        self.assertEqual(123, self.call(proc, winapi.MSLLHOOKSTRUCT(flags=hooks.LLMHF_INJECTED)))


class HookThreadTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(hooks, "user32")
        self.user32 = patcher.start()
        self.addCleanup(patcher.stop)

    def test_installs_runs_loop_and_unhooks(self):
        self.user32.SetWindowsHookExW.return_value = 11
        self.user32.GetMessageW.side_effect = [1, 0]
        thread = hooks.HookThread([(winapi.WH_KEYBOARD_LL, None)])
        thread.start()
        thread.stop()
        self.user32.DispatchMessageW.assert_called_once()
        self.user32.UnhookWindowsHookEx.assert_called_once_with(11)
        self.user32.PostThreadMessageW.assert_called_once()

    def test_failure_unhooks_installed_hooks_and_raises(self):
        self.user32.SetWindowsHookExW.side_effect = [11, None]
        thread = hooks.HookThread([(13, None), (14, None)])
        with self.assertRaises(OSError):
            thread.start()
        thread._thread.join(5)
        self.user32.UnhookWindowsHookEx.assert_called_once_with(11)
