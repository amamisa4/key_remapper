import unittest

from mouse_gestures import (
    SWITCH_LEFT,
    SWITCH_RIGHT,
    MouseGestureState,
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_RBUTTONDOWN,
    WM_RBUTTONUP,
)


class MouseGestureStateTests(unittest.TestCase):
    def setUp(self):
        self.state = MouseGestureState()

    def test_middle_left_switches_left_and_suppresses_click_events(self):
        self.assertEqual((SWITCH_LEFT, True), self.state.handle(WM_LBUTTONDOWN, middle_pressed=True))
        self.assertEqual((None, True), self.state.handle(WM_LBUTTONUP, middle_pressed=True))

    def test_middle_right_switches_right_and_suppresses_click_events(self):
        self.assertEqual((SWITCH_RIGHT, True), self.state.handle(WM_RBUTTONDOWN, middle_pressed=True))
        self.assertEqual((None, True), self.state.handle(WM_RBUTTONUP, middle_pressed=True))

    def test_regular_left_and_right_clicks_are_not_suppressed(self):
        self.assertEqual((None, False), self.state.handle(WM_LBUTTONDOWN, middle_pressed=False))
        self.assertEqual((None, False), self.state.handle(WM_LBUTTONUP, middle_pressed=False))
        self.assertEqual((None, False), self.state.handle(WM_RBUTTONDOWN, middle_pressed=False))
        self.assertEqual((None, False), self.state.handle(WM_RBUTTONUP, middle_pressed=False))

    def test_reset_clears_pending_click_suppression(self):
        self.state.handle(WM_LBUTTONDOWN, middle_pressed=True)
        self.state.reset()
        self.assertEqual((None, False), self.state.handle(WM_LBUTTONUP, middle_pressed=False))


if __name__ == "__main__":
    unittest.main()
