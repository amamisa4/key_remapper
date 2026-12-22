import unittest
from unittest import mock

from remapper import keymap, send_input
from remapper import keys as k
from remapper.keyboard import KeyboardRemapper


class FakeKeyboard:
    """実キーと注入キーの両方を反映する、OS 側の押下状態の代わり。"""

    def __init__(self, test):
        self.down = set()
        self.sent = []
        self.posted = []
        self.escapes = 0
        self.toggles = 0
        for name, replacement in (("send", self.send), ("is_down", self.down.__contains__)):
            patcher = mock.patch.object(send_input, name, replacement)
            patcher.start()
            test.addCleanup(patcher.stop)
        self.rules = keymap.build_rules(self.posted.append, self.toggle)
        self.remapper = KeyboardRemapper(self.rules, self.escape)

    def toggle(self):
        self.toggles += 1

    def escape(self):
        self.escapes += 1

    def send(self, events, extra_info=0):
        for vk, up in events:
            (self.down.discard if up else self.down.add)(vk)
            self.sent.append((vk, up))

    def press(self, vk):
        self.sent.clear()
        swallowed = self.remapper.handle(vk, True)
        if not swallowed:
            self.down.add(vk)
        return swallowed

    def release(self, vk):
        self.sent.clear()
        swallowed = self.remapper.handle(vk, False)
        if not swallowed:
            self.down.discard(vk)
        return swallowed

    def taps(self):
        return [vk for vk, up in self.sent if not up]


class ShortcutTests(unittest.TestCase):
    def check(self, held, vk, expected):
        fake = FakeKeyboard(self)
        for modifier in held:
            fake.press(modifier)
        self.assertTrue(fake.press(vk))
        self.assertEqual(expected, fake.taps())
        self.assertTrue(fake.release(vk))
        return fake

    def test_key_outputs(self):
        win, shift, alt = k.VK_LWIN, k.VK_LSHIFT, k.VK_LMENU
        cases = [
            ([win], k.VK_Q, [k.VK_LEFT]),
            ([win], k.VK_W, [k.VK_RIGHT]),
            ([win], k.VK_HANKAKU_OFF, [k.VK_UP]),
            ([win, shift], k.VK_Z, [k.VK_LEFT]),
            ([win, shift], k.VK_X, [k.VK_RIGHT]),
            ([], k.VK_F1, [k.VK_LWIN, k.VK_H]),
            ([alt], k.VK_1, [k.VK_VOLUME_DOWN]),
            ([alt], k.VK_2, [k.VK_VOLUME_UP]),
            ([win], k.VK_ESCAPE, [k.VK_MEDIA_PLAY_PAUSE]),
        ]
        for held, vk, expected in cases:
            with self.subTest(vk=vk, held=held):
                self.check(held, vk, expected)

    def test_posted_actions(self):
        desktop = keymap.desktop
        cases = [
            ([k.VK_LMENU], k.VK_Q, desktop.switch_desktop, (-1,)),
            ([k.VK_LMENU], k.VK_W, desktop.switch_desktop, (1,)),
            ([k.VK_LMENU, k.VK_LSHIFT], k.VK_Z, desktop.move_window, (-1,)),
            ([k.VK_LMENU, k.VK_LSHIFT], k.VK_X, desktop.move_window, (1,)),
            ([k.VK_LMENU, k.VK_LSHIFT], k.VK_D, desktop.toggle_pin, ()),
            ([k.VK_LMENU], k.VK_F1, keymap.window_resize.resize_active_window, (0.55, 0.681)),
            ([k.VK_LMENU], k.VK_F2, keymap.window_resize.resize_active_window,
             (0.477, 0.964, 0.001, 0.024)),
            ([k.VK_LMENU], k.VK_F3, keymap.window_resize.resize_active_window, (0.42, 0.55)),
        ]
        for held, vk, function, args in cases:
            with self.subTest(vk=vk, held=held):
                task = self.check(held, vk, []).posted[0]
                self.assertEqual((function, args), (task.func, task.args))

    def test_calculator_is_toggled_outside_the_hook(self):
        fake = self.check([k.VK_LMENU], k.VK_SPACE, [])
        self.assertEqual(0, fake.toggles)
        fake.posted[0]()
        self.assertEqual(1, fake.toggles)

    def test_win_c_opens_chatgpt_and_taps_ctrl(self):
        fake = self.check([k.VK_LWIN], k.VK_C, [k.VK_LCONTROL])
        self.assertEqual((keymap.CHATGPT_URL,), fake.posted[0].args)

    def test_f1_with_other_modifiers_is_left_alone(self):
        for modifier in (k.VK_LCONTROL, k.VK_LWIN, k.VK_LSHIFT):
            with self.subTest(modifier=modifier):
                fake = FakeKeyboard(self)
                fake.press(modifier)
                self.assertFalse(fake.press(k.VK_F1))
                self.assertFalse(fake.release(k.VK_F1))

    def test_plain_keys_pass(self):
        fake = FakeKeyboard(self)
        self.assertFalse(fake.press(k.VK_Q))
        self.assertFalse(fake.release(k.VK_Q))


class ModifierStateTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeKeyboard(self)

    def test_ctrl_space_repeats_while_ctrl_is_held(self):
        for ctrl in (k.VK_LCONTROL, k.VK_RCONTROL):
            with self.subTest(ctrl=ctrl):
                self.fake.press(ctrl)
                for _ in range(2):
                    self.assertTrue(self.fake.press(k.VK_SPACE))
                    self.assertEqual([(ctrl, True), (k.VK_RETURN, False), (k.VK_RETURN, True),
                                      (ctrl, False)], self.fake.sent)
                    self.fake.release(k.VK_SPACE)
                self.fake.release(ctrl)
                self.assertEqual(set(), self.fake.down)

    def test_right_alt_c_leaves_nothing_stuck_and_alt_still_works(self):
        self.fake.press(k.VK_RMENU)
        self.fake.press(k.VK_C)
        self.assertEqual([k.VK_LCONTROL, k.VK_LWIN, k.VK_V, k.VK_RMENU], self.fake.taps())
        self.fake.release(k.VK_C)
        self.assertTrue(self.fake.press(k.VK_Q))
        self.fake.release(k.VK_Q)
        self.fake.release(k.VK_RMENU)
        self.assertEqual(set(), self.fake.down)

    def test_missed_release_is_dropped(self):
        self.fake.press(k.VK_LWIN)
        self.fake.down.clear()
        self.assertFalse(self.fake.press(k.VK_Q))

    def test_swallowed_key_stays_swallowed_after_modifier_release(self):
        self.fake.press(k.VK_LWIN)
        self.fake.press(k.VK_Q)
        self.fake.release(k.VK_LWIN)
        self.assertTrue(self.fake.press(k.VK_Q))
        self.assertEqual([], self.fake.sent)
        self.assertTrue(self.fake.release(k.VK_Q))
        self.assertFalse(self.fake.press(k.VK_Q))

    def test_hankaku_release_with_the_other_code_is_swallowed(self):
        self.fake.press(k.VK_LWIN)
        self.fake.press(k.VK_HANKAKU_OFF)
        self.assertTrue(self.fake.release(k.VK_HANKAKU_ON))

    def test_reset_rebuilds_from_os_state(self):
        self.fake.press(k.VK_LWIN)
        self.fake.press(k.VK_Q)
        self.fake.down.clear()
        self.fake.down.add(k.VK_LMENU)
        self.fake.remapper.reset()
        self.assertEqual({k.VK_LMENU}, self.fake.remapper.held)
        self.assertFalse(self.fake.release(k.VK_Q))

    def test_reset_keeps_only_sided_keys(self):
        for side, generic, vk in ((k.VK_RCONTROL, k.VK_CONTROL, k.VK_SPACE),
                                  (k.VK_RMENU, k.VK_MENU, k.VK_C)):
            with self.subTest(side=side):
                self.fake.down.update({side, generic})  # OS は総称コードも押下と答える
                self.fake.remapper.reset()
                self.fake.down.discard(generic)
                self.assertEqual({side}, self.fake.remapper.held)
                self.fake.press(vk)
                self.fake.release(vk)
                self.fake.release(side)
                self.assertEqual(set(), self.fake.down)

    def test_escape_notifies_and_passes(self):
        self.assertFalse(self.fake.press(k.VK_ESCAPE))
        self.assertEqual(1, self.fake.escapes)


class CopilotTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeKeyboard(self)
        self.fake.press(k.VK_LWIN)
        self.fake.press(k.VK_LSHIFT)
        self.assertTrue(self.fake.press(k.VK_COPILOT))
        self.assertEqual([(k.VK_LWIN, True), (k.VK_LSHIFT, True), (k.VK_LMENU, False)],
                         self.fake.sent)

    def test_copilot_acts_as_alt_for_own_shortcuts(self):
        self.assertTrue(self.fake.press(k.VK_COPILOT))
        self.assertEqual([], self.fake.sent)
        self.assertTrue(self.fake.press(k.VK_Q))
        self.assertEqual((-1,), self.fake.posted[0].args)

    def test_any_release_order_leaves_nothing_stuck(self):
        for order in ((k.VK_LSHIFT, k.VK_LWIN, k.VK_COPILOT), (k.VK_COPILOT, k.VK_LSHIFT, k.VK_LWIN)):
            with self.subTest(order=order):
                for vk in order:
                    self.fake.release(vk)
                self.assertEqual(set(), self.fake.remapper.held)
                self.assertFalse(self.fake.press(k.VK_Q))
                self.fake.release(k.VK_Q)
                self.fake.press(k.VK_LWIN)
                self.fake.press(k.VK_LSHIFT)
                self.fake.press(k.VK_COPILOT)

    def test_right_shift_held_before_copilot_stays_down(self):
        fake = FakeKeyboard(self)
        fake.press(k.VK_RSHIFT)
        fake.press(k.VK_LWIN)
        fake.press(k.VK_LSHIFT)
        fake.press(k.VK_COPILOT)
        self.assertIn(k.VK_RSHIFT, fake.down)
        self.assertTrue(fake.press(k.VK_Z))
        self.assertEqual((-1,), fake.posted[0].args)

    def test_real_press_after_masking_is_released_normally(self):
        self.fake.press(k.VK_LWIN)
        self.assertFalse(self.fake.release(k.VK_LWIN))
        self.assertTrue(self.fake.release(k.VK_LSHIFT))
