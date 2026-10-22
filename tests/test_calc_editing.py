import unittest
from unittest import mock

import calc_overlay as calc


class ExpressionEditingTests(unittest.TestCase):
    def setUp(self):
        self.patch = mock.patch.object(calc, "_frame_hwnd", None)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        calc._set_text("1+2")

    def test_result_is_separate_and_cursor_stays_in_expression(self):
        calc._evaluate_current()
        self.assertEqual("1+2", calc._text)
        self.assertEqual("1+2 = 3", calc._display_text())
        calc._move_caret_to(100)
        self.assertEqual(3, calc._caret)
        calc._insert_char("4")
        self.assertEqual("1+24", calc._display_text())
        self.assertIsNone(calc._result)

    def test_invalid_characters_do_nothing(self):
        calc._evaluate_current()
        for char in "abc_%\uff11":
            calc._frame_wnd_proc(None, calc.WM_CHAR, ord(char), 0)
        self.assertEqual("1+2 = 3", calc._display_text())

    def test_equals_calculates_like_enter(self):
        calc._frame_wnd_proc(None, calc.WM_CHAR, ord("="), 0)
        self.assertEqual("1+2 = 3", calc._display_text())
        calc._frame_wnd_proc(None, calc.WM_KEYDOWN, calc.VK_RETURN, 0)
        self.assertEqual("3", calc._result)

    def test_deletion_only_edits_expression_and_invalidates_result(self):
        calc._evaluate_current()
        calc._backspace()
        self.assertEqual("1+2", calc._display_text())
        self.assertEqual(3, calc._caret)
        calc._backspace()
        self.assertEqual("1+", calc._display_text())
        calc._set_text("12+3", caret=0)
        calc._evaluate_current()
        calc._delete_forward()
        self.assertEqual("2+3", calc._display_text())

    def test_backspace_preserves_expression_and_caret_at_every_position(self):
        for caret in range(4):
            with self.subTest(caret=caret):
                calc._set_text("1+1", caret=caret)
                calc._frame_wnd_proc(None, calc.WM_KEYDOWN, calc.VK_RETURN, 0)
                calc._frame_wnd_proc(None, calc.WM_CHAR, 0x08, 0)
                self.assertEqual("1+1", calc._display_text())
                self.assertEqual(caret, calc._caret)
                self.assertIsNone(calc._result)

    def test_backspace_clears_error_without_editing_expression(self):
        calc._set_text("1/0")
        calc._evaluate_current()
        calc._backspace()
        self.assertEqual("1/0", calc._display_text())
        self.assertEqual(3, calc._caret)

    def test_four_operations_parentheses_and_decimal(self):
        self.assertEqual(3.5, calc.safe_eval("(2+5)*3/6-0"))
        for expr in ("2**10", "5//2", "5%2"):
            with self.assertRaises(ValueError):
                calc.safe_eval(expr)

    def test_repeated_operators_are_not_inserted(self):
        for operator in ("*", "/"):
            calc._set_text("2" + operator)
            calc._insert_char(operator)
            self.assertEqual("2" + operator, calc._text)

    def test_repeated_enter_preserves_result(self):
        calc._evaluate_current()
        calc._evaluate_current()
        self.assertEqual("1+2 = 3", calc._display_text())

    def test_operator_starts_next_calculation_from_result(self):
        for operator, expected in (("+", "5"), ("-", "1"), ("*", "6"), ("/", "1.5")):
            with self.subTest(operator=operator):
                calc._set_text("1+2", caret=0)
                calc._frame_wnd_proc(None, calc.WM_CHAR, ord("="), 0)
                calc._frame_wnd_proc(None, calc.WM_CHAR, ord(operator), 0)
                self.assertEqual("3" + operator, calc._display_text())
                self.assertEqual(2, calc._caret)
                self.assertIsNone(calc._result)
                calc._insert_char("2")
                calc._evaluate_current()
                self.assertEqual(expected, calc._result)

    def test_negative_and_scientific_results_can_be_reused(self):
        for expression, expected in (("1-3", "-2*"), ("1/10000000", "0.0000001*")):
            with self.subTest(expression=expression):
                calc._set_text(expression)
                calc._evaluate_current()
                calc._insert_char("*")
                self.assertEqual(expected, calc._display_text())
                calc._insert_char("2")
                calc._evaluate_current()
                self.assertNotEqual("エラー", calc._result)

    def test_error_is_not_reused_as_a_number(self):
        calc._set_text("1/0")
        calc._evaluate_current()
        calc._insert_char("+")
        self.assertEqual("1/0+", calc._display_text())

    def test_operator_after_result_cleared_edits_original_expression(self):
        calc._evaluate_current()
        calc._backspace()
        calc._insert_char("+")
        self.assertEqual("1+2+", calc._display_text())


if __name__ == "__main__":
    unittest.main()
