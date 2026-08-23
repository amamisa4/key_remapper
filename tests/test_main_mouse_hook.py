import ctypes
import unittest
from unittest import mock

import main
from mouse_gestures import WM_LBUTTONDOWN, WM_MBUTTONDOWN, WM_RBUTTONDOWN


class MainMouseHookTests(unittest.TestCase):
    def setUp(self):
        main.paused = False
        main.mouse_gestures.reset()

    @staticmethod
    def _event(message: int) -> int:
        mouse = main.MSLLHOOKSTRUCT()
        mouse.flags = 0
        return main.mouse_hook_proc(0, message, ctypes.pointer(mouse))

    @mock.patch.object(main.key_logger, "info")
    @mock.patch.object(main, "send_keys")
    def test_middle_left_sends_switch_left_shortcut(self, send_keys, _log):
        self.assertEqual(1, self._event(WM_MBUTTONDOWN))
        self.assertEqual(1, self._event(WM_LBUTTONDOWN))
        send_keys.assert_called_once_with(
            (main.VK_LCONTROL, False), (main.VK_LWIN, False), (main.VK_LEFT, False),
            (main.VK_LEFT, True), (main.VK_LWIN, True), (main.VK_LCONTROL, True),
        )

    @mock.patch.object(main.key_logger, "info")
    @mock.patch.object(main, "send_keys")
    def test_middle_right_sends_switch_right_shortcut(self, send_keys, _log):
        self.assertEqual(1, self._event(WM_MBUTTONDOWN))
        self.assertEqual(1, self._event(WM_RBUTTONDOWN))
        send_keys.assert_called_once_with(
            (main.VK_LCONTROL, False), (main.VK_LWIN, False), (main.VK_RIGHT, False),
            (main.VK_RIGHT, True), (main.VK_LWIN, True), (main.VK_LCONTROL, True),
        )


if __name__ == "__main__":
    unittest.main()
