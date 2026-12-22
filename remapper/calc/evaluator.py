"""四則演算の評価と数値の表記。eval は使わず、Decimal で計算する。"""

import ast
import operator
import re
from decimal import Context, Decimal, localcontext

MAX_LENGTH = 1000  # 式と貼り付ける数値の上限。超えると画面が固まる
_PRECISION = 20
_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub,
           ast.Mult: operator.mul, ast.Div: operator.truediv}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_LEADING_ZEROS = re.compile(r"(?<![\d.])0+(?=\d)")
_NUMBER = re.compile(
    r"[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+)|[0-9]+)(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?"
    r"|[+-]?\.[0-9]+(?:[eE][+-]?[0-9]+)?"
)


def evaluate(expression: str) -> Decimal:
    """四則演算、括弧、単項の + - だけを計算する。それ以外は例外。"""
    source = _LEADING_ZEROS.sub("", expression.strip())
    tree = ast.parse(source, mode="eval")
    with localcontext(Context(prec=_PRECISION)):
        return _evaluate_node(tree.body, source) + 0  # +0 で丸めと -0 の解消


def _evaluate_node(node, source: str) -> Decimal:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(ast.get_source_segment(source, node))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        return _BINARY[type(node.op)](_evaluate_node(node.left, source),
                                      _evaluate_node(node.right, source))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_evaluate_node(node.operand, source))
    raise ValueError("unsupported expression")


def format_number(value: Decimal) -> str:
    """指数表記を使わず、末尾の 0 を省いた文字列にする。"""
    text = format(value, "f")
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
    if abs(value.as_tuple().exponent) > MAX_LENGTH or abs(value.adjusted()) > MAX_LENGTH:
        return None
    return format(value, "f")
