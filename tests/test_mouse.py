import unittest
from unittest import mock

from remapper import mouse


class MouseRemapperTests(unittest.TestCase):
    def setUp(self):
        self.posted = []
        self.remapper = mouse.MouseRemapper(self.posted.append)
        patcher = mock.patch.object(mouse.send_input, "is_down", return_value=True)
        self.middle = patcher.start()
        self.addCleanup(patcher.stop)

    def test_middle_plus_click_switches_and_swallows_both_edges(self):
        for down, up, step in ((mouse.WM_LBUTTONDOWN, mouse.WM_LBUTTONUP, -1),
                               (mouse.WM_RBUTTONDOWN, mouse.WM_RBUTTONUP, 1)):
            with self.subTest(step=step):
                self.assertTrue(self.remapper.handle(down))
                self.assertEqual((step,), self.posted[-1].args)
                self.assertTrue(self.remapper.handle(up))
                self.assertFalse(self.remapper.handle(up))

    def test_regular_click_passes(self):
        self.middle.return_value = False
        self.assertFalse(self.remapper.handle(mouse.WM_LBUTTONDOWN))
        self.assertFalse(self.remapper.handle(mouse.WM_LBUTTONUP))
        self.assertEqual([], self.posted)

    def test_reset_forgets_pending_release(self):
        self.remapper.handle(mouse.WM_LBUTTONDOWN)
        self.remapper.reset()
        self.assertFalse(self.remapper.handle(mouse.WM_LBUTTONUP))
