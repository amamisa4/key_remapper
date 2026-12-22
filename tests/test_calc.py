import unittest
from fractions import Fraction

from remapper.calc import evaluator
from remapper.calc.document import Document


class EvaluatorTests(unittest.TestCase):
    def calculate(self, expression):
        return evaluator.format_number(evaluator.evaluate(expression))

    def test_decimal_arithmetic(self):
        cases = {"0.1+0.2": "0.3", "1.1*3": "3.3", "007+1": "8", "10.005*1": "10.005",
                 "(2+5)*3/6-0": "3.5", "-(+2)": "-2", "-0": "0", "50*2": "100",
                 "9007199254740993/1": "9007199254740993", "1/10000000": "0.0000001"}
        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(expected, self.calculate(expression))

    def test_no_rounding_residue_and_large_integers_stay_exact(self):
        cases = {"1/3*3": "1", "100/3*3": "100", "1/3+1/3+1/3": "1", "1/7*7": "1",
                 "100000000000000000000+1": "100000000000000000001",
                 "99999999999*99999999999": "9999999999800000000001",
                 "1/3": "0.33333333333333333333", "-7/3": "-2.33333333333333333333",
                 "100000000000000000000001/2": "50000000000000000000000.5"}
        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(expected, self.calculate(expression))

    def test_unsupported_expressions(self):
        for expression in ("2**10", "5//2", "5%2", "~1", "a", "True+1", "2(3)", "1..2"):
            with self.subTest(expression=expression), self.assertRaises((ValueError, SyntaxError)):
                evaluator.evaluate(expression)

    def test_normalize_number(self):
        cases = {" 123.45\r\n": "123.45", "-1,234,567.8": "-1234567.8", "1.2e-3": "0.0012",
                 "12 + 3": None, "12,34": None, "１２３": None, "": None,
                 "1e300000000": None, "1e-5000": None, "1e99999999999999999999": None,
                 "1" * 1001: None}
        for text, expected in cases.items():
            with self.subTest(text=text[:20]):
                self.assertEqual(expected, evaluator.normalize_number(text))

    def test_format_keeps_integers(self):
        self.assertEqual("100", evaluator.format_number(Fraction(100)))


class DocumentTests(unittest.TestCase):
    def make(self, text, caret=None):
        document = Document()
        document.insert(text)
        if caret is not None:
            document.move_to(caret)
        return document

    def test_result_is_separate_from_expression(self):
        document = self.make("1+2")
        document.evaluate()
        document.evaluate()
        self.assertEqual("1+2 = 3", document.display())
        document.move_to(100)
        self.assertEqual(3, document.caret)
        document.type_char("4")
        self.assertEqual("1+24", document.display())

    def test_rejected_input(self):
        document = self.make("2*")
        for text in ("", "a", "*", "１", "1" * 1001):
            document.insert(text)
        self.assertEqual("2*", document.text)

    def test_backspace_clears_result_first(self):
        for expression in ("1+1", "1/0"):
            with self.subTest(expression=expression):
                document = self.make(expression, caret=1)
                document.evaluate()
                document.backspace()
                self.assertEqual((expression, 1), (document.display(), document.caret))
                document.backspace()
                self.assertEqual(expression[1:], document.display())
                document.backspace()
                self.assertEqual(0, document.caret)

    def test_delete_forward(self):
        document = self.make("12+3", caret=0)
        document.evaluate()
        document.delete_forward()
        self.assertEqual("2+3", document.display())
        document.move_to(3)
        document.delete_forward()
        self.assertEqual("2+3", document.text)

    def test_operator_continues_from_result(self):
        for operator, expected in (("+", "5"), ("-", "1"), ("*", "6"), ("/", "1.5")):
            with self.subTest(operator=operator):
                document = self.make("1+2", caret=0)
                document.evaluate()
                document.type_char(operator)
                self.assertEqual(("3" + operator, 2), (document.text, document.caret))
                document.type_char("2")
                document.evaluate()
                self.assertEqual(expected, document.result)

    def test_error_is_not_reused(self):
        document = self.make("1/0")
        document.evaluate()
        self.assertEqual("1/0 = エラー", document.display())
        document.type_char("+")
        self.assertEqual("1/0+", document.display())

    def test_blank_is_not_evaluated(self):
        document = Document()
        document.evaluate()
        self.assertEqual("", document.display())

    def test_paste(self):
        document = self.make("10+")
        document.paste("25")
        document.paste("hello")
        self.assertEqual("10+25", document.text)
