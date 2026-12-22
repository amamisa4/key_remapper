"""ログ出力。

通常は警告と例外だけをファイルへ書く。詳細ログは ENABLE_DETAIL_LOG か
テストモードで有効にする。configure() を呼ぶまでは何も出力しない。
"""

import logging
import os
import sys

ENABLE_DETAIL_LOG = False

LOG_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "key_remapper.log"
)

_logger = logging.getLogger("key_remapper")
_logger.addHandler(logging.NullHandler())
_logger.propagate = False

debug = _logger.debug
info = _logger.info
warning = _logger.warning
exception = _logger.exception


def configure(detail: bool, path: str = LOG_FILE) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    # 詳細ログは起動ごとに作り直し、通常は過去の例外を残すため追記する
    mode = "w" if detail else "a"
    handlers: list[logging.Handler] = [logging.FileHandler(path, mode=mode, encoding="utf-8", delay=True)]
    if detail and sys.stdout is not None:  # pythonw.exe では stdout が無い
        handlers.append(logging.StreamHandler(sys.stdout))
    close()
    for handler in handlers:
        handler.setFormatter(formatter)
        _logger.addHandler(handler)
    _logger.setLevel(logging.DEBUG if detail else logging.WARNING)


def close() -> None:
    for handler in list(_logger.handlers):
        if not isinstance(handler, logging.NullHandler):
            _logger.removeHandler(handler)
            handler.close()
