"""自動テスト用の動作モード。環境変数 KEY_REMAPPER_TEST_MODE=1 のときだけ有効。

テストモードでは管理者権限を要求せず、詳細ログを有効にし、
tools/send_keys.py が目印を付けて送ったキーを実キー入力として扱う。
"""

import os

TEST_INPUT_MAGIC = 0x4B52544D  # "KRTM"
ENV_NAME = "KEY_REMAPPER_TEST_MODE"


def is_test_mode() -> bool:
    return os.environ.get(ENV_NAME) == "1"


def is_test_input(extra_info: int) -> bool:
    return is_test_mode() and extra_info == TEST_INPUT_MAGIC
