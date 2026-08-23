import unittest

from mouse_gestures import (
    SWITCH_LEFT,
    SWITCH_RIGHT,
    MouseGestureState,
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_MBUTTONDOWN,
    WM_MBUTTONUP,
    WM_RBUTTONDOWN,
    WM_RBUTTONUP,
)


class MouseGestureStateTests(unittest.TestCase):
    def setUp(self):
        self.state = MouseGestureState()

    def test_middle_left_switches_left_and_suppresses_click_events(self):
        self.assertEqual((None, True), self.state.handle(WM_MBUTTONDOWN))
        self.assertEqual((SWITCH_LEFT, True), self.state.handle(WM_LBUTTONDOWN))
        self.assertEqual((None, True), self.state.handle(WM_LBUTTONUP))
        self.assertEqual((None, True), self.state.handle(WM_MBUTTONUP))

    def test_middle_right_switches_right_and_suppresses_click_events(self):
        self.assertEqual((None, True), self.state.handle(WM_MBUTTONDOWN))
        self.assertEqual((SWITCH_RIGHT, True), self.state.handle(WM_RBUTTONDOWN))
        self.assertEqual((None, True), self.state.handle(WM_RBUTTONUP))
        self.assertEqual((None, True), self.state.handle(WM_MBUTTONUP))

    def test_regular_left_and_right_clicks_are_not_suppressed(self):
        self.assertEqual((None, False), self.state.handle(WM_LBUTTONDOWN))
        self.assertEqual((None, False), self.state.handle(WM_LBUTTONUP))
        self.assertEqual((None, False), self.state.handle(WM_RBUTTONDOWN))
        self.assertEqual((None, False), self.state.handle(WM_RBUTTONUP))

    def test_reset_clears_middle_button_state(self):
        self.state.handle(WM_MBUTTONDOWN)
        self.state.reset()
        self.assertEqual((None, False), self.state.handle(WM_LBUTTONDOWN))


if __name__ == "__main__":
    unittest.main()
