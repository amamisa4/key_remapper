"""四則演算の評価と数値の表記。eval は使わず、分数のまま誤差なく計算する。"""

import ast
import operator
import re
from collections.abc import Callable
from decimal import Context, Decimal, localcontext
from fractions import Fraction

MAX_LENGTH = 1000  # 式と貼り付ける数値の上限。超えると画面が固まる
_DIGITS = 20  # 割り切れない結果を丸める桁数（整数部は丸めない）
_BINARY: dict[type, Callable[[Fraction, Fraction], Fraction]] = {ast.Add: operator.add, ast.Sub: operator.sub,
           ast.Mult: operator.mul, ast.Div: operator.truediv}
_UNARY: dict[type, Callable[[Fraction], Fraction]] = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_LEADING_ZEROS = re.compile(r"(?<![\d.])0+(?=\d)")
_NUMBER = re.compile(
    r"[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+)|[0-9]+)(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?"
    r"|[+-]?\.[0-9]+(?:[eE][+-]?[0-9]+)?"
)


def evaluate(expression: str) -> Fraction:
    """四則演算、括弧、単項の + - だけを計算する。それ以外は例外。"""
    source = _LEADING_ZEROS.sub("", expression.strip())
    tree = ast.parse(source, mode="eval")
    return _evaluate_node(tree.body, source)


def _evaluate_node(node, source: str) -> Fraction:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Fraction(str(ast.get_source_segment(source, node)))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        return _BINARY[type(node.op)](_evaluate_node(node.left, source),
                                      _evaluate_node(node.right, source))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_evaluate_node(node.operand, source))
    raise ValueError("unsupported expression")


def format_number(value: Fraction) -> str:
    """指数表記を使わず、末尾の 0 を省いた文字列にする。"""
    if value.denominator == 1:
        return str(value.numerator)
    integer_part = abs(value.numerator) // value.denominator
    precision = _DIGITS + (len(str(integer_part)) if integer_part else 0)
    with localcontext(Context(prec=precision)):
        text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def normalize_number(text: str) -> str | None:
    """クリップボードの数値を式に使える表記にする。数値でなければ None。"""
    candidate = text.strip()
    if len(candidate) > MAX_LENGTH or not _NUMBER.fullmatch(candidate):
        return None
    try:
        value = Decimal(candidate.replace(",", ""))
    except ArithmeticError:  # 指数が大きすぎて表現できない
        return None
    exponent = int(value.as_tuple().exponent)  # 有限の値なので常に整数
    if abs(exponent) > MAX_LENGTH or abs(value.adjusted()) > MAX_LENGTH:
        return None
    return format(value, "f")
