import ctypes
import unittest
from unittest import mock

from remapper import keys as k
from remapper import send_input


class SendInputTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(send_input, "user32")
        self.user32 = patcher.start()
        self.addCleanup(patcher.stop)
        self.user32.MapVirtualKeyW.return_value = 7
        self.sent = []

        def capture(count, array, size):
            self.sent.append([(i.u.ki.wVk, i.u.ki.dwFlags, i.u.ki.dwExtraInfo) for i in array])
            return count

        self.user32.SendInput.side_effect = capture

    def test_struct_size_matches_win32(self):
        self.assertEqual(40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28,
                         ctypes.sizeof(send_input.INPUT))

    def test_tap_presses_in_order_and_releases_in_reverse(self):
        send_input.tap(k.VK_LWIN, k.VK_H)
        self.assertEqual([(k.VK_LWIN, 1, 0), (k.VK_H, 0, 0), (k.VK_H, 2, 0), (k.VK_LWIN, 3, 0)],
                         self.sent[0])

    def test_tap_without_restores_the_same_side(self):
        send_input.tap_without({k.VK_RCONTROL}, k.VK_RETURN)
        events = [(vk, bool(flags & 2)) for vk, flags, _ in self.sent[0]]
        self.assertEqual([(k.VK_RCONTROL, True), (k.VK_RETURN, False), (k.VK_RETURN, True),
                          (k.VK_RCONTROL, False)], events)

    def test_extra_info_is_attached(self):
        send_input.send([(k.VK_C, False)], extra_info=5)
        self.assertEqual(5, self.sent[0][0][2])

    def test_partial_send_is_logged(self):
        self.user32.SendInput.side_effect = None
        self.user32.SendInput.return_value = 0
        with mock.patch.object(send_input.logger, "warning") as warning:
            send_input.tap(k.VK_C)
        warning.assert_called_once()

    def test_is_down_reads_high_bit(self):
        self.user32.GetAsyncKeyState.side_effect = [-32768, 1]
        self.assertTrue(send_input.is_down(k.VK_C))
        self.assertFalse(send_input.is_down(k.VK_C))
