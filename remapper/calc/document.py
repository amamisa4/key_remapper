"""電卓の式、キャレット、結果。画面には依存しない。"""

from remapper import logger
from remapper.calc import evaluator

_ALLOWED = frozenset("0123456789+-*/.()")
_OPERATORS = frozenset("+-*/")
ERROR_TEXT = "エラー"


class Document:
    def __init__(self):
        self.clear()

    def clear(self) -> None:
        self.text = ""
        self.caret = 0
        self.result: str | None = None
        self.failed = False

    def _discard_result(self) -> None:
        self.result = None
        self.failed = False

    def display(self) -> str:
        if self.failed:
            return f"{self.text} = {ERROR_TEXT}"
        return self.text if self.result is None else f"{self.text} = {self.result}"

    def insert(self, text: str) -> None:
        if not text or not _ALLOWED.issuperset(text):
            return
        candidate = self.text[: self.caret] + text + self.text[self.caret :]
        if "**" in candidate or "//" in candidate or len(candidate) > evaluator.MAX_LENGTH:
            return
        self.text = candidate
        self.caret += len(text)
        self._discard_result()

    def type_char(self, char: str) -> None:
        """結果の表示中に演算子を打つと、結果から次の計算を始める。"""
        if char in _OPERATORS and self.result is not None:
            self.text = self.result
            self.caret = len(self.text)
        self.insert(char)

    def backspace(self) -> None:
        """結果があれば結果だけを消し、無ければ1文字消す。"""
        if self.result is not None or self.failed:
            self._discard_result()
        elif self.caret > 0:
            self.text = self.text[: self.caret - 1] + self.text[self.caret :]
            self.caret -= 1

    def delete_forward(self) -> None:
        if self.caret < len(self.text):
            self.text = self.text[: self.caret] + self.text[self.caret + 1 :]
            self._discard_result()

    def move_to(self, position: int) -> None:
        self.caret = max(0, min(len(self.text), position))

    def evaluate(self) -> None:
        if not self.text.strip():
            return
        self._discard_result()
        try:
            self.result = evaluator.format_number(evaluator.evaluate(self.text))
        except (ArithmeticError, SyntaxError, ValueError, RecursionError):
            self.failed = True
            logger.info("電卓: 式を計算できませんでした", exc_info=True)

    def paste(self, clipboard_text: str) -> None:
        number = evaluator.normalize_number(clipboard_text)
        if number is not None:
            self.insert(number)
